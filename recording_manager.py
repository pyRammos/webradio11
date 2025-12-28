#!/usr/bin/env python3
"""
Recording manager for radio recording system.

This module provides the RecordingManager class that orchestrates recording
operations, integrating the scheduler, audio recorder, file system manager,
and recovery functionality.
"""

import uuid
import threading
import time
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List, Callable
from enum import Enum
from dataclasses import dataclass

from models import DatabaseManager, Show, Recording, Schedule
from audio_recorder import AudioRecorder, RecordingStatus as AudioRecordingStatus, RecordingStats
from filesystem_manager import FileSystemManager
from scheduler import RecordingScheduler, ScheduleType
from schedule_defaults import ScheduleDefaultsManager
from logging_config import get_logger

logger = get_logger("recording_manager")


class RecordingState(Enum):
    """Recording state enumeration."""
    SCHEDULED = "scheduled"
    STARTING = "starting"
    RECORDING = "recording"
    STOPPING = "stopping"
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"
    RECOVERING = "recovering"


@dataclass
class RecordingSession:
    """Information about an active recording session."""
    recording_id: str
    show_id: str
    show_name: str
    stream_url: str
    output_path: str
    start_time: datetime
    end_time: datetime
    duration_minutes: int
    state: RecordingState
    schedule_id: Optional[str] = None
    interruption_count: int = 0
    segment_count: int = 1
    last_recovery_attempt: Optional[datetime] = None
    error_message: Optional[str] = None


class RecordingManager:
    """
    Manages recording operations and recovery.
    
    This class orchestrates all recording operations, integrating the scheduler,
    audio recorder, file system manager, and providing recovery functionality
    for interrupted recordings.
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize the recording manager.
        
        Args:
            db_manager: Database manager instance
        """
        self.db_manager = db_manager
        self.logger = logger
        
        # Initialize components
        self.audio_recorder = AudioRecorder()
        self.filesystem_manager = FileSystemManager()
        self.schedule_defaults_manager = ScheduleDefaultsManager()
        
        # Initialize scheduler with this manager as callback
        self.scheduler = RecordingScheduler(
            db_manager=db_manager,
            recording_callback=self._handle_scheduled_recording
        )
        
        # Active recording sessions
        self.active_sessions: Dict[str, RecordingSession] = {}
        self.session_lock = threading.Lock()
        
        # Recovery settings
        self.recovery_interval_minutes = 2
        self.max_recovery_attempts = 30  # 1 hour of retries
        
        # Recovery thread
        self.recovery_thread = None
        self.recovery_stop_event = threading.Event()
        
        self.logger.info("Recording manager initialized")
    
    def start(self) -> None:
        """Start the recording manager and scheduler."""
        try:
            # Start the scheduler
            self.scheduler.start()
            
            # Start recovery thread
            self._start_recovery_thread()
            
            # Resume any recordings that should be active
            self._resume_active_recordings()
            
            self.logger.info("Recording manager started")
            
        except Exception as e:
            self.logger.error(f"Failed to start recording manager: {e}")
            raise
    
    def stop(self) -> None:
        """Stop the recording manager and all active recordings."""
        try:
            # Stop recovery thread
            self._stop_recovery_thread()
            
            # Stop all active recordings
            with self.session_lock:
                for recording_id in list(self.active_sessions.keys()):
                    self._stop_recording_internal(recording_id)
            
            # Stop the scheduler
            self.scheduler.stop()
            
            self.logger.info("Recording manager stopped")
            
        except Exception as e:
            self.logger.error(f"Failed to stop recording manager: {e}")
            raise
    
    def start_manual_recording(self, show_id: str, duration_minutes: int,
                             output_format: Optional[str] = None) -> str:
        """
        Start a manual recording immediately.
        
        Args:
            show_id: ID of the show to record
            duration_minutes: Duration to record in minutes
            output_format: Output format (optional, will use show default)
            
        Returns:
            Recording ID
            
        Raises:
            ValueError: If show not found or invalid parameters
            RuntimeError: If recording fails to start
        """
        try:
            # Get show information
            session = self.db_manager.get_session()
            try:
                show = session.query(Show).filter_by(id=show_id).first()
                if not show:
                    raise ValueError(f"Show with ID {show_id} not found")
                
                # Use provided format or show default
                format_to_use = output_format or show.output_format
                
                # Generate recording ID and paths
                recording_id = f"manual_{int(datetime.now().timestamp())}_{str(uuid.uuid4())[:8]}"
                start_time = datetime.now()
                end_time = start_time + timedelta(minutes=duration_minutes)
                
                # Generate output path
                output_path = self.filesystem_manager.generate_recording_path(
                    show.name, start_time, format_to_use
                )
                
                # Create recording record
                recording = Recording(
                    id=recording_id,
                    show_id=show_id,
                    start_time=start_time,
                    end_time=end_time,
                    status=RecordingState.STARTING.value,
                    file_path=str(output_path)
                )
                session.add(recording)
                session.commit()
                
                self.logger.info(f"Starting manual recording: {recording_id} for show '{show.name}'")
                
                # Start the recording
                success = self._start_recording_session(
                    recording_id=recording_id,
                    show_id=show_id,
                    show_name=show.name,
                    stream_url=show.stream_url,
                    output_path=str(output_path),
                    start_time=start_time,
                    end_time=end_time,
                    duration_minutes=duration_minutes
                )
                
                if not success:
                    # Update recording status to failed
                    recording.status = RecordingState.FAILED.value
                    session.commit()
                    raise RuntimeError(f"Failed to start recording {recording_id}")
                
                return recording_id
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to start manual recording: {e}")
            raise
    
    def stop_recording(self, recording_id: str) -> bool:
        """
        Stop an active recording.
        
        Args:
            recording_id: ID of the recording to stop
            
        Returns:
            True if recording was stopped successfully, False otherwise
        """
        try:
            with self.session_lock:
                return self._stop_recording_internal(recording_id)
        except Exception as e:
            self.logger.error(f"Failed to stop recording {recording_id}: {e}")
            return False
    
    def get_recording_status(self, recording_id: str) -> Optional[Dict[str, Any]]:
        """
        Get the status of a recording.
        
        Args:
            recording_id: ID of the recording
            
        Returns:
            Dictionary with recording status information or None if not found
        """
        try:
            # Check active sessions first
            with self.session_lock:
                if recording_id in self.active_sessions:
                    session = self.active_sessions[recording_id]
                    return {
                        'recording_id': recording_id,
                        'show_name': session.show_name,
                        'state': session.state.value,
                        'start_time': session.start_time,
                        'end_time': session.end_time,
                        'output_path': session.output_path,
                        'interruption_count': session.interruption_count,
                        'error_message': session.error_message,
                        'is_active': True
                    }
            
            # Check database for completed recordings
            session = self.db_manager.get_session()
            try:
                recording = session.query(Recording).filter_by(id=recording_id).first()
                if recording:
                    return {
                        'recording_id': recording_id,
                        'show_id': recording.show_id,
                        'state': recording.status,
                        'start_time': recording.start_time,
                        'end_time': recording.end_time,
                        'file_path': recording.file_path,
                        'file_size': recording.file_size,
                        'duration_seconds': recording.duration_seconds,
                        'interruption_count': recording.interruption_count,
                        'error_message': recording.error_message,
                        'is_active': False
                    }
                
                return None
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to get recording status for {recording_id}: {e}")
            return None
    
    def list_active_recordings(self) -> List[Dict[str, Any]]:
        """
        List all currently active recordings.
        
        Returns:
            List of active recording information dictionaries
        """
        try:
            with self.session_lock:
                return [
                    {
                        'recording_id': recording_id,
                        'show_name': session.show_name,
                        'state': session.state.value,
                        'start_time': session.start_time,
                        'end_time': session.end_time,
                        'output_path': session.output_path,
                        'interruption_count': session.interruption_count
                    }
                    for recording_id, session in self.active_sessions.items()
                ]
        except Exception as e:
            self.logger.error(f"Failed to list active recordings: {e}")
            return []
    
    def _handle_scheduled_recording(self, show_id: str, show_name: str, stream_url: str,
                                  duration_minutes: int, output_format: str,
                                  recording_id: str, schedule_id: str) -> bool:
        """
        Handle a scheduled recording trigger from the scheduler.
        
        Args:
            show_id: ID of the show
            show_name: Name of the show
            stream_url: Stream URL
            duration_minutes: Duration in minutes
            output_format: Output format
            recording_id: Recording ID
            schedule_id: Schedule ID that triggered this recording
            
        Returns:
            True if recording started successfully, False otherwise
        """
        try:
            start_time = datetime.now()
            end_time = start_time + timedelta(minutes=duration_minutes)
            
            # Generate output path
            output_path = self.filesystem_manager.generate_recording_path(
                show_name, start_time, output_format
            )
            
            # Create recording record in database
            session = self.db_manager.get_session()
            try:
                recording = Recording(
                    id=recording_id,
                    show_id=show_id,
                    schedule_id=schedule_id,
                    start_time=start_time,
                    end_time=end_time,
                    status=RecordingState.STARTING.value,
                    file_path=str(output_path)
                )
                session.add(recording)
                session.commit()
            finally:
                session.close()
            
            self.logger.info(f"Starting scheduled recording: {recording_id} for show '{show_name}'")
            
            # Start the recording session
            return self._start_recording_session(
                recording_id=recording_id,
                show_id=show_id,
                show_name=show_name,
                stream_url=stream_url,
                output_path=str(output_path),
                start_time=start_time,
                end_time=end_time,
                duration_minutes=duration_minutes,
                schedule_id=schedule_id
            )
            
        except Exception as e:
            self.logger.error(f"Failed to handle scheduled recording {recording_id}: {e}")
            return False
    
    def _start_recording_session(self, recording_id: str, show_id: str, show_name: str,
                               stream_url: str, output_path: str, start_time: datetime,
                               end_time: datetime, duration_minutes: int,
                               schedule_id: Optional[str] = None) -> bool:
        """
        Start a recording session.
        
        Args:
            recording_id: Unique recording ID
            show_id: Show ID
            show_name: Show name
            stream_url: Stream URL
            output_path: Output file path
            start_time: Recording start time
            end_time: Recording end time
            duration_minutes: Duration in minutes
            schedule_id: Schedule ID (optional)
            
        Returns:
            True if recording started successfully, False otherwise
        """
        try:
            # Create recording session
            session = RecordingSession(
                recording_id=recording_id,
                show_id=show_id,
                show_name=show_name,
                stream_url=stream_url,
                output_path=output_path,
                start_time=start_time,
                end_time=end_time,
                duration_minutes=duration_minutes,
                state=RecordingState.STARTING,
                schedule_id=schedule_id
            )
            
            # Create output directory
            if not self.filesystem_manager.create_recording_directory(Path(output_path)):
                self.logger.error(f"Failed to create directory for recording {recording_id}")
                return False
            
            # Start audio recording
            success = self.audio_recorder.start_stream_capture(
                stream_url=stream_url,
                output_path=output_path,
                duration_minutes=duration_minutes,
                recording_id=recording_id
            )
            
            if success:
                session.state = RecordingState.RECORDING
                with self.session_lock:
                    self.active_sessions[recording_id] = session
                
                # Update database status
                self._update_recording_status(recording_id, RecordingState.RECORDING)
                
                self.logger.info(f"Recording session started: {recording_id}")
                return True
            else:
                session.state = RecordingState.FAILED
                session.error_message = "Failed to start audio recording"
                
                # Update database status
                self._update_recording_status(recording_id, RecordingState.FAILED, session.error_message)
                
                self.logger.error(f"Failed to start audio recording for {recording_id}")
                return False
                
        except Exception as e:
            error_msg = f"Failed to start recording session: {e}"
            self.logger.error(f"Recording session error for {recording_id}: {e}")
            
            # Update database status
            self._update_recording_status(recording_id, RecordingState.FAILED, error_msg)
            
            return False
    
    def _stop_recording_internal(self, recording_id: str) -> bool:
        """
        Internal method to stop a recording (must be called with session_lock held).
        
        Args:
            recording_id: ID of the recording to stop
            
        Returns:
            True if recording was stopped successfully, False otherwise
        """
        try:
            if recording_id not in self.active_sessions:
                self.logger.warning(f"Recording {recording_id} not found in active sessions")
                return False
            
            session = self.active_sessions[recording_id]
            session.state = RecordingState.STOPPING
            
            # Stop audio recording
            success = self.audio_recorder.stop_recording(recording_id)
            
            # For segment-based recordings, finalize by merging segments
            merge_success = self.audio_recorder.merge_segments_and_finalize(recording_id)
            
            if merge_success:
                # Get final statistics using FFprobe for accurate duration
                final_path = session.output_path
                
                if os.path.exists(final_path):
                    duration_seconds = self.audio_recorder.get_merged_duration_with_ffprobe(final_path)
                    file_size = os.path.getsize(final_path)
                else:
                    duration_seconds = 0
                    file_size = 0
                
                # Create final stats with segment information
                stats = RecordingStats(
                    file_path=final_path,
                    file_size=file_size,
                    duration_seconds=duration_seconds,
                    actual_start_time=session.start_time,
                    actual_end_time=datetime.now(),
                    interruption_count=session.interruption_count,
                    segment_count=getattr(session, 'segment_count', 1),
                    error_message=session.error_message
                )
            else:
                # Merge failed, get stats from audio recorder
                stats = self.audio_recorder.get_recording_stats(recording_id)
                if stats:
                    # Update with session information
                    stats.interruption_count = session.interruption_count
                    stats.segment_count = getattr(session, 'segment_count', 1)
            
            # Determine final state
            final_state = self._determine_final_recording_state(session, stats)
            
            # Update database with final results
            self._finalize_recording(recording_id, final_state, stats)
            
            # Clean up
            self.audio_recorder.cleanup_recording(recording_id)
            del self.active_sessions[recording_id]
            
            self.logger.info(f"Recording {recording_id} stopped with state: {final_state.value}")
            return success and merge_success
            
        except Exception as e:
            self.logger.error(f"Failed to stop recording {recording_id}: {e}")
            return False
    
    def _determine_final_recording_state(self, session: RecordingSession, 
                                       stats: Optional[RecordingStats]) -> RecordingState:
        """
        Determine the final state of a recording based on session and statistics.
        
        Args:
            session: Recording session information
            stats: Recording statistics
            
        Returns:
            Final recording state
        """
        try:
            if not stats:
                return RecordingState.FAILED
            
            # Check if recording completed successfully
            planned_duration = session.duration_minutes * 60  # Convert to seconds
            actual_duration = stats.duration_seconds
            
            # Consider recording complete if it's at least 90% of planned duration
            completion_ratio = actual_duration / planned_duration if planned_duration > 0 else 0
            
            if completion_ratio >= 0.9 and session.interruption_count == 0:
                return RecordingState.COMPLETE
            elif actual_duration >= 60:  # At least 1 minute recorded
                return RecordingState.PARTIAL
            else:
                return RecordingState.FAILED
                
        except Exception as e:
            self.logger.error(f"Failed to determine final recording state: {e}")
            return RecordingState.FAILED
    
    def _finalize_recording(self, recording_id: str, final_state: RecordingState,
                          stats: Optional[RecordingStats]) -> None:
        """
        Finalize a recording in the database.
        
        Args:
            recording_id: Recording ID
            final_state: Final recording state
            stats: Recording statistics
        """
        try:
            session = self.db_manager.get_session()
            try:
                recording = session.query(Recording).filter_by(id=recording_id).first()
                if recording:
                    recording.status = final_state.value
                    
                    if stats:
                        recording.file_size = stats.file_size
                        recording.duration_seconds = stats.duration_seconds
                        recording.interruption_count = stats.interruption_count
                        recording.error_message = stats.error_message
                    
                    session.commit()
                    self.logger.debug(f"Finalized recording {recording_id} with state {final_state.value}")
                    
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to finalize recording {recording_id}: {e}")
    
    def _update_recording_status(self, recording_id: str, state: RecordingState,
                               error_message: Optional[str] = None) -> None:
        """
        Update recording status in the database.
        
        Args:
            recording_id: Recording ID
            state: New recording state
            error_message: Error message (optional)
        """
        try:
            session = self.db_manager.get_session()
            try:
                recording = session.query(Recording).filter_by(id=recording_id).first()
                if recording:
                    recording.status = state.value
                    if error_message:
                        recording.error_message = error_message
                    session.commit()
                    
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to update recording status for {recording_id}: {e}")
    
    def _start_recovery_thread(self) -> None:
        """Start the recovery monitoring thread."""
        try:
            if self.recovery_thread and self.recovery_thread.is_alive():
                return
            
            self.recovery_stop_event.clear()
            self.recovery_thread = threading.Thread(
                target=self._recovery_monitor,
                daemon=True,
                name="RecoveryMonitor"
            )
            self.recovery_thread.start()
            
            self.logger.debug("Recovery thread started")
            
        except Exception as e:
            self.logger.error(f"Failed to start recovery thread: {e}")
    
    def _stop_recovery_thread(self) -> None:
        """Stop the recovery monitoring thread."""
        try:
            if self.recovery_thread and self.recovery_thread.is_alive():
                self.recovery_stop_event.set()
                self.recovery_thread.join(timeout=5)
                
            self.logger.debug("Recovery thread stopped")
            
        except Exception as e:
            self.logger.error(f"Failed to stop recovery thread: {e}")
    
    def _recovery_monitor(self) -> None:
        """Recovery monitoring thread main loop."""
        self.logger.debug("Recovery monitor started")
        
        while not self.recovery_stop_event.is_set():
            try:
                self._check_and_recover_recordings()
                
                # Wait for next check (with early exit on stop event)
                self.recovery_stop_event.wait(timeout=self.recovery_interval_minutes * 60)
                
            except Exception as e:
                self.logger.error(f"Error in recovery monitor: {e}")
                # Continue monitoring despite errors
                time.sleep(30)  # Brief pause before retrying
        
        self.logger.debug("Recovery monitor stopped")
    
    def _check_and_recover_recordings(self) -> None:
        """Check active recordings and attempt recovery if needed."""
        try:
            with self.session_lock:
                for recording_id, session in list(self.active_sessions.items()):
                    # Check if recording should still be active
                    if datetime.now() > session.end_time:
                        self.logger.info(f"Recording {recording_id} exceeded end time, finalizing")
                        self._finalize_recording_with_segments(recording_id)
                        continue
                    
                    # Check audio recorder status
                    audio_status = self.audio_recorder.get_recording_status(recording_id)
                    
                    if audio_status == AudioRecordingStatus.ERROR:
                        self.logger.warning(f"Recording {recording_id} in error state, attempting recovery")
                        self._attempt_recovery(recording_id, session)
                    
                    elif audio_status is None:
                        self.logger.warning(f"Recording {recording_id} not found in audio recorder, attempting recovery")
                        self._attempt_recovery(recording_id, session)
                    
                    elif audio_status == AudioRecordingStatus.RECORDING:
                        # Check if file size is growing (enhanced monitoring)
                        active_recordings = self.audio_recorder.get_active_recordings()
                        if recording_id in active_recordings:
                            # File size monitoring is handled in the audio recorder's monitor thread
                            # If it detects stalling, it will set status to ERROR
                            pass
                        
        except Exception as e:
            self.logger.error(f"Error checking recordings for recovery: {e}")
    
    def _attempt_recovery(self, recording_id: str, session: RecordingSession) -> None:
        """
        Attempt to recover a failed recording using segment-based approach.
        
        Args:
            recording_id: Recording ID
            session: Recording session information
        """
        try:
            now = datetime.now()
            
            # Check if we should still be recording
            if now >= session.end_time:
                self.logger.info(f"Recording {recording_id} past end time, finalizing segments")
                self._finalize_recording_with_segments(recording_id)
                return
            
            # Check recovery attempt limits
            if session.last_recovery_attempt:
                time_since_last = (now - session.last_recovery_attempt).total_seconds()
                if time_since_last < (self.recovery_interval_minutes * 60):
                    return  # Too soon for another attempt
            
            if session.interruption_count >= self.max_recovery_attempts:
                self.logger.error(f"Recording {recording_id} exceeded max recovery attempts, finalizing")
                session.state = RecordingState.FAILED
                session.error_message = "Exceeded maximum recovery attempts"
                self._finalize_recording_with_segments(recording_id)
                return
            
            # Check segment limit
            current_segment_count = getattr(session, 'segment_count', 1)
            if current_segment_count >= 100:  # Max segments limit
                self.logger.error(f"Recording {recording_id} exceeded max segments, finalizing")
                session.state = RecordingState.PARTIAL
                session.error_message = "Exceeded maximum segments"
                self._finalize_recording_with_segments(recording_id)
                return
            
            self.logger.info(f"Attempting recovery for recording {recording_id} (attempt {session.interruption_count + 1})")
            
            # Update session state
            session.state = RecordingState.RECOVERING
            session.interruption_count += 1
            session.last_recovery_attempt = now
            
            # Calculate remaining duration
            remaining_seconds = (session.end_time - now).total_seconds()
            remaining_minutes = max(1, round(remaining_seconds / 60))
            
            # Clean up previous audio recording
            self.audio_recorder.cleanup_recording(recording_id)
            
            # Attempt to restart recording with segment support
            success = self.audio_recorder.start_stream_capture(
                stream_url=session.stream_url,
                output_path=session.output_path,
                duration_minutes=remaining_minutes,
                recording_id=recording_id,
                is_recovery=True,
                segment_number=session.interruption_count
            )
            
            if success:
                session.state = RecordingState.RECORDING
                self.logger.info(f"Recovery successful for recording {recording_id}")
            else:
                session.state = RecordingState.FAILED
                session.error_message = "Recovery attempt failed"
                self.logger.error(f"Recovery failed for recording {recording_id}")
                
        except Exception as e:
            self.logger.error(f"Error during recovery attempt for {recording_id}: {e}")
            session.state = RecordingState.FAILED
            session.error_message = f"Recovery error: {e}"
    
    def _finalize_recording_with_segments(self, recording_id: str) -> None:
        """
        Finalize a recording by merging segments and moving to final location.
        
        Args:
            recording_id: Recording ID to finalize
        """
        try:
            # Stop the recording first
            self._stop_recording_internal(recording_id)
            
            # Merge segments and move to final location
            success = self.audio_recorder.merge_segments_and_finalize(recording_id)
            
            if success:
                # Get final statistics using FFprobe
                if recording_id in self.active_sessions:
                    session = self.active_sessions[recording_id]
                    final_path = session.output_path
                    
                    # Get accurate duration and file size
                    duration_seconds = self.audio_recorder.get_merged_duration_with_ffprobe(final_path)
                    file_size = os.path.getsize(final_path) if os.path.exists(final_path) else 0
                    
                    # Create final stats
                    stats = RecordingStats(
                        file_path=final_path,
                        file_size=file_size,
                        duration_seconds=duration_seconds,
                        actual_start_time=session.start_time,
                        actual_end_time=datetime.now(),
                        interruption_count=session.interruption_count,
                        segment_count=getattr(session, 'segment_count', 1),
                        error_message=session.error_message
                    )
                    
                    # Determine final state based on completion
                    final_state = self._determine_final_recording_state(session, stats)
                    
                    # Update database
                    self._finalize_recording(recording_id, final_state, stats)
                    
                    self.logger.info(f"Successfully finalized recording {recording_id} with {stats.segment_count} segments")
                else:
                    self.logger.warning(f"Recording session {recording_id} not found during finalization")
            else:
                self.logger.error(f"Failed to merge segments for recording {recording_id}")
                # Update database with failure
                self._update_recording_status(recording_id, RecordingState.FAILED, "Segment merge failed")
            
        except Exception as e:
            self.logger.error(f"Error finalizing recording {recording_id}: {e}")
            self._update_recording_status(recording_id, RecordingState.FAILED, f"Finalization error: {e}")
    
    def _resume_active_recordings(self) -> None:
        """Resume recordings and catch missed schedules on startup."""
        try:
            # Phase 1: Resume interrupted recordings
            interrupted_recordings = self._find_interrupted_recordings()
            resumed_count = 0
            
            for recording in interrupted_recordings:
                if self._resume_interrupted_recording(recording):
                    resumed_count += 1
            
            # Phase 2: Catch missed scheduled recordings
            missed_recordings = self._find_missed_scheduled_recordings()
            started_count = 0
            
            for missed in missed_recordings:
                if self._start_missed_recording(missed):
                    started_count += 1
            
            self.logger.info(f"Startup recovery: resumed {resumed_count} interrupted recordings, "
                           f"started {started_count} missed recordings")
                
        except Exception as e:
            self.logger.error(f"Failed to resume active recordings: {e}")
    
    def _find_interrupted_recordings(self) -> List[Recording]:
        """Find recordings that were interrupted when system went down."""
        try:
            session = self.db_manager.get_session()
            try:
                now = datetime.now()
                
                # Find recordings in STARTING or RECORDING state that haven't ended yet
                interrupted_recordings = session.query(Recording).filter(
                    Recording.status.in_([RecordingState.STARTING.value, RecordingState.RECORDING.value]),
                    Recording.end_time > now
                ).all()
                
                self.logger.info(f"Found {len(interrupted_recordings)} interrupted recordings to resume")
                return interrupted_recordings
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to find interrupted recordings: {e}")
            return []
    
    def _resume_interrupted_recording(self, recording: Recording) -> bool:
        """Resume an interrupted recording."""
        try:
            session = self.db_manager.get_session()
            try:
                now = datetime.now()
                
                # Check if recording should have ended
                if now >= recording.end_time:
                    self.logger.info(f"Recording {recording.id} exceeded end time, finalizing")
                    # Mark as partial and try to finalize any existing segments
                    recording.status = RecordingState.PARTIAL.value
                    session.commit()
                    return False
                
                # Get show information
                show = session.query(Show).filter_by(id=recording.show_id).first()
                if not show:
                    self.logger.error(f"Show not found for recording {recording.id}")
                    recording.status = RecordingState.FAILED.value
                    session.commit()
                    return False
                
                # Calculate remaining duration
                remaining_seconds = (recording.end_time - now).total_seconds()
                remaining_minutes = max(1, round(remaining_seconds / 60))
                
                self.logger.info(f"Resuming interrupted recording {recording.id} with {remaining_minutes} minutes remaining")
                
                # Resume the recording session as a recovery segment
                success = self._start_recording_session(
                    recording_id=recording.id,
                    show_id=recording.show_id,
                    show_name=show.name,
                    stream_url=show.stream_url,
                    output_path=recording.file_path,
                    start_time=recording.start_time,
                    end_time=recording.end_time,
                    duration_minutes=remaining_minutes,
                    schedule_id=recording.schedule_id
                )
                
                if success:
                    # Update session to track this as a recovery
                    if recording.id in self.active_sessions:
                        session_info = self.active_sessions[recording.id]
                        session_info.interruption_count += 1
                        session_info.segment_count += 1
                
                return success
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to resume interrupted recording {recording.id}: {e}")
            return False
    
    def _find_missed_scheduled_recordings(self) -> List[Dict[str, Any]]:
        """Find schedules that should have triggered while system was down."""
        try:
            session = self.db_manager.get_session()
            try:
                now = datetime.now()
                missed_recordings = []
                
                # Get all active schedules
                active_schedules = session.query(Schedule).filter(
                    Schedule.status == 'active'
                ).all()
                
                self.logger.debug(f"Checking {len(active_schedules)} active schedules for missed recordings")
                
                for schedule in active_schedules:
                    # Calculate when this schedule should have last triggered
                    last_expected_trigger = self._calculate_last_expected_trigger(schedule, now)
                    
                    if last_expected_trigger:
                        # Check if we have a recording for this expected trigger
                        # Allow 5-minute window around expected start time
                        existing_recording = session.query(Recording).filter(
                            Recording.schedule_id == schedule.id,
                            Recording.start_time >= last_expected_trigger - timedelta(minutes=5),
                            Recording.start_time <= last_expected_trigger + timedelta(minutes=5)
                        ).first()
                        
                        if not existing_recording:
                            # We missed this scheduled recording
                            expected_end_time = last_expected_trigger + timedelta(minutes=schedule.duration_minutes)
                            
                            # Add grace period for recordings that just ended
                            grace_period = timedelta(seconds=30)
                            
                            if now < expected_end_time + grace_period:
                                # Still within recording window (or just ended) - we can catch up!
                                remaining_seconds = (expected_end_time - now).total_seconds()
                                remaining_minutes = max(1, round(remaining_seconds / 60))
                                
                                missed_recordings.append({
                                    'schedule': schedule,
                                    'expected_start': last_expected_trigger,
                                    'expected_end': expected_end_time,
                                    'remaining_minutes': remaining_minutes
                                })
                                
                                self.logger.info(f"Found missed recording for schedule {schedule.id}: "
                                               f"expected at {last_expected_trigger}, {remaining_minutes} minutes remaining")
                
                self.logger.info(f"Found {len(missed_recordings)} missed scheduled recordings")
                return missed_recordings
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to find missed scheduled recordings: {e}")
            return []
    
    def _calculate_last_expected_trigger(self, schedule: Schedule, current_time: datetime) -> Optional[datetime]:
        """Calculate when this schedule should have last triggered."""
        try:
            if schedule.schedule_type == ScheduleType.ONE_TIME.value:
                # One-time schedule
                if schedule.start_time <= current_time:
                    return schedule.start_time
            
            elif schedule.schedule_type == ScheduleType.DAILY.value:
                # Daily schedule - find the most recent daily occurrence
                today = current_time.date()
                expected_time = datetime.combine(today, schedule.start_time.time())
                
                if expected_time <= current_time:
                    return expected_time
                else:
                    # Yesterday's occurrence
                    return expected_time - timedelta(days=1)
            
            elif schedule.schedule_type == ScheduleType.WEEKLY.value:
                # Weekly schedule - find the most recent weekly occurrence
                target_weekday = schedule.start_time.weekday()
                current_weekday = current_time.weekday()
                
                # Calculate days since the target weekday
                days_since_target = (current_weekday - target_weekday) % 7
                
                if days_since_target == 0:
                    # Today is the target day
                    expected_time = datetime.combine(current_time.date(), schedule.start_time.time())
                    if expected_time <= current_time:
                        return expected_time
                    else:
                        # Last week's occurrence
                        return expected_time - timedelta(days=7)
                else:
                    # Previous occurrence
                    last_occurrence_date = current_time.date() - timedelta(days=days_since_target)
                    return datetime.combine(last_occurrence_date, schedule.start_time.time())
            
            elif schedule.schedule_type == ScheduleType.WEEKDAYS.value:
                # Weekdays schedule (Monday-Friday)
                current_weekday = current_time.weekday()
                
                if current_weekday < 5:  # Monday=0, Friday=4
                    # Today is a weekday
                    expected_time = datetime.combine(current_time.date(), schedule.start_time.time())
                    if expected_time <= current_time:
                        return expected_time
                
                # Find the most recent weekday
                days_back = 1
                while days_back <= 7:
                    check_date = current_time.date() - timedelta(days=days_back)
                    if check_date.weekday() < 5:  # Is a weekday
                        return datetime.combine(check_date, schedule.start_time.time())
                    days_back += 1
            
            elif schedule.schedule_type == ScheduleType.CUSTOM_CRON.value:
                # For custom cron, we'd need to parse the cron expression
                # This is complex, so for now we'll skip custom cron schedules
                self.logger.debug(f"Skipping custom cron schedule {schedule.id} for missed recording detection")
                return None
            
            return None
            
        except Exception as e:
            self.logger.error(f"Failed to calculate last expected trigger for schedule {schedule.id}: {e}")
            return None
    
    def _start_missed_recording(self, missed_info: Dict[str, Any]) -> bool:
        """Start a recording that was missed while system was down."""
        try:
            schedule = missed_info['schedule']
            remaining_minutes = missed_info['remaining_minutes']
            
            if remaining_minutes < 1:
                self.logger.info(f"Missed recording for schedule {schedule.id} - too late to start")
                return False
            
            session = self.db_manager.get_session()
            try:
                # Get show information
                show = session.query(Show).filter_by(id=schedule.show_id).first()
                if not show:
                    self.logger.error(f"Show not found for schedule {schedule.id}")
                    return False
                
                # Generate recording ID and paths
                recording_id = f"missed_{int(datetime.now().timestamp())}_{str(uuid.uuid4())[:8]}"
                
                # Generate output path using expected start time for proper file naming
                output_path = self.filesystem_manager.generate_recording_path(
                    show.name, missed_info['expected_start'], show.output_format
                )
                
                # Create recording record (backdated to expected start time)
                recording = Recording(
                    id=recording_id,
                    show_id=schedule.show_id,
                    schedule_id=schedule.id,
                    start_time=missed_info['expected_start'],  # Backdate to when it should have started
                    end_time=missed_info['expected_end'],
                    status=RecordingState.STARTING.value,
                    file_path=str(output_path)
                )
                session.add(recording)
                session.commit()
                
                self.logger.info(f"Starting missed recording {recording_id} for show '{show.name}' "
                               f"with {remaining_minutes} minutes remaining")
                
                # Start recording with remaining time
                success = self._start_recording_session(
                    recording_id=recording_id,
                    show_id=show.id,
                    show_name=show.name,
                    stream_url=show.stream_url,
                    output_path=str(output_path),
                    start_time=datetime.now(),  # Actual start time is now
                    end_time=missed_info['expected_end'],  # But end time remains as scheduled
                    duration_minutes=remaining_minutes,
                    schedule_id=schedule.id
                )
                
                if not success:
                    # Update recording status to failed
                    recording.status = RecordingState.FAILED.value
                    recording.error_message = "Failed to start missed recording"
                    session.commit()
                
                return success
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to start missed recording: {e}")
            return False


# Global recording manager instance (will be initialized with proper dependencies)
recording_manager: Optional[RecordingManager] = None