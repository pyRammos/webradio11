#!/usr/bin/env python3
"""
Schedule defaults and stream format detection for radio recording system.

This module provides functionality for generating default schedule values
and auto-detecting stream formats using ffprobe.
"""

import subprocess
import json
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass

from config_manager import ConfigurationManager
from logging_config import get_logger

logger = get_logger("schedule_defaults")


@dataclass
class StreamInfo:
    """Information about an audio stream."""
    format: str
    codec: str
    bitrate: Optional[int]
    sample_rate: Optional[int]
    channels: Optional[int]
    duration: Optional[float]
    is_live: bool
    error_message: Optional[str] = None


@dataclass
class ScheduleDefaults:
    """Default values for schedule creation."""
    start_offset_minutes: int
    duration_minutes: int
    output_format: str
    auto_detect_format: bool


class ScheduleDefaultsManager:
    """
    Manages schedule defaults and stream format detection.
    
    This class provides functionality for generating default schedule values
    and auto-detecting stream formats using ffprobe.
    """
    
    def __init__(self, config_manager: Optional[ConfigurationManager] = None):
        """
        Initialize the schedule defaults manager.
        
        Args:
            config_manager: Configuration manager instance (optional)
        """
        self.config_manager = config_manager or ConfigurationManager()
        self.logger = logger
        
        self.logger.info("Schedule defaults manager initialized")
    
    def get_schedule_defaults(self) -> ScheduleDefaults:
        """
        Get the current schedule defaults.
        
        Returns:
            ScheduleDefaults object with current default values
        """
        try:
            defaults = self.config_manager.get_schedule_defaults()
            
            return ScheduleDefaults(
                start_offset_minutes=defaults.default_start_offset_minutes,
                duration_minutes=defaults.default_duration_minutes,
                output_format=self._determine_default_format(),
                auto_detect_format=defaults.auto_detect_format
            )
            
        except Exception as e:
            self.logger.error(f"Failed to get schedule defaults: {e}")
            # Return hardcoded defaults as fallback
            return ScheduleDefaults(
                start_offset_minutes=2,
                duration_minutes=5,
                output_format="mp3",
                auto_detect_format=True
            )
    
    def generate_default_schedule_values(self, stream_url: Optional[str] = None) -> Dict[str, Any]:
        """
        Generate default values for a new schedule.
        
        Args:
            stream_url: Stream URL for format detection (optional)
            
        Returns:
            Dictionary with default schedule values
        """
        try:
            defaults = self.get_schedule_defaults()
            
            # Calculate default start time (now + offset)
            start_time = datetime.now() + timedelta(minutes=defaults.start_offset_minutes)
            
            # Determine output format
            output_format = defaults.output_format
            if stream_url and defaults.auto_detect_format:
                detected_format = self.detect_stream_format(stream_url)
                if detected_format and not detected_format.error_message:
                    output_format = detected_format.format
                    self.logger.info(f"Auto-detected format: {output_format} for stream: {stream_url}")
            
            return {
                'start_time': start_time,
                'duration_minutes': defaults.duration_minutes,
                'output_format': output_format,
                'auto_detected': stream_url is not None and defaults.auto_detect_format
            }
            
        except Exception as e:
            self.logger.error(f"Failed to generate default schedule values: {e}")
            # Return hardcoded defaults as fallback
            return {
                'start_time': datetime.now() + timedelta(minutes=2),
                'duration_minutes': 5,
                'output_format': 'mp3',
                'auto_detected': False
            }
    
    def detect_stream_format(self, stream_url: str, timeout_seconds: int = 10) -> StreamInfo:
        """
        Detect the format and properties of an audio stream using ffprobe.
        
        Args:
            stream_url: URL of the audio stream
            timeout_seconds: Timeout for the detection process
            
        Returns:
            StreamInfo object with detected information
        """
        try:
            self.logger.debug(f"Detecting stream format for: {stream_url}")
            
            # Build ffprobe command
            cmd = [
                'ffprobe',
                '-v', 'quiet',
                '-print_format', 'json',
                '-show_format',
                '-show_streams',
                '-analyzeduration', '5000000',  # 5 seconds
                '-probesize', '5000000',        # 5MB
                stream_url
            ]
            
            # Execute ffprobe
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_seconds
            )
            
            if result.returncode != 0:
                error_msg = result.stderr.strip() if result.stderr else "Unknown ffprobe error"
                self.logger.warning(f"ffprobe failed for {stream_url}: {error_msg}")
                return StreamInfo(
                    format="mp3",  # Default fallback
                    codec="unknown",
                    bitrate=None,
                    sample_rate=None,
                    channels=None,
                    duration=None,
                    is_live=True,
                    error_message=error_msg
                )
            
            # Parse JSON output
            probe_data = json.loads(result.stdout)
            
            # Extract format information
            format_info = probe_data.get('format', {})
            streams = probe_data.get('streams', [])
            
            # Find the first audio stream
            audio_stream = None
            for stream in streams:
                if stream.get('codec_type') == 'audio':
                    audio_stream = stream
                    break
            
            if not audio_stream:
                self.logger.warning(f"No audio stream found in {stream_url}")
                return StreamInfo(
                    format="mp3",  # Default fallback
                    codec="unknown",
                    bitrate=None,
                    sample_rate=None,
                    channels=None,
                    duration=None,
                    is_live=True,
                    error_message="No audio stream found"
                )
            
            # Extract stream properties
            format_name = format_info.get('format_name', '').lower()
            codec_name = audio_stream.get('codec_name', '').lower()
            
            # Determine output format based on detected format/codec
            output_format = self._determine_output_format(format_name, codec_name)
            
            # Extract numeric properties
            bitrate = self._safe_int(audio_stream.get('bit_rate'))
            sample_rate = self._safe_int(audio_stream.get('sample_rate'))
            channels = self._safe_int(audio_stream.get('channels'))
            duration = self._safe_float(format_info.get('duration'))
            
            # Determine if it's a live stream (no duration or very long duration)
            is_live = duration is None or duration > 86400  # More than 24 hours
            
            stream_info = StreamInfo(
                format=output_format,
                codec=codec_name,
                bitrate=bitrate,
                sample_rate=sample_rate,
                channels=channels,
                duration=duration,
                is_live=is_live
            )
            
            self.logger.info(f"Detected stream info for {stream_url}: format={output_format}, codec={codec_name}, live={is_live}")
            return stream_info
            
        except subprocess.TimeoutExpired:
            error_msg = f"Stream detection timed out after {timeout_seconds} seconds"
            self.logger.warning(f"Stream detection timeout for {stream_url}")
            return StreamInfo(
                format="mp3",
                codec="unknown",
                bitrate=None,
                sample_rate=None,
                channels=None,
                duration=None,
                is_live=True,
                error_message=error_msg
            )
            
        except json.JSONDecodeError as e:
            error_msg = f"Failed to parse ffprobe output: {e}"
            self.logger.error(f"JSON decode error for {stream_url}: {e}")
            return StreamInfo(
                format="mp3",
                codec="unknown",
                bitrate=None,
                sample_rate=None,
                channels=None,
                duration=None,
                is_live=True,
                error_message=error_msg
            )
            
        except Exception as e:
            error_msg = f"Stream detection failed: {e}"
            self.logger.error(f"Stream detection error for {stream_url}: {e}")
            return StreamInfo(
                format="mp3",
                codec="unknown",
                bitrate=None,
                sample_rate=None,
                channels=None,
                duration=None,
                is_live=True,
                error_message=error_msg
            )
    
    def validate_stream_url(self, stream_url: str, timeout_seconds: int = 5) -> Tuple[bool, str]:
        """
        Validate that a stream URL is accessible and contains audio.
        
        Args:
            stream_url: URL to validate
            timeout_seconds: Timeout for validation
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            self.logger.debug(f"Validating stream URL: {stream_url}")
            
            stream_info = self.detect_stream_format(stream_url, timeout_seconds)
            
            if stream_info.error_message:
                return False, stream_info.error_message
            
            # Additional validation checks
            if stream_info.codec == "unknown":
                return False, "Could not detect audio codec"
            
            self.logger.info(f"Stream URL validation successful: {stream_url}")
            return True, ""
            
        except Exception as e:
            error_msg = f"Stream validation failed: {e}"
            self.logger.error(f"Stream validation error for {stream_url}: {e}")
            return False, error_msg
    
    def _determine_output_format(self, format_name: str, codec_name: str) -> str:
        """
        Determine the best output format based on detected format and codec.
        
        Args:
            format_name: Detected format name (will be converted to lowercase)
            codec_name: Detected codec name (will be converted to lowercase)
            
        Returns:
            Recommended output format
        """
        # Ensure inputs are lowercase for consistent matching
        format_name = format_name.lower() if format_name else ""
        codec_name = codec_name.lower() if codec_name else ""
        
        # Format mapping based on common stream formats
        format_mapping = {
            # Direct format matches
            'mp3': 'mp3',
            'aac': 'aac',
            'flac': 'flac',
            'ogg': 'ogg',
            'wav': 'wav',
            
            # Codec-based mapping
            'mp3float': 'mp3',
            'aac_latm': 'aac',
            'aac_adts': 'aac',
            'vorbis': 'ogg',
            'opus': 'ogg',
            'pcm_s16le': 'wav',
            'pcm_s24le': 'wav',
            
            # Container format mapping
            'hls': 'aac',  # HLS streams are often AAC
            'mpegts': 'mp3',  # MPEG-TS often contains MP3
            'adts': 'aac',  # ADTS is AAC
        }
        
        # Check format name first
        if format_name in format_mapping:
            return format_mapping[format_name]
        
        # Check codec name
        if codec_name in format_mapping:
            return format_mapping[codec_name]
        
        # Check for partial matches in format name
        for key, value in format_mapping.items():
            if key in format_name:
                return value
        
        # Check for partial matches in codec name
        for key, value in format_mapping.items():
            if key in codec_name:
                return value
        
        # Default fallback
        return 'mp3'
    
    def _determine_default_format(self) -> str:
        """
        Determine the default output format from configuration.
        
        Returns:
            Default output format string
        """
        # This could be extended to read from configuration
        # For now, return a sensible default
        return 'mp3'
    
    def _safe_int(self, value: Any) -> Optional[int]:
        """
        Safely convert a value to integer.
        
        Args:
            value: Value to convert
            
        Returns:
            Integer value or None if conversion fails
        """
        try:
            if value is None:
                return None
            return int(float(value))  # Handle string numbers
        except (ValueError, TypeError):
            return None
    
    def _safe_float(self, value: Any) -> Optional[float]:
        """
        Safely convert a value to float.
        
        Args:
            value: Value to convert
            
        Returns:
            Float value or None if conversion fails
        """
        try:
            if value is None:
                return None
            return float(value)
        except (ValueError, TypeError):
            return None


# Global schedule defaults manager instance
schedule_defaults_manager = ScheduleDefaultsManager()