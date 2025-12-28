#!/usr/bin/env python3
"""
Test script to verify the database models work correctly.

This is a debugging script following the development principle of placing
investigation scripts in the tests/ folder.
"""

import sys
import os
from datetime import datetime, date, time

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import db_manager, Show, Podcast, Schedule, Recording, SystemConfig
from logging_config import setup_logging, get_logger

def test_models():
    """Test basic model operations."""
    # Set up logging
    setup_logging("DEBUG")
    logger = get_logger("test_models")
    
    logger.info("Starting model tests...")
    
    session = db_manager.get_session()
    
    try:
        # Test Show creation
        logger.info("Testing Show model...")
        show = Show(
            name="Test Radio Show",
            stream_url="http://example.com/stream.mp3",
            output_format="mp3"
        )
        session.add(show)
        session.commit()
        logger.info(f"Created show: {show}")
        
        # Test Podcast creation
        logger.info("Testing Podcast model...")
        podcast = Podcast(
            title="Test Podcast",
            description="A test podcast",
            language="en",
            category="Technology",
            author="Test Author"
        )
        session.add(podcast)
        session.commit()
        logger.info(f"Created podcast: {podcast}")
        
        # Test Schedule creation
        logger.info("Testing Schedule model...")
        schedule = Schedule(
            show_id=show.id,
            schedule_type="daily",
            start_time=time(14, 30),  # 2:30 PM
            duration_minutes=60,
            start_date=date.today(),
            is_active=True
        )
        session.add(schedule)
        session.commit()
        logger.info(f"Created schedule: {schedule}")
        
        # Test Recording creation
        logger.info("Testing Recording model...")
        recording = Recording(
            show_id=show.id,
            podcast_id=podcast.id,
            schedule_id=schedule.id,
            start_time=datetime.now(),
            end_time=datetime.now(),
            status="scheduled"
        )
        session.add(recording)
        session.commit()
        logger.info(f"Created recording: {recording}")
        
        # Test configuration retrieval
        logger.info("Testing SystemConfig model...")
        config = session.query(SystemConfig).filter_by(key='pushover_enabled').first()
        logger.info(f"Retrieved config: {config}")
        
        # Test relationships
        logger.info("Testing relationships...")
        show_with_schedules = session.query(Show).filter_by(id=show.id).first()
        logger.info(f"Show has {len(show_with_schedules.schedules)} schedules")
        logger.info(f"Show has {len(show_with_schedules.recordings)} recordings")
        
        podcast_with_recordings = session.query(Podcast).filter_by(id=podcast.id).first()
        logger.info(f"Podcast has {len(podcast_with_recordings.recordings)} recordings")
        
        logger.info("All model tests passed!")
        
    except Exception as e:
        logger.error(f"Model test failed: {e}")
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    test_models()