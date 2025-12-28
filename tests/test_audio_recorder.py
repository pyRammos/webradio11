#!/usr/bin/env python3
"""
Test script for the audio recorder functionality.

This debugging script tests the AudioRecorder class functionality
following the development principle of placing investigation scripts in tests/.
"""

import sys
import os
import time
import tempfile
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audio_recorder import AudioRecorder, RecordingStatus
from logging_config import setup_logging, get_logger


def test_audio_recorder():
    """Test the audio recorder functionality."""
    # Set up logging
    setup_logging("DEBUG")
    logger = get_logger("test_audio_recorder")
    
    logger.info("Starting audio recorder tests...")
    
    try:
        # Initialize audio recorder
        recorder = AudioRecorder()
        
        # Test with a test stream (we'll use a short duration for testing)
        # Note: This will fail because we don't have a real stream, but we can test the process
        test_stream_url = "http://example.com/test_stream.mp3"
        
        # Create temporary output file
        with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as temp_file:
            output_path = temp_file.name
        
        recording_id = "test_recording_001"
        
        logger.info("Testing recording start (expected to fail with test URL)...")
        
        # This should fail because the URL doesn't exist, but we can test the process
        success = recorder.start_stream_capture(
            stream_url=test_stream_url,
            output_path=output_path,
            duration_minutes=1,  # Short duration for testing
            recording_id=recording_id
        )
        
        logger.info(f"Recording start result: {success}")
        
        # Check recording status
        status = recorder.get_recording_status(recording_id)
        logger.info(f"Recording status: {status}")
        
        # Get active recordings
        active_recordings = recorder.get_active_recordings()
        logger.info(f"Active recordings: {active_recordings}")
        
        # Wait a moment for the process to fail (expected with test URL)
        time.sleep(2)
        
        # Check status again
        status = recorder.get_recording_status(recording_id)
        logger.info(f"Recording status after wait: {status}")
        
        # Get recording stats
        stats = recorder.get_recording_stats(recording_id)
        if stats:
            logger.info(f"Recording stats: {stats}")
        
        # Test stopping (should be safe even if already failed)
        stop_success = recorder.stop_recording(recording_id)
        logger.info(f"Stop recording result: {stop_success}")
        
        # Clean up
        recorder.cleanup_recording(recording_id)
        
        # Clean up temp file
        try:
            os.unlink(output_path)
        except FileNotFoundError:
            pass  # File might not have been created
        
        logger.info("Audio recorder tests completed!")
        
        # Test directory creation
        logger.info("Testing directory creation...")
        test_dir = Path("recordings/TestShow/2025/12-Dec")
        test_file = test_dir / "TestShow251227-Fri.mp3"
        
        # This should create the directory structure
        success = recorder.start_stream_capture(
            stream_url=test_stream_url,
            output_path=str(test_file),
            duration_minutes=1,
            recording_id="test_dir_creation"
        )
        
        # Check if directory was created
        if test_dir.exists():
            logger.info("Directory structure created successfully")
        else:
            logger.warning("Directory structure was not created")
        
        # Clean up
        recorder.cleanup_recording("test_dir_creation")
        
        logger.info("All audio recorder tests completed!")
        
    except Exception as e:
        logger.error(f"Audio recorder test failed: {e}")
        raise


if __name__ == "__main__":
    test_audio_recorder()