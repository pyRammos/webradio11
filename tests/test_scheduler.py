#!/usr/bin/env python3
"""
Test script for the RecordingScheduler functionality.

This debugging script tests the RecordingScheduler class functionality
following the development principle of placing investigation scripts in tests/.
"""

import sys
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scheduler import RecordingScheduler, ScheduleType, ScheduleStatus
from models import DatabaseManager, Show
from logging_config import setup_logging, get_logger


def mock_recording_callback(show_id, show_name, stream_url, duration_minutes, 
                          output_format, recording_id, schedule_id):
    """Mock recording callback for testing."""
    logger = get_logger("test_scheduler")
    logger.info(f"Mock recording started: {recording_id} for show '{show_name}' (schedule: {schedule_id})")
    logger.info(f"  Stream: {stream_url}")
    logger.info(f"  Duration: {duration_minutes} minutes")
    logger.info(f"  Format: {output_format}")
    return True


def test_scheduler():
    """Test the RecordingScheduler functionality."""
    # Set up logging
    setup_logging("DEBUG")
    logger = get_logger("test_scheduler")
    
    logger.info("Starting RecordingScheduler tests...")
    
    try:
        # Initialize database manager
        db_manager = DatabaseManager()
        
        # Create a test show
        session = db_manager.get_session()
        try:
            # Use timestamp to ensure unique name
            timestamp = int(datetime.now().timestamp())
            test_show = Show(
                name=f"Test Radio Show {timestamp}",
                stream_url="http://example.com/test_stream.mp3",
                output_format="mp3"
            )
            session.add(test_show)
            session.commit()
            show_id = test_show.id
            logger.info(f"Created test show with ID: {show_id}")
        finally:
            session.close()
        
        # Initialize scheduler
        scheduler = RecordingScheduler(db_manager, mock_recording_callback, use_memory_jobstore=True)
        
        # Test 1: Create one-time schedule
        logger.info("Test 1: Create one-time schedule")
        future_time = datetime.now() + timedelta(seconds=10)
        
        schedule_id = scheduler.create_schedule(
            show_id=show_id,
            schedule_type=ScheduleType.ONE_TIME,
            start_time=future_time,
            duration_minutes=5
        )
        logger.info(f"Created one-time schedule: {schedule_id}")
        
        # Test 2: Get schedule info
        logger.info("Test 2: Get schedule info")
        schedule_info = scheduler.get_schedule(schedule_id)
        if schedule_info:
            logger.info(f"Schedule info: {schedule_info}")
        else:
            logger.error("Failed to get schedule info")
        
        # Test 3: Create daily schedule
        logger.info("Test 3: Create daily schedule")
        daily_time = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=1)
        
        daily_schedule_id = scheduler.create_schedule(
            show_id=show_id,
            schedule_type=ScheduleType.DAILY,
            start_time=daily_time,
            duration_minutes=3
        )
        logger.info(f"Created daily schedule: {daily_schedule_id}")
        
        # Test 4: Create weekly schedule
        logger.info("Test 4: Create weekly schedule")
        weekly_time = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=2)
        
        weekly_schedule_id = scheduler.create_schedule(
            show_id=show_id,
            schedule_type=ScheduleType.WEEKLY,
            start_time=weekly_time,
            duration_minutes=2,
            days_of_week=[0, 2, 4]  # Monday, Wednesday, Friday
        )
        logger.info(f"Created weekly schedule: {weekly_schedule_id}")
        
        # Test 5: Create weekdays schedule
        logger.info("Test 5: Create weekdays schedule")
        weekdays_time = datetime.now().replace(second=0, microsecond=0) + timedelta(minutes=3)
        
        weekdays_schedule_id = scheduler.create_schedule(
            show_id=show_id,
            schedule_type=ScheduleType.WEEKDAYS,
            start_time=weekdays_time,
            duration_minutes=1
        )
        logger.info(f"Created weekdays schedule: {weekdays_schedule_id}")
        
        # Test 6: List all schedules
        logger.info("Test 6: List all schedules")
        all_schedules = scheduler.list_schedules()
        logger.info(f"Found {len(all_schedules)} schedules:")
        for schedule in all_schedules:
            logger.info(f"  - {schedule['id']}: {schedule['schedule_type']} for '{schedule['show_name']}'")
        
        # Test 7: Start scheduler and wait for one-time execution
        logger.info("Test 7: Start scheduler and wait for execution")
        scheduler.start()
        
        # Wait for the one-time schedule to execute
        wait_seconds = (future_time - datetime.now()).total_seconds() + 2
        if wait_seconds > 0:
            logger.info(f"Waiting {wait_seconds:.1f} seconds for one-time schedule to execute...")
            time.sleep(wait_seconds)
        
        # Test 8: Pause and resume schedule
        logger.info("Test 8: Pause and resume schedule")
        pause_success = scheduler.pause_schedule(daily_schedule_id)
        logger.info(f"Pause daily schedule: {pause_success}")
        
        # Check status
        paused_info = scheduler.get_schedule(daily_schedule_id)
        if paused_info:
            logger.info(f"Daily schedule status after pause: {paused_info['status']}")
        
        resume_success = scheduler.resume_schedule(daily_schedule_id)
        logger.info(f"Resume daily schedule: {resume_success}")
        
        # Test 9: Update schedule
        logger.info("Test 9: Update schedule")
        new_duration = 10
        update_success = scheduler.update_schedule(weekly_schedule_id, duration_minutes=new_duration)
        logger.info(f"Update weekly schedule duration: {update_success}")
        
        updated_info = scheduler.get_schedule(weekly_schedule_id)
        if updated_info:
            logger.info(f"Updated duration: {updated_info['duration_minutes']} minutes")
        
        # Test 10: Delete schedule
        logger.info("Test 10: Delete schedule")
        delete_success = scheduler.delete_schedule(weekdays_schedule_id)
        logger.info(f"Delete weekdays schedule: {delete_success}")
        
        # Verify deletion
        deleted_info = scheduler.get_schedule(weekdays_schedule_id)
        if deleted_info is None:
            logger.info("Schedule successfully deleted")
        else:
            logger.error("Schedule was not deleted")
        
        # Test 11: List schedules by show
        logger.info("Test 11: List schedules by show")
        show_schedules = scheduler.list_schedules(show_id=show_id)
        logger.info(f"Found {len(show_schedules)} schedules for show {show_id}")
        
        # Test 12: Test error handling
        logger.info("Test 12: Test error handling")
        try:
            # Try to create schedule with invalid show ID
            invalid_schedule = scheduler.create_schedule(
                show_id=99999,
                schedule_type=ScheduleType.ONE_TIME,
                start_time=datetime.now() + timedelta(hours=1),
                duration_minutes=5
            )
            logger.error("Should have failed with invalid show ID")
        except ValueError as e:
            logger.info(f"Correctly caught error for invalid show ID: {e}")
        
        # Wait a bit more to see if any other schedules execute
        logger.info("Waiting a bit more to observe scheduler behavior...")
        time.sleep(5)
        
        # Stop scheduler
        logger.info("Stopping scheduler...")
        scheduler.stop()
        
        logger.info("All RecordingScheduler tests completed successfully!")
        
    except Exception as e:
        logger.error(f"RecordingScheduler test failed: {e}")
        raise


if __name__ == "__main__":
    test_scheduler()