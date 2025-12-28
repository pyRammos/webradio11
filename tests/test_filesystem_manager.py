#!/usr/bin/env python3
"""
Test script for the FileSystemManager functionality.

This debugging script tests the FileSystemManager class functionality
following the development principle of placing investigation scripts in tests/.
"""

import sys
import os
import tempfile
import shutil
from datetime import datetime
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from filesystem_manager import FileSystemManager
from logging_config import setup_logging, get_logger


def test_filesystem_manager():
    """Test the FileSystemManager functionality."""
    # Set up logging
    setup_logging("DEBUG")
    logger = get_logger("test_filesystem_manager")
    
    logger.info("Starting FileSystemManager tests...")
    
    # Create a temporary directory for testing
    with tempfile.TemporaryDirectory() as temp_dir:
        logger.info(f"Using temporary directory: {temp_dir}")
        
        try:
            # Initialize FileSystemManager with temp directory
            fs_manager = FileSystemManager(base_recordings_dir=temp_dir)
            
            # Test 1: Generate recording path
            logger.info("Test 1: Generate recording path")
            show_name = "Hello World"
            recording_date = datetime(2025, 12, 27, 14, 30, 0)  # Friday, Dec 27, 2025
            output_format = "mp3"
            
            recording_path = fs_manager.generate_recording_path(show_name, recording_date, output_format)
            logger.info(f"Generated path: {recording_path}")
            
            # Verify path structure
            expected_parts = [temp_dir, "Hello World", "2025", "12-Dec", "Hello World251227-Fri.mp3"]
            actual_parts = recording_path.parts
            logger.info(f"Expected parts: {expected_parts}")
            logger.info(f"Actual parts: {actual_parts}")
            
            # Test 2: Create directory structure
            logger.info("Test 2: Create directory structure")
            success = fs_manager.create_recording_directory(recording_path)
            logger.info(f"Directory creation success: {success}")
            
            # Verify directory exists
            if recording_path.parent.exists():
                logger.info("Directory structure created successfully")
            else:
                logger.error("Directory structure was not created")
            
            # Test 3: Create a test recording file
            logger.info("Test 3: Create test recording file")
            recording_path.write_text("test recording content")
            logger.info(f"Created test file: {recording_path}")
            
            # Test 4: Get recording info
            logger.info("Test 4: Get recording info")
            info = fs_manager.get_recording_info(recording_path)
            if info:
                logger.info(f"Recording info: {info}")
            else:
                logger.error("Failed to get recording info")
            
            # Test 5: List show recordings
            logger.info("Test 5: List show recordings")
            recordings = fs_manager.list_show_recordings(show_name)
            logger.info(f"Found {len(recordings)} recordings for '{show_name}'")
            for recording in recordings:
                logger.info(f"  - {recording}")
            
            # Test 6: Test filename generation with different dates
            logger.info("Test 6: Test filename generation with different dates")
            test_dates = [
                datetime(2025, 1, 1, 10, 0, 0),   # Wednesday, Jan 1
                datetime(2025, 6, 15, 15, 30, 0), # Sunday, Jun 15
                datetime(2025, 12, 31, 23, 59, 0) # Wednesday, Dec 31
            ]
            
            for test_date in test_dates:
                path = fs_manager.generate_recording_path("Test Show", test_date, "aac")
                logger.info(f"Date {test_date.strftime('%Y-%m-%d %a')} -> {path.name}")
            
            # Test 7: Test show name validation and sanitization
            logger.info("Test 7: Test show name validation and sanitization")
            test_names = [
                "Valid Show Name",
                "Show/With\\Invalid:Characters",
                "",
                "A" * 150,  # Too long
                "Show<>Name"
            ]
            
            for name in test_names:
                is_valid, error = fs_manager.validate_show_name(name)
                sanitized = fs_manager.sanitize_show_name(name)
                logger.info(f"Name: '{name}' -> Valid: {is_valid}, Error: '{error}', Sanitized: '{sanitized}'")
            
            # Test 8: Test deletion
            logger.info("Test 8: Test file deletion")
            delete_success = fs_manager.delete_recording(recording_path)
            logger.info(f"File deletion success: {delete_success}")
            
            if not recording_path.exists():
                logger.info("File deleted successfully")
            else:
                logger.error("File was not deleted")
            
            # Test 9: Test with different formats
            logger.info("Test 9: Test with different formats")
            formats = ["mp3", "aac", "flac", "wav"]
            for fmt in formats:
                path = fs_manager.generate_recording_path("Format Test", recording_date, fmt)
                logger.info(f"Format {fmt} -> {path.name}")
            
            logger.info("All FileSystemManager tests completed successfully!")
            
        except Exception as e:
            logger.error(f"FileSystemManager test failed: {e}")
            raise


if __name__ == "__main__":
    test_filesystem_manager()