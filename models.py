"""
SQLAlchemy models for the radio recording system.

This module defines the database schema and data models for shows, podcasts,
schedules, recordings, and system configuration.
"""

import uuid
from datetime import datetime, date, time
from typing import Optional, List
from dataclasses import dataclass

from sqlalchemy import create_engine, Column, String, Integer, DateTime, Date, Time, Boolean, Text, ForeignKey
from sqlalchemy.orm import sessionmaker, relationship, declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


class Show(Base):
    """Radio show model - represents a stream source to record from."""
    __tablename__ = 'shows'
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, nullable=False, unique=True)
    stream_url = Column(String, nullable=False)
    output_format = Column(String, nullable=False, default='mp3')
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    schedules = relationship("Schedule", back_populates="show", cascade="all, delete-orphan")
    recordings = relationship("Recording", back_populates="show", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Show(id='{self.id}', name='{self.name}', stream_url='{self.stream_url}')>"


class Podcast(Base):
    """Podcast model - represents a curated collection of recordings with RSS feed."""
    __tablename__ = 'podcasts'
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String, nullable=False)
    description = Column(Text)
    image_url = Column(String)
    language = Column(String, default='en')
    category = Column(String)
    author = Column(String)
    rss_uuid = Column(String, nullable=False, unique=True, default=lambda: str(uuid.uuid4()))
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    recordings = relationship("Recording", back_populates="podcast")
    
    def __repr__(self):
        return f"<Podcast(id='{self.id}', title='{self.title}', rss_uuid='{self.rss_uuid}')>"


class Schedule(Base):
    """Schedule model - defines when and how to record a show."""
    __tablename__ = 'schedules'
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    show_id = Column(String, ForeignKey('shows.id', ondelete='CASCADE'), nullable=False)
    schedule_type = Column(String, nullable=False)  # 'one_time', 'daily', 'weekdays', 'weekly', 'custom_cron'
    start_time = Column(DateTime, nullable=False)  # Full datetime for scheduling
    duration_minutes = Column(Integer, nullable=False)
    status = Column(String, nullable=False, default='active')  # 'active', 'paused', 'completed', 'error'
    days_of_week = Column(String)  # Comma-separated list for weekly schedules (0=Monday, 6=Sunday)
    cron_expression = Column(String)  # For custom cron schedules
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    # Relationships
    show = relationship("Show", back_populates="schedules")
    recordings = relationship("Recording", back_populates="schedule")
    
    def __repr__(self):
        return f"<Schedule(id='{self.id}', show_id='{self.show_id}', type='{self.schedule_type}', status='{self.status}')>"


class Recording(Base):
    """Recording model - represents a single recording instance."""
    __tablename__ = 'recordings'
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    show_id = Column(String, ForeignKey('shows.id', ondelete='CASCADE'), nullable=False)
    podcast_id = Column(String, ForeignKey('podcasts.id', ondelete='SET NULL'), nullable=True)
    schedule_id = Column(String, ForeignKey('schedules.id'), nullable=True)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    status = Column(String, nullable=False)  # 'scheduled', 'recording', 'complete', 'partial', 'failed'
    file_path = Column(String)
    file_size = Column(Integer, default=0)
    duration_seconds = Column(Integer, default=0)
    interruption_count = Column(Integer, default=0)
    error_message = Column(Text)
    created_at = Column(DateTime, default=func.now())
    
    # Relationships
    show = relationship("Show", back_populates="recordings")
    podcast = relationship("Podcast", back_populates="recordings")
    schedule = relationship("Schedule", back_populates="recordings")
    logs = relationship("SystemLog", back_populates="recording")
    
    def __repr__(self):
        return f"<Recording(id='{self.id}', show_id='{self.show_id}', status='{self.status}')>"


class SystemLog(Base):
    """System log model - stores application logs and events."""
    __tablename__ = 'system_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=func.now())
    level = Column(String, nullable=False)  # 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'
    component = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    recording_id = Column(String, ForeignKey('recordings.id'), nullable=True)
    
    # Relationships
    recording = relationship("Recording", back_populates="logs")
    
    def __repr__(self):
        return f"<SystemLog(id={self.id}, level='{self.level}', component='{self.component}')>"


class SystemConfig(Base):
    """System configuration model - stores key-value configuration pairs."""
    __tablename__ = 'system_config'
    
    key = Column(String, primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    def __repr__(self):
        return f"<SystemConfig(key='{self.key}', value='{self.value}')>"


# Configuration dataclasses for type safety
@dataclass
class PushoverConfig:
    """Configuration for Pushover notifications."""
    api_token: str
    user_key: str
    enabled: bool = True


@dataclass
class NextcloudConfig:
    """Configuration for Nextcloud file uploads."""
    url: str
    username: str
    password: str
    base_path: str
    enabled: bool = True


@dataclass
class ScheduleDefaults:
    """Default values for new schedules."""
    default_start_offset_minutes: int = 2  # Start time = now + 2 minutes
    default_duration_minutes: int = 5
    auto_detect_format: bool = True  # Use stream's format as default


# Database engine and session management
class DatabaseManager:
    """Manages database connections and sessions."""
    
    def __init__(self, database_url: str = "sqlite:///data/radio_recorder.db"):
        self.database_url = database_url
        self.engine = create_engine(database_url, echo=False)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
    
    def create_tables(self):
        """Create all database tables."""
        Base.metadata.create_all(bind=self.engine)
    
    def drop_tables(self):
        """Drop all database tables (for development)."""
        Base.metadata.drop_all(bind=self.engine)
    
    def get_session(self):
        """Get a new database session."""
        return self.SessionLocal()
    
    def initialize_default_config(self):
        """Initialize default configuration values."""
        session = self.get_session()
        try:
            # Check if config already exists
            existing_config = session.query(SystemConfig).first()
            if existing_config:
                return  # Config already initialized
            
            # Default configuration values
            default_configs = [
                SystemConfig(key='pushover_api_token', value=''),
                SystemConfig(key='pushover_user_key', value=''),
                SystemConfig(key='pushover_enabled', value='true'),
                SystemConfig(key='nextcloud_url', value=''),
                SystemConfig(key='nextcloud_username', value=''),
                SystemConfig(key='nextcloud_password', value=''),
                SystemConfig(key='nextcloud_base_path', value='/recordings'),
                SystemConfig(key='nextcloud_enabled', value='true'),
                SystemConfig(key='schedule_default_start_offset_minutes', value='2'),
                SystemConfig(key='schedule_default_duration_minutes', value='5'),
                SystemConfig(key='schedule_auto_detect_format', value='true'),
            ]
            
            for config in default_configs:
                session.add(config)
            
            session.commit()
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    # Show management methods
    def get_show_by_id(self, show_id: str) -> Optional[Show]:
        """Get a show by its ID."""
        session = self.get_session()
        try:
            return session.query(Show).filter(Show.id == show_id).first()
        finally:
            session.close()
    
    def get_all_shows(self) -> List[Show]:
        """Get all shows."""
        session = self.get_session()
        try:
            return session.query(Show).all()
        finally:
            session.close()
    
    def create_show(self, name: str, stream_url: str, output_format: str = 'mp3') -> Show:
        """Create a new show."""
        session = self.get_session()
        try:
            show = Show(
                name=name,
                stream_url=stream_url,
                output_format=output_format
            )
            session.add(show)
            session.commit()
            session.refresh(show)
            return show
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    # Recording management methods
    def get_recording_by_id(self, recording_id: str) -> Optional[Recording]:
        """Get a recording by its ID."""
        session = self.get_session()
        try:
            return session.query(Recording).filter(Recording.id == recording_id).first()
        finally:
            session.close()
    
    def get_recordings_by_show_id(self, show_id: str) -> List[Recording]:
        """Get all recordings for a specific show."""
        session = self.get_session()
        try:
            return session.query(Recording).filter(Recording.show_id == show_id).all()
        finally:
            session.close()
    
    def get_all_recordings(self) -> List[Recording]:
        """Get all recordings."""
        session = self.get_session()
        try:
            return session.query(Recording).all()
        finally:
            session.close()
    
    # Podcast management methods
    def get_podcast_by_id(self, podcast_id: str) -> Optional[Podcast]:
        """Get a podcast by its ID."""
        session = self.get_session()
        try:
            return session.query(Podcast).filter(Podcast.id == podcast_id).first()
        finally:
            session.close()
    
    def get_podcast_by_show_id(self, show_id: str) -> Optional[Podcast]:
        """Get podcast associated with a show (if any)."""
        session = self.get_session()
        try:
            # Find recordings for this show that are associated with a podcast
            recording = session.query(Recording).filter(
                Recording.show_id == show_id,
                Recording.podcast_id.isnot(None)
            ).first()
            
            if recording and recording.podcast_id:
                return session.query(Podcast).filter(Podcast.id == recording.podcast_id).first()
            return None
        finally:
            session.close()
    
    def get_all_podcasts(self) -> List[Podcast]:
        """Get all podcasts."""
        session = self.get_session()
        try:
            return session.query(Podcast).all()
        finally:
            session.close()
    
    # Configuration methods
    def get_config_value(self, key: str) -> Optional[str]:
        """Get a configuration value by key."""
        session = self.get_session()
        try:
            config = session.query(SystemConfig).filter(SystemConfig.key == key).first()
            return config.value if config else None
        finally:
            session.close()
    
    def set_config_value(self, key: str, value: str):
        """Set a configuration value."""
        session = self.get_session()
        try:
            config = session.query(SystemConfig).filter(SystemConfig.key == key).first()
            if config:
                config.value = value
                config.updated_at = func.now()
            else:
                config = SystemConfig(key=key, value=value)
                session.add(config)
            session.commit()
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()


# Global database manager instance
db_manager = DatabaseManager()