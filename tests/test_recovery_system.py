#!/usr/bin/env python3
"""
Test script for the enhanced recovery system.

This debugging script tests the segment-based recovery functionality
following the development principle of placing investigation scripts in tests/.
"""

import sys
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from recovery_journal import RecoveryJournal, JournalOperationType
from audio_recorder import AudioRecorder, RecordingStatus
from models import DatabaseManager, Show
from logging_config import setup_logging, get_logger


def test_recovery_journal():
    """Test the recovery journal functionality."""
    logger = get_logger("test_recovery_journal")
    
    logger.info("Testing Recovery Journal...")
    
    try:
        # Initialize recovery journal
        journal = RecoveryJournal("data/test_journal")
        
        # Test 1: Create journal entry
        logger.info("Test 1: Create journal entry")
        entry_id = journal.create_entry(
            recording_id="test_recording_123",
            operation_type=JournalOperationType.SEGMENT_MERGE,
            segments=["segment1.mp3", "segment2.mp3"],
            target_path="final.mp3",
            temp_path="final.mp3.merging"
        )
        logger.info(f"Created journal entry: {entry_id}")
        
        # Test 2: Update entry status
        logger.info("Test 2: Update entry status")
        journal.update_entry_status(entry_id, 'in_progress')
        
        # Test 3: Get pending entries
        logger.info("Test 3: Get pending entries")
        pending = journal.get_pending_entries()
        logger.info(f"Pending entries: {len(pending)}")
        
        # Test 4: Complete entry
        logger.info("Test 4: Complete entry")
        journal.complete_entry(entry_id)
        
        # Test 5: Verify entry removed
        logger.info("Test 5: Verify entry removed")
        final_pending = journal.get_pending_entries()
        logger.info(f"Final pending entries: {len(final_pending)}")
        
        logger.info("Recovery Journal tests completed successfully!")
        
    except Exception as e:
        logger.error(f"Recovery Journal test failed: {e}")
        raise


def test_segment_path_generation():
    """Test segment path generation."""
    logger = get_logger("test_segment_paths")
    
    logger.info("Testing Segment Path Generation...")
    
    try:
        # Initialize audio recorder
        recorder = AudioRecorder("recordings/test_temp")
        
        # Test path generation
        final_path = "recordings/TestShow/2025/12-Dec/TestShow251227-Sat.mp3"
        
        # Test 1: Primary temp path
        temp_path = recorder._generate_temp_path(final_path)
        logger.info(f"Primary temp path: {temp_path}")
        
        # Test 2: Segment paths
        for i in range(1, 4):
            segment_path = recorder._generate_segment_path(final_path, i)
            logger.info(f"Segment {i} path: {segment_path}")
        
        logger.info("Segment path generation tests completed successfully!")
        
    except Exception as e:
        logger.error(f"Segment path generation test failed: {e}")
        raise


def test_file_size_monitoring():
    """Test file size monitoring functionality."""
    logger = get_logger("test_file_monitoring")
    
    logger.info("Testing File Size Monitoring...")
    
    try:
        # Initialize audio recorder
        recorder = AudioRecorder("recordings/test_temp")
        
        # Create a test file
        test_file = Path("recordings/test_temp/test_monitoring.mp3")
        test_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Create mock recording info
        recording_id = "test_monitoring_123"
        recorder.active_recordings[recording_id] = {
            'temp_output_path': str(test_file),
            'last_file_size': 0,
            'last_size_check': datetime.now(),
            'stalled_checks': 0
        }
        
        # Test 1: Create initial file
        logger.info("Test 1: Create initial file")
        with open(test_file, 'w') as f:
            f.write("initial content")
        
        # Test 2: Check file growth (should be OK)
        logger.info("Test 2: Check initial file growth")
        is_growing = recorder._check_file_size_growth(recording_id)
        logger.info(f"File growing: {is_growing}")
        
        # Test 3: Simulate stalled file (no growth)
        logger.info("Test 3: Simulate stalled file")
        # Manually set last check time to trigger stall detection
        recorder.active_recordings[recording_id]['last_size_check'] = datetime.now() - timedelta(seconds=35)
        is_growing = recorder._check_file_size_growth(recording_id)
        logger.info(f"File growing after stall simulation: {is_growing}")
        
        # Clean up
        test_file.unlink(missing_ok=True)
        
        logger.info("File size monitoring tests completed successfully!")
        
    except Exception as e:
        logger.error(f"File size monitoring test failed: {e}")
        raise


def test_ffprobe_duration():
    """Test FFprobe duration measurement."""
    logger = get_logger("test_ffprobe")
    
    logger.info("Testing FFprobe Duration Measurement...")
    
    try:
        # Initialize audio recorder
        recorder = AudioRecorder("recordings/test_temp")
        
        # Test with non-existent file (should return 0)
        logger.info("Test 1: Non-existent file")
        duration = recorder.get_merged_duration_with_ffprobe("nonexistent.mp3")
        logger.info(f"Duration for non-existent file: {duration} seconds")
        
        # Note: We can't test with real audio files without ffprobe installed
        # This test verifies the method doesn't crash
        
        logger.info("FFprobe duration tests completed successfully!")
        
    except Exception as e:
        logger.error(f"FFprobe duration test failed: {e}")
        raise


def main():
    """Run all recovery system tests."""
    # Set up logging
    setup_logging("DEBUG")
    logger = get_logger("test_recovery_system")
    
    logger.info("Starting Enhanced Recovery System Tests...")
    
    try:
        # Run individual test suites
        test_recovery_journal()
        test_segment_path_generation()
        test_file_size_monitoring()
        test_ffprobe_duration()
        
        logger.info("All Enhanced Recovery System tests completed successfully!")
        
    except Exception as e:
        logger.error(f"Recovery system tests failed: {e}")
        raise


if __name__ == "__main__":
    main()