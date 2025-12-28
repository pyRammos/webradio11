#!/usr/bin/env python3
"""
Manual test script for RSS Generator functionality.

This script creates test data and verifies RSS feed generation works correctly.
"""

import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from models import db_manager, Show, Recording, Podcast
from rss_generator import RSSGenerator
from filesystem_manager import FileSystemManager


def create_test_data():
    """Create test shows and recordings for RSS feed testing."""
    print("Creating test data...")
    
    # Initialize database
    db_manager.create_tables()
    db_manager.initialize_default_config()
    
    # Check if test show already exists
    existing_shows = db_manager.get_all_shows()
    test_show = None
    for show in existing_shows:
        if show.name == "Test Radio Show":
            test_show = show
            break
    
    if test_show:
        print(f"Using existing show: {test_show.name} (ID: {test_show.id})")
        show = test_show
    else:
        # Create test show
        show = db_manager.create_show(
            name="Test Radio Show",
            stream_url="http://example.com/stream.mp3",
            output_format="mp3"
        )
        print(f"Created show: {show.name} (ID: {show.id})")
    
    # Create test recordings
    session = db_manager.get_session()
    try:
        # Create some test recording files
        recordings_dir = Path("recordings/Test Radio Show/2024/12-Dec")
        recordings_dir.mkdir(parents=True, exist_ok=True)
        
        recordings = []
        for i in range(3):
            # Create a dummy audio file
            file_path = recordings_dir / f"TestRadioShow241227-{i+1:03d}.mp3"
            with open(file_path, 'wb') as f:
                f.write(b"dummy audio data for testing" * 100)  # ~2.8KB file
            
            # Create recording record
            recording = Recording(
                show_id=show.id,
                start_time=datetime.now() - timedelta(days=i),
                end_time=datetime.now() - timedelta(days=i) + timedelta(minutes=30),
                status='complete',
                file_path=str(file_path),
                file_size=os.path.getsize(file_path),
                duration_seconds=1800  # 30 minutes
            )
            session.add(recording)
            recordings.append(recording)
        
        session.commit()
        print(f"Created {len(recordings)} test recordings")
        
        return show, recordings
        
    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()


def test_rss_generation():
    """Test RSS feed generation."""
    print("\nTesting RSS feed generation...")
    
    # Create test data
    show, recordings = create_test_data()
    
    # Initialize RSS generator
    filesystem_manager = FileSystemManager()
    rss_generator = RSSGenerator(filesystem_manager, "http://localhost:5000")
    
    # Generate RSS feed
    feed_content = rss_generator.generate_feed(show, recordings)
    
    print(f"Generated RSS feed ({len(feed_content)} characters)")
    
    # Validate feed
    is_valid = rss_generator.validate_feed(feed_content)
    print(f"RSS feed validation: {'PASSED' if is_valid else 'FAILED'}")
    
    # Save feed to file for inspection
    feed_file = Path("tests/test_rss_feed.xml")
    with open(feed_file, 'w', encoding='utf-8') as f:
        f.write(feed_content)
    print(f"RSS feed saved to: {feed_file}")
    
    # Test feed URL generation
    feed_url = rss_generator.get_feed_url(show)
    print(f"RSS feed URL: {feed_url}")
    
    # Test feed update
    rss_generator.update_feed(show, recordings)
    print("RSS feed updated successfully")
    
    # Test feed retrieval
    retrieved_content = rss_generator.get_feed_content(show.id)
    if retrieved_content:
        print("RSS feed retrieved successfully from file")
    else:
        print("ERROR: Failed to retrieve RSS feed from file")
    
    return feed_content, is_valid


def test_with_podcast_metadata():
    """Test RSS generation with podcast metadata."""
    print("\nTesting RSS generation with podcast metadata...")
    
    # Get existing show and recordings
    shows = db_manager.get_all_shows()
    if not shows:
        print("No shows found, creating test data first...")
        show, recordings = create_test_data()
    else:
        show = shows[0]
        recordings = db_manager.get_recordings_by_show_id(show.id)
    
    # Create test podcast
    session = db_manager.get_session()
    try:
        podcast = Podcast(
            title="My Awesome Podcast",
            description="A podcast created from radio recordings",
            image_url="http://example.com/podcast-image.jpg",
            language="en",
            category="Technology",
            author="Radio Recorder User"
        )
        session.add(podcast)
        session.commit()
        session.refresh(podcast)
        
        print(f"Created podcast: {podcast.title} (ID: {podcast.id})")
        
    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()
    
    # Generate RSS feed with podcast metadata
    filesystem_manager = FileSystemManager()
    rss_generator = RSSGenerator(filesystem_manager, "http://localhost:5000")
    
    feed_content = rss_generator.generate_feed(show, recordings, podcast)
    
    # Save feed with podcast metadata
    feed_file = Path("tests/test_rss_feed_with_podcast.xml")
    with open(feed_file, 'w', encoding='utf-8') as f:
        f.write(feed_content)
    print(f"RSS feed with podcast metadata saved to: {feed_file}")
    
    # Validate feed
    is_valid = rss_generator.validate_feed(feed_content)
    print(f"RSS feed validation: {'PASSED' if is_valid else 'FAILED'}")
    
    return feed_content, is_valid


def main():
    """Run all RSS generator tests."""
    print("=== RSS Generator Manual Test ===")
    
    try:
        # Test basic RSS generation
        feed_content, is_valid = test_rss_generation()
        
        if not is_valid:
            print("ERROR: Basic RSS feed validation failed!")
            return False
        
        # Test with podcast metadata
        podcast_feed_content, podcast_is_valid = test_with_podcast_metadata()
        
        if not podcast_is_valid:
            print("ERROR: Podcast RSS feed validation failed!")
            return False
        
        print("\n=== All RSS Generator Tests PASSED ===")
        print(f"Basic feed length: {len(feed_content)} characters")
        print(f"Podcast feed length: {len(podcast_feed_content)} characters")
        
        return True
        
    except Exception as e:
        print(f"ERROR: Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)