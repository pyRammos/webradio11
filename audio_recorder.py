#!/usr/bin/env python3
"""
Enhanced audio recording functionality using ffmpeg for stream capture with recovery support.

This module provides the AudioRecorder class for capturing internet radio streams
using ffmpeg with proper process management, monitoring, segment-based recovery,
and error handling.
"""

import subprocess
import threading
import time
import os
import signal
import glob
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from enum import Enum

import ffmpeg

from logging_config import get_recording_logger
from recovery_journal import RecoveryJournal, JournalOperationType

logger = get_recording_logger()


class RecordingStatus(Enum):
    """Recording status enumeration."""
    NOT_STARTED = "not_started"
    STARTING = "starting"
    RECORDING = "recording"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"
    RECOVERING = "recovering"


@dataclass
class RecordingStats:
    """Statistics for a completed recording."""
    file_path: str
    file_size: int
    duration_seconds: int
    actual_start_time: datetime
    actual_end_time: datetime
    interruption_count: int
    segment_count: int = 1
    error_message: Optional[str] = None


class AudioRecorder:
    """
    Manages audio recording from internet streams using ffmpeg with recovery support.
    
    This class handles the lifecycle of recording processes, including starting,
    monitoring, segment-based recovery, and stopping recordings with proper 
    error handling and atomic operations.
    """
    
    def __init__(self, temp_recordings_dir: str = "recordings/temp"):
        """
        Initialize the audio recorder.
        
        Args:
            temp_recordings_dir: Directory for temporary recordings during capture
        """
        self.logger = logger
        self.temp_recordings_dir = Path(temp_recordings_dir)
        self.active_recordings: Dict[str, Dict[str, Any]] = {}
        self.recovery_journal = RecoveryJournal()
        
        # Recovery settings
        self.file_size_check_interval = 30  # seconds
        self.max_segments = 100
        
        # Ensure temp directory exists
        self.temp_recordings_dir.mkdir(parents=True, exist_ok=True)
        
        self.logger.info(f"Audio recorder initialized with temp dir: {self.temp_recordings_dir}")
    
    def start_stream_capture(self, stream_url: str, output_path: str, 
                           duration_minutes: int, recording_id: str,
                           is_recovery: bool = False, segment_number: int = 0) -> bool:
        """
        Start capturing an audio stream to a file with segment support.
        
        Args:
            stream_url: URL of the audio stream to record
            output_path: Path where the recording should be saved (final location)
            duration_minutes: Duration to record in minutes
            recording_id: Unique identifier for this recording
            is_recovery: Whether this is a recovery attempt
            segment_number: Segment number for recovery (0 = primary recording)
            
        Returns:
            True if recording started successfully, False otherwise
        """
        try:
            # Check segment limit
            if is_recovery and segment_number >= self.max_segments:
                self.logger.error(f"Recording {recording_id} exceeded maximum segments ({self.max_segments})")
                return False
            
            # Determine actual output path (temp for active recording, segments for recovery)
            if is_recovery and segment_number > 0:
                # Create segment file in temp directory
                temp_output_path = self._generate_segment_path(output_path, segment_number)
            else:
                # Primary recording goes to temp directory
                temp_output_path = self._generate_temp_path(output_path)
            
            # Ensure output directory exists
            temp_output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Build ffmpeg command
            duration_seconds = duration_minutes * 60
            
            # Use ffmpeg-python to build the command
            stream = ffmpeg.input(stream_url, t=duration_seconds)
            stream = ffmpeg.output(stream, str(temp_output_path), acodec='copy', f='mp3')
            
            # Get the command as a list for subprocess
            cmd = ffmpeg.compile(stream, overwrite_output=True)
            
            self.logger.info(f"Starting recording {recording_id} (segment {segment_number}): {stream_url} -> {temp_output_path}")
            self.logger.debug(f"FFmpeg command: {' '.join(cmd)}")
            
            # Start the ffmpeg process
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.PIPE,
                preexec_fn=os.setsid if os.name != 'nt' else None
            )
            
            # Store or update recording information
            if recording_id not in self.active_recordings:
                # New recording
                recording_info = {
                    'process': process,
                    'stream_url': stream_url,
                    'output_path': output_path,  # Final destination
                    'temp_output_path': str(temp_output_path),  # Current temp file
                    'duration_minutes': duration_minutes,
                    'start_time': datetime.now(),
                    'end_time': datetime.now() + timedelta(minutes=duration_minutes),
                    'status': RecordingStatus.STARTING,
                    'interruption_count': 0,
                    'segment_count': 1,
                    'segments': [str(temp_output_path)],
                    'monitor_thread': None,
                    'last_file_size': 0,
                    'last_size_check': datetime.now(),
                    'stalled_checks': 0
                }
                self.active_recordings[recording_id] = recording_info
            else:
                # Recovery - update existing recording
                recording_info = self.active_recordings[recording_id]
                recording_info['process'] = process
                recording_info['temp_output_path'] = str(temp_output_path)
                recording_info['interruption_count'] += 1
                recording_info['segment_count'] += 1
                recording_info['segments'].append(str(temp_output_path))
                recording_info['last_file_size'] = 0
                recording_info['last_size_check'] = datetime.now()
                recording_info['stalled_checks'] = 0
            
            # Start monitoring thread
            monitor_thread = threading.Thread(
                target=self._monitor_recording,
                args=(recording_id,),
                daemon=True
            )
            monitor_thread.start()
            recording_info['monitor_thread'] = monitor_thread
            
            # Give the process a moment to start
            time.sleep(1)
            
            # Check if process started successfully
            if process.poll() is None:
                recording_info['status'] = RecordingStatus.RECORDING
                self.logger.info(f"Recording {recording_id} started successfully")
                return True
            else:
                # Process failed to start
                stdout, stderr = process.communicate()
                error_msg = stderr.decode('utf-8') if stderr else "Unknown error"
                self.logger.error(f"Recording {recording_id} failed to start: {error_msg}")
                recording_info['status'] = RecordingStatus.ERROR
                return False
                
        except Exception as e:
            self.logger.error(f"Failed to start recording {recording_id}: {e}")
            if recording_id in self.active_recordings:
                self.active_recordings[recording_id]['status'] = RecordingStatus.ERROR
            return False
    
    def stop_recording(self, recording_id: str) -> bool:
        """
        Stop an active recording.
        
        Args:
            recording_id: Unique identifier of the recording to stop
            
        Returns:
            True if recording was stopped successfully, False otherwise
        """
        try:
            if recording_id not in self.active_recordings:
                self.logger.warning(f"Recording {recording_id} not found in active recordings")
                return False
            
            recording_info = self.active_recordings[recording_id]
            process = recording_info['process']
            
            if process.poll() is not None:
                self.logger.info(f"Recording {recording_id} already finished")
                return True
            
            self.logger.info(f"Stopping recording {recording_id}")
            recording_info['status'] = RecordingStatus.STOPPING
            
            # Send SIGTERM to the process group (graceful shutdown)
            try:
                if os.name != 'nt':
                    os.killpg(os.getpgid(process.pid), signal.SIGTERM)
                else:
                    process.terminate()
                
                # Wait for graceful shutdown
                try:
                    process.wait(timeout=5)
                    self.logger.info(f"Recording {recording_id} stopped gracefully")
                except subprocess.TimeoutExpired:
                    # Force kill if graceful shutdown failed
                    self.logger.warning(f"Recording {recording_id} did not stop gracefully, force killing")
                    if os.name != 'nt':
                        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
                    else:
                        process.kill()
                    process.wait()
                
                recording_info['status'] = RecordingStatus.STOPPED
                return True
                
            except ProcessLookupError:
                # Process already terminated
                self.logger.info(f"Recording {recording_id} process already terminated")
                recording_info['status'] = RecordingStatus.STOPPED
                return True
                
        except Exception as e:
            self.logger.error(f"Failed to stop recording {recording_id}: {e}")
            return False
    
    def merge_segments_and_finalize(self, recording_id: str) -> bool:
        """
        Merge all segments for a recording and move to final location.
        
        Args:
            recording_id: ID of the recording to finalize
            
        Returns:
            True if merge was successful, False otherwise
        """
        try:
            if recording_id not in self.active_recordings:
                self.logger.error(f"Recording {recording_id} not found for segment merging")
                return False
            
            recording_info = self.active_recordings[recording_id]
            segments = recording_info['segments']
            final_path = recording_info['output_path']
            
            # Filter out non-existent segments
            existing_segments = [seg for seg in segments if os.path.exists(seg)]
            
            if not existing_segments:
                self.logger.error(f"No segments found for recording {recording_id}")
                return False
            
            if len(existing_segments) == 1:
                # Single segment, just move to final location
                return self._move_single_segment(recording_id, existing_segments[0], final_path)
            else:
                # Multiple segments, need to merge
                return self._merge_multiple_segments(recording_id, existing_segments, final_path)
                
        except Exception as e:
            self.logger.error(f"Failed to merge segments for recording {recording_id}: {e}")
            return False
    
    def get_recording_status(self, recording_id: str) -> Optional[RecordingStatus]:
        """
        Get the current status of a recording.
        
        Args:
            recording_id: Unique identifier of the recording
            
        Returns:
            Current recording status or None if recording not found
        """
        if recording_id not in self.active_recordings:
            return None
        
        return self.active_recordings[recording_id]['status']
    
    def get_active_recordings(self) -> Dict[str, Dict[str, Any]]:
        """
        Get information about all active recordings.
        
        Returns:
            Dictionary of active recording information
        """
        return {
            recording_id: {
                'stream_url': info['stream_url'],
                'output_path': info['output_path'],
                'start_time': info['start_time'],
                'end_time': info['end_time'],
                'status': info['status'].value,
                'interruption_count': info['interruption_count'],
                'segment_count': info['segment_count']
            }
            for recording_id, info in self.active_recordings.items()
        }
    
    def get_recording_stats(self, recording_id: str) -> Optional[RecordingStats]:
        """
        Get statistics for a completed recording.
        
        Args:
            recording_id: Unique identifier of the recording
            
        Returns:
            RecordingStats object or None if recording not found/not completed
        """
        if recording_id not in self.active_recordings:
            return None
        
        recording_info = self.active_recordings[recording_id]
        output_path = recording_info['output_path']
        
        try:
            # Get file size
            file_size = 0
            if os.path.exists(output_path):
                file_size = os.path.getsize(output_path)
            
            # Get accurate duration using FFprobe if file exists
            duration_seconds = 0
            if os.path.exists(output_path):
                duration_seconds = self.get_merged_duration_with_ffprobe(output_path)
            
            # Fallback to time-based calculation if FFprobe fails
            if duration_seconds == 0:
                actual_end_time = datetime.now()
                if recording_info['status'] in [RecordingStatus.STOPPED, RecordingStatus.ERROR]:
                    duration_seconds = (actual_end_time - recording_info['start_time']).total_seconds()
                else:
                    duration_seconds = (actual_end_time - recording_info['start_time']).total_seconds()
            
            return RecordingStats(
                file_path=output_path,
                file_size=file_size,
                duration_seconds=int(duration_seconds),
                actual_start_time=recording_info['start_time'],
                actual_end_time=datetime.now(),
                interruption_count=recording_info['interruption_count'],
                segment_count=recording_info['segment_count'],
                error_message=recording_info.get('error_message')
            )
            
        except Exception as e:
            self.logger.error(f"Failed to get recording stats for {recording_id}: {e}")
            return None
    
    def cleanup_recording(self, recording_id: str) -> None:
        """
        Clean up resources for a completed recording.
        
        Args:
            recording_id: Unique identifier of the recording to clean up
        """
        if recording_id in self.active_recordings:
            recording_info = self.active_recordings[recording_id]
            
            # Ensure process is terminated
            process = recording_info['process']
            if process.poll() is None:
                self.logger.warning(f"Cleaning up active recording {recording_id}")
                self.stop_recording(recording_id)
            
            # Wait for monitor thread to finish
            monitor_thread = recording_info.get('monitor_thread')
            if monitor_thread and monitor_thread.is_alive():
                monitor_thread.join(timeout=5)
            
            # Clean up any remaining temp files
            segments = recording_info.get('segments', [])
            for segment in segments:
                try:
                    if os.path.exists(segment):
                        os.unlink(segment)
                except OSError:
                    pass  # Ignore cleanup errors
            
            # Remove from active recordings
            del self.active_recordings[recording_id]
            self.logger.debug(f"Cleaned up recording {recording_id}")
    
    def _generate_temp_path(self, final_path: str) -> Path:
        """Generate temporary path for primary recording."""
        final_path_obj = Path(final_path)
        filename = final_path_obj.name
        return self.temp_recordings_dir / filename
    
    def _generate_segment_path(self, final_path: str, segment_number: int) -> Path:
        """Generate path for segment file."""
        final_path_obj = Path(final_path)
        name_without_ext = final_path_obj.stem
        extension = final_path_obj.suffix
        segment_filename = f"{name_without_ext}.tmp{segment_number}{extension}"
        return self.temp_recordings_dir / segment_filename
    
    def _check_file_size_growth(self, recording_id: str) -> bool:
        """
        Check if file size is growing (detect stalled FFmpeg processes).
        
        Args:
            recording_id: ID of the recording to check
            
        Returns:
            True if file is growing, False if stalled
        """
        try:
            if recording_id not in self.active_recordings:
                return False
            
            recording_info = self.active_recordings[recording_id]
            current_file = recording_info['temp_output_path']
            
            if not os.path.exists(current_file):
                return False
            
            current_size = os.path.getsize(current_file)
            last_size = recording_info['last_file_size']
            last_check = recording_info['last_size_check']
            
            # Update tracking info
            recording_info['last_file_size'] = current_size
            recording_info['last_size_check'] = datetime.now()
            
            # Check if enough time has passed for size check
            time_since_check = (datetime.now() - last_check).total_seconds()
            
            if time_since_check >= self.file_size_check_interval:
                if current_size <= last_size:
                    # File size hasn't grown
                    recording_info['stalled_checks'] += 1
                    self.logger.warning(f"Recording {recording_id} file size stalled: {current_size} bytes (check #{recording_info['stalled_checks']})")
                    
                    # Consider stalled after 2 consecutive checks
                    return recording_info['stalled_checks'] < 2
                else:
                    # File is growing, reset stalled counter
                    recording_info['stalled_checks'] = 0
                    return True
            
            return True  # Not enough time passed, assume OK
            
        except Exception as e:
            self.logger.error(f"Error checking file size growth for {recording_id}: {e}")
            return False
    
    def _move_single_segment(self, recording_id: str, segment_path: str, final_path: str) -> bool:
        """Move a single segment to final location."""
        try:
            # Create journal entry for atomic operation
            entry_id = self.recovery_journal.create_entry(
                recording_id=recording_id,
                operation_type=JournalOperationType.FILE_MOVE,
                segments=[segment_path],
                target_path=final_path
            )
            
            # Update journal status
            self.recovery_journal.update_entry_status(entry_id, 'in_progress')
            
            # Ensure final directory exists
            Path(final_path).parent.mkdir(parents=True, exist_ok=True)
            
            # Move file
            os.rename(segment_path, final_path)
            
            # Complete journal entry
            self.recovery_journal.complete_entry(entry_id)
            
            self.logger.info(f"Moved single segment to final location: {final_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to move single segment: {e}")
            if 'entry_id' in locals():
                self.recovery_journal.update_entry_status(entry_id, 'failed', str(e))
            return False
    
    def _merge_multiple_segments(self, recording_id: str, segments: List[str], final_path: str) -> bool:
        """Merge multiple segments using FFmpeg concat."""
        try:
            # Create journal entry for atomic operation
            entry_id = self.recovery_journal.create_entry(
                recording_id=recording_id,
                operation_type=JournalOperationType.SEGMENT_MERGE,
                segments=segments,
                target_path=final_path,
                temp_path=f"{final_path}.merging"
            )
            
            # Update journal status
            self.recovery_journal.update_entry_status(entry_id, 'in_progress')
            
            # Create concat file list
            concat_file = Path(self.temp_recordings_dir) / f"{recording_id}_concat.txt"
            
            with open(concat_file, 'w') as f:
                for segment in segments:
                    # Use absolute paths and escape for FFmpeg
                    abs_path = os.path.abspath(segment)
                    f.write(f"file '{abs_path}'\n")
            
            # Ensure final directory exists
            Path(final_path).parent.mkdir(parents=True, exist_ok=True)
            
            # Build FFmpeg concat command
            temp_output = f"{final_path}.merging"
            
            try:
                # Use FFmpeg concat demuxer
                cmd = [
                    'ffmpeg', '-f', 'concat', '-safe', '0', 
                    '-i', str(concat_file),
                    '-c', 'copy',
                    '-y',  # Overwrite output
                    temp_output
                ]
                
                self.logger.info(f"Merging {len(segments)} segments for recording {recording_id}")
                self.logger.debug(f"FFmpeg merge command: {' '.join(cmd)}")
                
                # Run FFmpeg merge
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=300  # 5 minute timeout
                )
                
                if result.returncode == 0:
                    # Move merged file to final location
                    os.rename(temp_output, final_path)
                    
                    # Clean up
                    concat_file.unlink(missing_ok=True)
                    for segment in segments:
                        try:
                            os.unlink(segment)
                        except OSError:
                            pass  # Ignore cleanup errors
                    
                    # Complete journal entry
                    self.recovery_journal.complete_entry(entry_id)
                    
                    self.logger.info(f"Successfully merged {len(segments)} segments to: {final_path}")
                    return True
                else:
                    error_msg = f"FFmpeg merge failed: {result.stderr}"
                    self.logger.error(error_msg)
                    self.recovery_journal.update_entry_status(entry_id, 'failed', error_msg)
                    return False
                    
            finally:
                # Clean up temporary files
                concat_file.unlink(missing_ok=True)
                if os.path.exists(temp_output):
                    os.unlink(temp_output)
                    
        except Exception as e:
            self.logger.error(f"Failed to merge segments: {e}")
            if 'entry_id' in locals():
                self.recovery_journal.update_entry_status(entry_id, 'failed', str(e))
            return False
    
    def get_merged_duration_with_ffprobe(self, file_path: str) -> int:
        """
        Get accurate duration of merged file using FFprobe.
        
        Args:
            file_path: Path to the audio file
            
        Returns:
            Duration in seconds, or 0 if unable to determine
        """
        try:
            cmd = [
                'ffprobe', '-v', 'quiet', 
                '-show_entries', 'format=duration',
                '-of', 'csv=p=0',
                file_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0 and result.stdout.strip():
                duration = float(result.stdout.strip())
                return int(duration)
            else:
                self.logger.warning(f"FFprobe failed for {file_path}: {result.stderr}")
                return 0
                
        except Exception as e:
            self.logger.error(f"Failed to get duration with FFprobe: {e}")
            return 0
    
    def _monitor_recording(self, recording_id: str) -> None:
        """
        Monitor a recording process in a separate thread with enhanced monitoring.
        
        Args:
            recording_id: Unique identifier of the recording to monitor
        """
        try:
            if recording_id not in self.active_recordings:
                return
            
            recording_info = self.active_recordings[recording_id]
            process = recording_info['process']
            
            self.logger.debug(f"Starting enhanced monitor thread for recording {recording_id}")
            
            # Monitor the process with file size checking
            while process.poll() is None:
                # Check if we've exceeded the scheduled end time
                if datetime.now() > recording_info['end_time']:
                    self.logger.info(f"Recording {recording_id} reached scheduled end time, stopping")
                    self.stop_recording(recording_id)
                    break
                
                # Check file size growth (detect stalled processes)
                if not self._check_file_size_growth(recording_id):
                    self.logger.warning(f"Recording {recording_id} appears stalled, marking for recovery")
                    recording_info['status'] = RecordingStatus.ERROR
                    recording_info['error_message'] = "File size not growing - process stalled"
                    break
                
                # Sleep for monitoring interval
                time.sleep(5)  # Check every 5 seconds
            
            # Process has finished
            return_code = process.returncode
            
            if return_code == 0:
                self.logger.info(f"Recording {recording_id} completed successfully")
                recording_info['status'] = RecordingStatus.STOPPED
            else:
                # Get error output
                stdout, stderr = process.communicate()
                error_msg = stderr.decode('utf-8') if stderr else f"Process exited with code {return_code}"
                
                self.logger.error(f"Recording {recording_id} failed: {error_msg}")
                recording_info['status'] = RecordingStatus.ERROR
                recording_info['error_message'] = error_msg
            
        except Exception as e:
            self.logger.error(f"Error monitoring recording {recording_id}: {e}")
            if recording_id in self.active_recordings:
                self.active_recordings[recording_id]['status'] = RecordingStatus.ERROR
                self.active_recordings[recording_id]['error_message'] = str(e)


# Global audio recorder instance
audio_recorder = AudioRecorder()