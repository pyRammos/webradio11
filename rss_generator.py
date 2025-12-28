"""
RSS Feed Generator for Radio Recording System

This module generates Apple-compatible RSS feeds for recorded radio shows,
automatically updating feeds when recordings complete and serving them via
UUID-based URLs.

Requirements covered:
- 5.1: Generate separate RSS feed for each show using Apple podcast format
- 5.2: RSS feed accessible at URL pattern /rss/{show-uuid}
- 5.3: Automatically add completed recordings to RSS feed
- 5.6: Include show metadata in RSS feeds
"""

import os
import uuid
from datetime import datetime
from typing import List, Optional
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
import logging

from models import Show, Recording, Podcast
from filesystem_manager import FileSystemManager


class RSSGenerator:
    """
    Generates and maintains Apple-compatible RSS feeds for radio shows.
    
    Each show gets its own RSS feed accessible via a unique UUID-based URL.
    Feeds are automatically updated when recordings complete or are deleted.
    """
    
    def __init__(self, filesystem_manager: FileSystemManager, base_url: str = "http://localhost:5000"):
        """
        Initialize RSS generator.
        
        Args:
            filesystem_manager: File system manager for accessing recordings
            base_url: Base URL for the web application (for audio file URLs)
        """
        self.filesystem_manager = filesystem_manager
        self.base_url = base_url.rstrip('/')
        self.logger = logging.getLogger(__name__)
        
        # Ensure RSS feeds directory exists
        self.rss_dir = "data/rss_feeds"
        os.makedirs(self.rss_dir, exist_ok=True)
    
    def generate_feed(self, show: Show, recordings: List[Recording], podcast: Optional[Podcast] = None) -> str:
        """
        Generate complete RSS feed XML for a show.
        
        Args:
            show: Show object containing basic show information
            recordings: List of completed recordings for this show
            podcast: Optional podcast metadata (overrides show metadata if provided)
        
        Returns:
            RSS feed XML as string
            
        Validates: Requirements 5.1, 5.6
        """
        # Use podcast metadata if available, otherwise fall back to show data
        if podcast:
            title = podcast.title
            description = podcast.description or f"Recordings from {show.name}"
            image_url = podcast.image_url
            language = podcast.language
            category = podcast.category
            author = podcast.author or "Radio Recorder"
        else:
            title = show.name
            description = f"Automated recordings from {show.name}"
            image_url = ""
            language = "en"
            category = "Technology"
            author = "Radio Recorder"
        
        # Create RSS root element
        rss = Element('rss')
        rss.set('version', '2.0')
        rss.set('xmlns:itunes', 'http://www.itunes.com/dtds/podcast-1.0.dtd')
        rss.set('xmlns:content', 'http://purl.org/rss/1.0/modules/content/')
        
        # Create channel element
        channel = SubElement(rss, 'channel')
        
        # Add channel metadata
        SubElement(channel, 'title').text = title
        SubElement(channel, 'description').text = description
        SubElement(channel, 'language').text = language
        SubElement(channel, 'link').text = f"{self.base_url}/shows/{show.id}"
        SubElement(channel, 'generator').text = "Radio Recorder System"
        SubElement(channel, 'lastBuildDate').text = datetime.now().strftime('%a, %d %b %Y %H:%M:%S %z')
        
        # iTunes-specific metadata
        SubElement(channel, 'itunes:author').text = author
        SubElement(channel, 'itunes:summary').text = description
        SubElement(channel, 'itunes:category', text=category)
        SubElement(channel, 'itunes:explicit').text = 'false'
        
        if image_url:
            image_elem = SubElement(channel, 'itunes:image')
            image_elem.set('href', image_url)
            
            # Standard RSS image element
            image = SubElement(channel, 'image')
            SubElement(image, 'url').text = image_url
            SubElement(image, 'title').text = title
            SubElement(image, 'link').text = f"{self.base_url}/shows/{show.id}"
        
        # Add episodes (recordings) - sort by date descending (newest first)
        sorted_recordings = sorted(recordings, key=lambda r: r.start_time, reverse=True)
        
        for recording in sorted_recordings:
            # Only include completed recordings
            if recording.status != 'complete':
                continue
                
            # Skip recordings without valid file paths
            if not recording.file_path or not os.path.exists(recording.file_path):
                self.logger.warning(f"Skipping recording {recording.id}: file not found at {recording.file_path}")
                continue
            
            item = SubElement(channel, 'item')
            
            # Episode metadata
            episode_title = f"{show.name} - {recording.start_time.strftime('%Y-%m-%d %H:%M')}"
            SubElement(item, 'title').text = episode_title
            
            episode_description = f"Recorded on {recording.start_time.strftime('%B %d, %Y at %H:%M')}"
            if recording.duration_seconds > 0:
                duration_mins = recording.duration_seconds // 60
                episode_description += f" - Duration: {duration_mins} minutes"
            
            SubElement(item, 'description').text = episode_description
            SubElement(item, 'itunes:summary').text = episode_description
            
            # Publication date
            pub_date = recording.start_time.strftime('%a, %d %b %Y %H:%M:%S %z')
            SubElement(item, 'pubDate').text = pub_date
            
            # Unique identifier
            SubElement(item, 'guid', isPermaLink='false').text = recording.id
            
            # Audio enclosure
            audio_url = f"{self.base_url}/recordings/{recording.id}/audio"
            enclosure = SubElement(item, 'enclosure')
            enclosure.set('url', audio_url)
            enclosure.set('type', self._get_mime_type(recording.file_path))
            enclosure.set('length', str(recording.file_size))
            
            # iTunes-specific episode metadata
            if recording.duration_seconds > 0:
                duration_str = self._format_duration(recording.duration_seconds)
                SubElement(item, 'itunes:duration').text = duration_str
            
            SubElement(item, 'itunes:explicit').text = 'false'
        
        # Convert to pretty-printed XML string
        rough_string = tostring(rss, 'utf-8')
        reparsed = minidom.parseString(rough_string)
        return reparsed.toprettyxml(indent="  ", encoding='utf-8').decode('utf-8')
    
    def update_feed(self, show: Show, recordings: List[Recording], podcast: Optional[Podcast] = None):
        """
        Update RSS feed file for a show.
        
        Args:
            show: Show object
            recordings: Current list of recordings for the show
            podcast: Optional podcast metadata
            
        Validates: Requirements 5.3
        """
        try:
            feed_content = self.generate_feed(show, recordings, podcast)
            feed_path = self._get_feed_file_path(show)
            
            with open(feed_path, 'w', encoding='utf-8') as f:
                f.write(feed_content)
            
            self.logger.info(f"Updated RSS feed for show {show.name} at {feed_path}")
            
        except Exception as e:
            self.logger.error(f"Failed to update RSS feed for show {show.name}: {e}")
            raise
    
    def get_feed_url(self, show: Show) -> str:
        """
        Get the RSS feed URL for a show.
        
        Args:
            show: Show object
            
        Returns:
            RSS feed URL following pattern /rss/{show-uuid}
            
        Validates: Requirements 5.2
        """
        return f"{self.base_url}/rss/{show.id}"
    
    def get_feed_content(self, show_uuid: str) -> Optional[str]:
        """
        Get RSS feed content by show UUID.
        
        Args:
            show_uuid: UUID of the show
            
        Returns:
            RSS feed XML content or None if not found
        """
        feed_path = os.path.join(self.rss_dir, f"{show_uuid}.xml")
        
        if not os.path.exists(feed_path):
            return None
        
        try:
            with open(feed_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            self.logger.error(f"Failed to read RSS feed {feed_path}: {e}")
            return None
    
    def delete_feed(self, show: Show):
        """
        Delete RSS feed file for a show.
        
        Args:
            show: Show object
        """
        feed_path = self._get_feed_file_path(show)
        
        if os.path.exists(feed_path):
            try:
                os.remove(feed_path)
                self.logger.info(f"Deleted RSS feed for show {show.name}")
            except Exception as e:
                self.logger.error(f"Failed to delete RSS feed for show {show.name}: {e}")
    
    def validate_feed(self, feed_content: str) -> bool:
        """
        Validate RSS feed XML structure.
        
        Args:
            feed_content: RSS feed XML content
            
        Returns:
            True if valid, False otherwise
        """
        try:
            # Parse XML to check for basic structure
            dom = minidom.parseString(feed_content.encode('utf-8'))
            
            # Check for required RSS elements
            rss_elements = dom.getElementsByTagName('rss')
            if not rss_elements:
                return False
            
            channel_elements = dom.getElementsByTagName('channel')
            if not channel_elements:
                return False
            
            # Check for required channel elements
            channel = channel_elements[0]
            required_elements = ['title', 'description', 'link']
            
            for element_name in required_elements:
                elements = channel.getElementsByTagName(element_name)
                if not elements or not elements[0].firstChild:
                    return False
            
            return True
            
        except Exception as e:
            self.logger.error(f"RSS feed validation failed: {e}")
            return False
    
    def _get_feed_file_path(self, show: Show) -> str:
        """Get file path for show's RSS feed."""
        return os.path.join(self.rss_dir, f"{show.id}.xml")
    
    def _get_mime_type(self, file_path: str) -> str:
        """Get MIME type for audio file based on extension."""
        ext = os.path.splitext(file_path)[1].lower()
        
        mime_types = {
            '.mp3': 'audio/mpeg',
            '.aac': 'audio/aac',
            '.m4a': 'audio/mp4',
            '.wav': 'audio/wav',
            '.flac': 'audio/flac',
            '.ogg': 'audio/ogg'
        }
        
        return mime_types.get(ext, 'audio/mpeg')  # Default to MP3
    
    def _format_duration(self, seconds: int) -> str:
        """Format duration in seconds to HH:MM:SS format for iTunes."""
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        seconds = seconds % 60
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        else:
            return f"{minutes:02d}:{seconds:02d}"