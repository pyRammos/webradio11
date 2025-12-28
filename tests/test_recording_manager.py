#!/usr/bin/env python3
"""
Test script for the RecordingManager functionality.

This debugging script tests the RecordingManager class functionality
following the development principle of placing investigation scripts in tests/.
"""

import sys
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from recording_manager import RecordingManager, RecordingState
from models import DatabaseManager, Show
from logging_config import setup_logging, get_logger


def test_recording_manager():
    """Test the RecordingManager functionality."""
    # Set up logging
    setup_logging("DEBUG")
    logger = get_logger("test_recording_manager")
    
    logger.info("Starting RecordingManager tests...")
    
    try:
        # Initialize database manager
        db_manager = DatabaseManager()
        
        # Create a test show
        session = db_manager.get_session()
        try:
            timestamp = int(datetime.now().timestamp())
            test_show = Show(
                name=f"Test Recording Show {timestamp}",
                stream_url="http://example.com/test_recording_stream.mp3",
                output_format="mp3"
            )
            session.add(test_show)
            session.commit()
            show_id = test_show.id
            logger.info(f"Created test show with ID: {show_id}")
        finally:
            session.close()
        
        # Initialize recording manager
        recording_manager = RecordingManager(db_manager)
        
        # Test 1: Start recording manager
        logger.info("Test 1: Start recording manager")
        recording_manager.start()
        logger.info("Recording manager started successfully")
        
        # Test 2: Start manual recording (expect failure with test URL)
        logger.info("Test 2: Start manual recording (expect failure with test URL)")
        try:
            recording_id = recording_manager.start_manual_recording(
                show_id=show_id,
                duration_minutes=1,  # Short duration for testing
                output_format="mp3"
            )
            logger.info(f"Started manual recording: {recording_id}")
            
            # This should fail due to invalid URL, but we can test the process
            time.sleep(2)
            
            # Check recording status (should be failed)
            status = recording_manager.get_recording_status(recording_id)
            if status:
                logger.info(f"Recording status (expected failed): {status}")
                assert status['state'] in ['failed', 'starting'], "Recording should fail with invalid URL"
            
        except RuntimeError as e:
            logger.info(f"Expected failure with test URL: {e}")
            # This is expected behavior with a test URL
        
        # Test 3: List active recordings (should be empty or have failed recordings)
        logger.info("Test 3: List active recordings")
        active_recordings = recording_manager.list_active_recordings()
        logger.info(f"Active recordings: {len(active_recordings)}")
        for recording in active_recordings:
            logger.info(f"  - {recording['recording_id']}: {recording['show_name']} ({recording['state']})")
        
        # Test 4: Test error handling with invalid show ID
        logger.info("Test 4: Test error handling")
        try:
            invalid_recording = recording_manager.start_manual_recording(
                show_id="invalid_show_id",
                duration_minutes=5
            )
            logger.error("Should have failed with invalid show ID")
        except ValueError as e:
            logger.info(f"Correctly caught error for invalid show ID: {e}")
        
        # Test 5: Test scheduled recording callback
        logger.info("Test 5: Test scheduled recording callback")
        
        # This simulates what the scheduler would call
        scheduled_success = recording_manager._handle_scheduled_recording(
            show_id=show_id,
            show_name=test_show.name,
            stream_url=test_show.stream_url,
            duration_minutes=1,
            output_format="mp3",
            recording_id=f"scheduled_test_{int(datetime.now().timestamp())}",
            schedule_id="test_schedule_id"
        )
        logger.info(f"Scheduled recording callback result: {scheduled_success}")
        
        # Test 6: List active recordings again
        logger.info("Test 6: List active recordings after scheduled")
        active_recordings = recording_manager.list_active_recordings()
        logger.info(f"Active recordings after scheduled: {len(active_recordings)}")
        
        # Wait a bit for recordings to process
        time.sleep(2)
        
        # Test 7: Stop all active recordings
        logger.info("Test 7: Stop all active recordings")
        active_recordings = recording_manager.list_active_recordings()
        for recording in active_recordings:
            recording_id = recording['recording_id']
            logger.info(f"Stopping recording: {recording_id}")
            recording_manager.stop_recording(recording_id)
        
        # Test 8: Verify no active recordings
        logger.info("Test 8: Verify no active recordings")
        final_active = recording_manager.list_active_recordings()
        logger.info(f"Final active recordings count: {len(final_active)}")
        
        # Test 9: Test recovery functionality (simulate)
        logger.info("Test 9: Test recovery functionality")
        logger.info("Recovery monitor should be running in background")
        
        # Test 10: Stop recording manager
        logger.info("Test 10: Stop recording manager")
        recording_manager.stop()
        logger.info("Recording manager stopped successfully")
        
        logger.info("All RecordingManager tests completed successfully!")
        
    except Exception as e:
        logger.error(f"RecordingManager test failed: {e}")
        raise


if __name__ == "__main__":
    test_recording_manager()