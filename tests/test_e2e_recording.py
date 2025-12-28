#!/usr/bin/env python3
"""
End-to-end integration test for the core recording system.

This test validates that all components work together correctly for basic
recording functionality without external dependencies.
"""

import pytest
import tempfile
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock

# Add parent directory to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import DatabaseManager, Show, Recording
from recording_manager import RecordingManager, RecordingState
from audio_recorder import RecordingStatus
from logging_config import setup_logging

# Set up logging for tests
setup_logging()


def test_end_to_end_recording_workflow():
    """
    Test the complete recording workflow from show creation to recording completion.
    
    This test validates:
    1. Database setup and show creation
    2. Recording manager initialization
    3. Manual recording start
    4. Recording monitoring and status tracking
    5. Recording completion and cleanup
    6. File system operations
    7. Database persistence
    """
    # Create temporary database
    temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
    temp_db.close()
    
    try:
        # Initialize database
        db_url = f"sqlite:///{temp_db.name}"
        db_manager = DatabaseManager(db_url)
        db_manager.create_tables()
        db_manager.initialize_default_config()
        
        # Create a test show
        session = db_manager.get_session()
        try:
            test_show = Show(
                name="E2E Test Show",
                stream_url="http://example.com/test_stream.mp3",
                output_format="mp3"
            )
            session.add(test_show)
            session.commit()
            show_id = test_show.id
        finally:
            session.close()
        
        # Initialize recording manager
        recording_manager = RecordingManager(db_manager)
        
        # Mock FFmpeg and file operations to avoid actual recording
        with patch('audio_recorder.subprocess.Popen') as mock_popen:
            # Create mock process that simulates successful recording
            mock_process = MagicMock()
            mock_process.poll.return_value = None  # Process running
            mock_process.pid = 12345
            mock_process.returncode = 0  # Will be set when process "completes"
            mock_popen.return_value = mock_process
            
            with patch('audio_recorder.threading.Thread') as mock_thread:
                mock_thread_instance = MagicMock()
                mock_thread.return_value = mock_thread_instance
                
                with patch('os.path.exists') as mock_exists:
                    mock_exists.return_value = True
                    
                    with patch('os.path.getsize') as mock_getsize:
                        mock_getsize.return_value = 1024 * 1024  # 1MB file
                        
                        with patch('audio_recorder.subprocess.run') as mock_ffprobe:
                            # Mock FFprobe to return 300 seconds (5 minutes)
                            mock_ffprobe.return_value.returncode = 0
                            mock_ffprobe.return_value.stdout = "300.0"
                            
                            try:
                                # Start recording manager
                                recording_manager.start()
                                
                                # Test 1: Start manual recording
                                print("Starting manual recording...")
                                recording_id = recording_manager.start_manual_recording(
                                    show_id=show_id,
                                    duration_minutes=5
                                )
                                
                                assert recording_id is not None, "Recording ID should be returned"
                                assert recording_id.startswith("manual_"), "Recording ID should have manual prefix"
                                
                                # Test 2: Verify recording is tracked
                                print("Verifying recording tracking...")
                                active_recordings = recording_manager.list_active_recordings()
                                assert len(active_recordings) == 1, "Should have one active recording"
                                assert active_recordings[0]['recording_id'] == recording_id
                                assert active_recordings[0]['show_name'] == "E2E Test Show"
                                
                                # Test 3: Check recording status
                                print("Checking recording status...")
                                status = recording_manager.get_recording_status(recording_id)
                                assert status is not None, "Should return recording status"
                                assert status['recording_id'] == recording_id
                                assert status['is_active'] == True
                                assert status['state'] in [RecordingState.STARTING.value, RecordingState.RECORDING.value]
                                
                                # Test 4: Simulate recording completion
                                print("Simulating recording completion...")
                                # Set process as completed
                                mock_process.poll.return_value = 0
                                mock_process.returncode = 0
                                
                                # Mock segment merging success
                                with patch.object(recording_manager.audio_recorder, 'merge_segments_and_finalize') as mock_merge:
                                    mock_merge.return_value = True
                                    
                                    # Stop the recording
                                    success = recording_manager.stop_recording(recording_id)
                                    assert success, "Recording should stop successfully"
                                
                                # Test 5: Verify recording completion in database
                                print("Verifying database persistence...")
                                session = db_manager.get_session()
                                try:
                                    recording = session.query(Recording).filter_by(id=recording_id).first()
                                    assert recording is not None, "Recording should be persisted in database"
                                    assert recording.show_id == show_id
                                    assert recording.status in [RecordingState.COMPLETE.value, RecordingState.PARTIAL.value]
                                    assert recording.file_path is not None
                                    assert recording.start_time is not None
                                    assert recording.end_time is not None
                                finally:
                                    session.close()
                                
                                # Test 6: Verify cleanup
                                print("Verifying cleanup...")
                                active_recordings_after = recording_manager.list_active_recordings()
                                assert len(active_recordings_after) == 0, "Should have no active recordings after completion"
                                
                                print("✅ End-to-end recording workflow completed successfully!")
                                
                            finally:
                                # Clean up recording manager
                                recording_manager.stop()
    
    finally:
        # Clean up temporary database
        try:
            os.unlink(temp_db.name)
        except OSError:
            pass


def test_concurrent_recordings():
    """
    Test that multiple recordings can run concurrently.
    """
    # Create temporary database
    temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
    temp_db.close()
    
    try:
        # Initialize database
        db_url = f"sqlite:///{temp_db.name}"
        db_manager = DatabaseManager(db_url)
        db_manager.create_tables()
        db_manager.initialize_default_config()
        
        # Create test shows
        session = db_manager.get_session()
        try:
            show1 = Show(name="Show 1", stream_url="http://example.com/stream1.mp3", output_format="mp3")
            show2 = Show(name="Show 2", stream_url="http://example.com/stream2.mp3", output_format="mp3")
            session.add_all([show1, show2])
            session.commit()
            show1_id, show2_id = show1.id, show2.id
        finally:
            session.close()
        
        # Initialize recording manager
        recording_manager = RecordingManager(db_manager)
        
        # Mock FFmpeg operations
        with patch('audio_recorder.subprocess.Popen') as mock_popen:
            mock_process = MagicMock()
            mock_process.poll.return_value = None
            mock_process.pid = 12345
            mock_popen.return_value = mock_process
            
            with patch('audio_recorder.threading.Thread'):
                try:
                    recording_manager.start()
                    
                    # Start two concurrent recordings
                    print("Starting concurrent recordings...")
                    recording1_id = recording_manager.start_manual_recording(show1_id, 3)
                    recording2_id = recording_manager.start_manual_recording(show2_id, 3)
                    
                    # Verify both recordings are active
                    active_recordings = recording_manager.list_active_recordings()
                    assert len(active_recordings) == 2, "Should have two active recordings"
                    
                    recording_ids = {r['recording_id'] for r in active_recordings}
                    assert recording1_id in recording_ids, "Recording 1 should be active"
                    assert recording2_id in recording_ids, "Recording 2 should be active"
                    
                    print("✅ Concurrent recordings test passed!")
                    
                finally:
                    recording_manager.stop()
    
    finally:
        try:
            os.unlink(temp_db.name)
        except OSError:
            pass


def test_recovery_system_integration():
    """
    Test that the recovery system integrates properly with the recording manager.
    """
    # Create temporary database
    temp_db = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
    temp_db.close()
    
    try:
        # Initialize database
        db_url = f"sqlite:///{temp_db.name}"
        db_manager = DatabaseManager(db_url)
        db_manager.create_tables()
        db_manager.initialize_default_config()
        
        # Create test show
        session = db_manager.get_session()
        try:
            test_show = Show(name="Recovery Test", stream_url="http://example.com/stream.mp3", output_format="mp3")
            session.add(test_show)
            session.commit()
            show_id = test_show.id
        finally:
            session.close()
        
        # Initialize recording manager
        recording_manager = RecordingManager(db_manager)
        
        # Mock FFmpeg operations
        with patch('audio_recorder.subprocess.Popen') as mock_popen:
            mock_process = MagicMock()
            mock_process.poll.return_value = None
            mock_process.pid = 12345
            mock_popen.return_value = mock_process
            
            with patch('audio_recorder.threading.Thread'):
                try:
                    recording_manager.start()
                    
                    # Start recording
                    print("Testing recovery system integration...")
                    recording_id = recording_manager.start_manual_recording(show_id, 2)
                    
                    # Verify recovery settings are configured
                    assert recording_manager.recovery_interval_minutes == 2, "Recovery interval should be 2 minutes"
                    assert recording_manager.max_recovery_attempts == 30, "Max recovery attempts should be 30"
                    
                    # Verify recovery thread is running
                    assert recording_manager.recovery_thread is not None, "Recovery thread should be started"
                    assert recording_manager.recovery_thread.is_alive(), "Recovery thread should be alive"
                    
                    # Verify audio recorder has recovery capabilities
                    audio_recorder = recording_manager.audio_recorder
                    assert audio_recorder.max_segments == 100, "Max segments should be 100"
                    assert audio_recorder.file_size_check_interval == 30, "File size check interval should be 30 seconds"
                    
                    print("✅ Recovery system integration test passed!")
                    
                finally:
                    recording_manager.stop()
    
    finally:
        try:
            os.unlink(temp_db.name)
        except OSError:
            pass


if __name__ == "__main__":
    test_end_to_end_recording_workflow()
    test_concurrent_recordings()
    test_recovery_system_integration()
    print("🎉 All end-to-end tests passed!")