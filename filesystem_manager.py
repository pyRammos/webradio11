#!/usr/bin/env python3
"""
File system management for radio recording system.

This module provides the FileSystemManager class for handling organized storage
of recordings with proper directory structure and filename generation.
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple
import calendar

from logging_config import get_logger

logger = get_logger("filesystem_manager")


class FileSystemManager:
    """
    Manages file system operations for radio recordings.
    
    This class handles directory structure creation and filename generation
    according to the format: [ShowName]/YYYY/MM-MMM/[ShowName]YYMMDD-DDD.[ext]
    
    Example: Hello/2025/12-Dec/Hello251227-Sat.mp3
    """
    
    def __init__(self, base_recordings_dir: str = "recordings"):
        """
        Initialize the file system manager.
        
        Args:
            base_recordings_dir: Base directory for all recordings (default: "recordings")
        """
        self.base_recordings_dir = Path(base_recordings_dir)
        self.logger = logger
        
        # Ensure base directory exists
        self.base_recordings_dir.mkdir(parents=True, exist_ok=True)
        self.logger.info(f"FileSystemManager initialized with base directory: {self.base_recordings_dir}")
    
    def generate_recording_path(self, show_name: str, recording_date: datetime, 
                              output_format: str) -> Path:
        """
        Generate the full path for a recording file.
        
        Args:
            show_name: Name of the show
            recording_date: Date and time of the recording
            output_format: File format extension (e.g., 'mp3', 'aac')
            
        Returns:
            Path object for the recording file
            
        Example:
            For show "Hello World" recorded on 2025-12-27 (Saturday):
            Returns: recordings/Hello World/2025/12-Dec/Hello World251227-Sat.mp3
        """
        try:
            # Generate directory structure: [ShowName]/YYYY/MM-MMM/
            year = recording_date.strftime("%Y")
            month_num = recording_date.strftime("%m")
            month_abbr = calendar.month_abbr[int(month_num)]
            month_dir = f"{month_num}-{month_abbr}"
            
            # Create directory path
            dir_path = self.base_recordings_dir / show_name / year / month_dir
            
            # Generate filename: [ShowName]YYMMDD-DDD.[ext]
            filename = self._generate_filename(show_name, recording_date, output_format)
            
            # Combine directory and filename
            full_path = dir_path / filename
            
            self.logger.debug(f"Generated recording path: {full_path}")
            return full_path
            
        except Exception as e:
            self.logger.error(f"Failed to generate recording path for show '{show_name}': {e}")
            raise
    
    def create_recording_directory(self, recording_path: Path) -> bool:
        """
        Create the directory structure for a recording path.
        
        Args:
            recording_path: Full path to the recording file
            
        Returns:
            True if directory was created successfully, False otherwise
        """
        try:
            # Get the directory part of the path
            directory = recording_path.parent
            
            # Create directory structure
            directory.mkdir(parents=True, exist_ok=True)
            
            self.logger.debug(f"Created directory structure: {directory}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to create directory for path '{recording_path}': {e}")
            return False
    
    def get_show_recordings_directory(self, show_name: str) -> Path:
        """
        Get the base directory for all recordings of a specific show.
        
        Args:
            show_name: Name of the show
            
        Returns:
            Path to the show's recordings directory
        """
        return self.base_recordings_dir / show_name
    
    def list_show_recordings(self, show_name: str) -> list[Path]:
        """
        List all recording files for a specific show.
        
        Args:
            show_name: Name of the show
            
        Returns:
            List of Path objects for all recording files
        """
        try:
            show_dir = self.get_show_recordings_directory(show_name)
            
            if not show_dir.exists():
                self.logger.debug(f"Show directory does not exist: {show_dir}")
                return []
            
            # Find all audio files recursively
            audio_extensions = {'.mp3', '.aac', '.flac', '.wav', '.m4a', '.ogg'}
            recordings = []
            
            for file_path in show_dir.rglob('*'):
                if file_path.is_file() and file_path.suffix.lower() in audio_extensions:
                    recordings.append(file_path)
            
            # Sort by modification time (newest first)
            recordings.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            
            self.logger.debug(f"Found {len(recordings)} recordings for show '{show_name}'")
            return recordings
            
        except Exception as e:
            self.logger.error(f"Failed to list recordings for show '{show_name}': {e}")
            return []
    
    def delete_recording(self, recording_path: Path) -> bool:
        """
        Delete a recording file and clean up empty directories.
        
        Args:
            recording_path: Path to the recording file to delete
            
        Returns:
            True if file was deleted successfully, False otherwise
        """
        try:
            if not recording_path.exists():
                self.logger.warning(f"Recording file does not exist: {recording_path}")
                return False
            
            # Delete the file
            recording_path.unlink()
            self.logger.info(f"Deleted recording: {recording_path}")
            
            # Clean up empty directories (but not the base recordings directory)
            current_dir = recording_path.parent
            while current_dir != self.base_recordings_dir and current_dir.exists():
                try:
                    # Only remove if directory is empty
                    current_dir.rmdir()
                    self.logger.debug(f"Removed empty directory: {current_dir}")
                    current_dir = current_dir.parent
                except OSError:
                    # Directory not empty, stop cleanup
                    break
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to delete recording '{recording_path}': {e}")
            return False
    
    def get_recording_info(self, recording_path: Path) -> Optional[dict]:
        """
        Get information about a recording file.
        
        Args:
            recording_path: Path to the recording file
            
        Returns:
            Dictionary with file information or None if file doesn't exist
        """
        try:
            if not recording_path.exists():
                return None
            
            stat = recording_path.stat()
            
            return {
                'path': str(recording_path),
                'filename': recording_path.name,
                'size_bytes': stat.st_size,
                'size_mb': round(stat.st_size / (1024 * 1024), 2),
                'created_at': datetime.fromtimestamp(stat.st_ctime),
                'modified_at': datetime.fromtimestamp(stat.st_mtime),
                'extension': recording_path.suffix.lower()
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get recording info for '{recording_path}': {e}")
            return None
    
    def _generate_filename(self, show_name: str, recording_date: datetime, 
                          output_format: str) -> str:
        """
        Generate filename according to format: [ShowName]YYMMDD-DDD.[ext]
        
        Args:
            show_name: Name of the show
            recording_date: Date and time of the recording
            output_format: File format extension
            
        Returns:
            Generated filename string
            
        Example:
            For "Hello World" on 2025-12-27 (Saturday) with mp3 format:
            Returns: "Hello World251227-Sat.mp3"
        """
        # Format date components
        year_short = recording_date.strftime("%y")  # YY
        month = recording_date.strftime("%m")       # MM
        day = recording_date.strftime("%d")         # DD
        day_abbr = recording_date.strftime("%a")    # DDD (Mon, Tue, etc.)
        
        # Ensure output format doesn't have leading dot
        if output_format.startswith('.'):
            output_format = output_format[1:]
        
        # Generate filename: [ShowName]YYMMDD-DDD.[ext]
        filename = f"{show_name}{year_short}{month}{day}-{day_abbr}.{output_format}"
        
        return filename
    
    def validate_show_name(self, show_name: str) -> Tuple[bool, str]:
        """
        Validate a show name for file system compatibility.
        
        Args:
            show_name: Show name to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not show_name or not show_name.strip():
            return False, "Show name cannot be empty"
        
        # Check for invalid characters (basic file system compatibility)
        invalid_chars = set('<>:"/\\|?*')
        if any(char in show_name for char in invalid_chars):
            return False, f"Show name contains invalid characters: {invalid_chars}"
        
        # Check length (reasonable limit for file systems)
        if len(show_name) > 100:
            return False, "Show name is too long (maximum 100 characters)"
        
        return True, ""
    
    def sanitize_show_name(self, show_name: str) -> str:
        """
        Sanitize a show name for file system compatibility.
        
        Args:
            show_name: Show name to sanitize
            
        Returns:
            Sanitized show name safe for file system use
        """
        if not show_name:
            return "Unknown_Show"
        
        # Replace invalid characters with underscores
        invalid_chars = '<>:"/\\|?*'
        sanitized = show_name
        for char in invalid_chars:
            sanitized = sanitized.replace(char, '_')
        
        # Remove leading/trailing whitespace and dots
        sanitized = sanitized.strip(' .')
        
        # Ensure it's not empty after sanitization
        if not sanitized:
            sanitized = "Unknown_Show"
        
        # Truncate if too long
        if len(sanitized) > 100:
            sanitized = sanitized[:100]
        
        return sanitized


# Global file system manager instance
filesystem_manager = FileSystemManager()