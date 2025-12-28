#!/usr/bin/env python3
"""
Scheduling system for radio recording automation.

This module provides the Scheduler class for managing recording schedules
using APScheduler with support for various schedule patterns.
"""

import uuid
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Callable
from enum import Enum

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR, EVENT_JOB_MISSED

from models import DatabaseManager, Schedule, Show, Recording
from logging_config import get_logger

logger = get_logger("scheduler")


class ScheduleType(Enum):
    """Schedule type enumeration."""
    ONE_TIME = "one_time"
    DAILY = "daily"
    WEEKDAYS = "weekdays"
    WEEKLY = "weekly"
    CUSTOM_CRON = "custom_cron"


class ScheduleStatus(Enum):
    """Schedule status enumeration."""
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    ERROR = "error"


class RecordingScheduler:
    """
    Manages recording schedules using APScheduler.
    
    This class handles schedule creation, modification, and execution for
    radio recording automation with support for various schedule patterns.
    """
    
    def __init__(self, db_manager: DatabaseManager, recording_callback: Callable = None, use_memory_jobstore: bool = False):
        """
        Initialize the recording scheduler.
        
        Args:
            db_manager: Database manager instance
            recording_callback: Function to call when starting a recording
            use_memory_jobstore: Use memory jobstore instead of SQLAlchemy (for testing)
        """
        self.db_manager = db_manager
        self.recording_callback = recording_callback
        self.logger = logger
        
        # Configure APScheduler
        if use_memory_jobstore:
            jobstores = {
                'default': MemoryJobStore()
            }
        else:
            from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
            jobstores = {
                'default': SQLAlchemyJobStore(url=db_manager.database_url.replace('sqlite:///', 'sqlite:///'), tablename='apscheduler_jobs')
            }
        
        executors = {
            'default': ThreadPoolExecutor(20)
        }
        
        job_defaults = {
            'coalesce': False,
            'max_instances': 3,
            'misfire_grace_time': 300  # 5 minutes
        }
        
        self.scheduler = BackgroundScheduler(
            jobstores=jobstores,
            executors=executors,
            job_defaults=job_defaults,
            timezone=None  # Use system timezone
        )
        
        # Add event listeners
        self.scheduler.add_listener(self._job_executed, EVENT_JOB_EXECUTED)
        self.scheduler.add_listener(self._job_error, EVENT_JOB_ERROR)
        self.scheduler.add_listener(self._job_missed, EVENT_JOB_MISSED)
        
        self.logger.info("Recording scheduler initialized")
    
    def start(self) -> None:
        """Start the scheduler."""
        try:
            if not self.scheduler.running:
                self.scheduler.start()
                self.logger.info("Scheduler started")
            else:
                self.logger.warning("Scheduler is already running")
        except Exception as e:
            self.logger.error(f"Failed to start scheduler: {e}")
            raise
    
    def stop(self) -> None:
        """Stop the scheduler."""
        try:
            if self.scheduler.running:
                self.scheduler.shutdown(wait=True)
                self.logger.info("Scheduler stopped")
            else:
                self.logger.warning("Scheduler is not running")
        except Exception as e:
            self.logger.error(f"Failed to stop scheduler: {e}")
            raise
    
    def create_schedule(self, show_id: int, schedule_type: ScheduleType,
                       start_time: datetime, duration_minutes: int,
                       **kwargs) -> str:
        """
        Create a new recording schedule.
        
        Args:
            show_id: ID of the show to record
            schedule_type: Type of schedule (one-time, daily, etc.)
            start_time: When to start the recording
            duration_minutes: How long to record in minutes
            **kwargs: Additional schedule parameters (e.g., days_of_week for weekly)
            
        Returns:
            Schedule ID (UUID string)
            
        Raises:
            ValueError: If schedule parameters are invalid
            RuntimeError: If schedule creation fails
        """
        try:
            # Validate inputs
            if duration_minutes <= 0:
                raise ValueError("Duration must be positive")
            
            if start_time <= datetime.now():
                if schedule_type == ScheduleType.ONE_TIME:
                    raise ValueError("One-time schedule start time must be in the future")
            
            # Get show information
            session = self.db_manager.get_session()
            try:
                show = session.query(Show).filter_by(id=show_id).first()
                if not show:
                    raise ValueError(f"Show with ID {show_id} not found")
                
                # Generate schedule ID
                schedule_id = str(uuid.uuid4())
                
                # Create schedule record in database
                schedule = Schedule(
                    id=schedule_id,
                    show_id=show_id,
                    schedule_type=schedule_type.value,
                    start_time=start_time,
                    duration_minutes=duration_minutes,
                    status=ScheduleStatus.ACTIVE.value,
                    created_at=datetime.now(),
                    updated_at=datetime.now()
                )
                
                # Add schedule-specific parameters
                if schedule_type == ScheduleType.WEEKLY:
                    days_of_week = kwargs.get('days_of_week', [])
                    if not days_of_week:
                        raise ValueError("Weekly schedule requires days_of_week parameter")
                    schedule.days_of_week = ','.join(map(str, days_of_week))
                
                elif schedule_type == ScheduleType.CUSTOM_CRON:
                    cron_expression = kwargs.get('cron_expression')
                    if not cron_expression:
                        raise ValueError("Custom cron schedule requires cron_expression parameter")
                    schedule.cron_expression = cron_expression
                
                session.add(schedule)
                session.commit()
                
                # Create APScheduler job
                self._create_apscheduler_job(schedule, show)
                
                self.logger.info(f"Created schedule {schedule_id} for show '{show.name}' ({schedule_type.value})")
                return schedule_id
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to create schedule: {e}")
            raise
    
    def update_schedule(self, schedule_id: str, **kwargs) -> bool:
        """
        Update an existing schedule.
        
        Args:
            schedule_id: ID of the schedule to update
            **kwargs: Fields to update (start_time, duration_minutes, status, etc.)
            
        Returns:
            True if schedule was updated successfully, False otherwise
        """
        try:
            session = self.db_manager.get_session()
            try:
                schedule = session.query(Schedule).filter_by(id=schedule_id).first()
                if not schedule:
                    self.logger.warning(f"Schedule {schedule_id} not found")
                    return False
                
                # Update fields
                updated = False
                for field, value in kwargs.items():
                    if hasattr(schedule, field):
                        setattr(schedule, field, value)
                        updated = True
                
                if updated:
                    schedule.updated_at = datetime.now()
                    session.commit()
                    
                    # Update APScheduler job if schedule is active
                    if schedule.status == ScheduleStatus.ACTIVE.value:
                        show = session.query(Show).filter_by(id=schedule.show_id).first()
                        if show:
                            # Remove old job and create new one
                            try:
                                self.scheduler.remove_job(schedule_id)
                            except:
                                pass  # Job might not exist
                            
                            self._create_apscheduler_job(schedule, show)
                    
                    self.logger.info(f"Updated schedule {schedule_id}")
                    return True
                
                return False
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to update schedule {schedule_id}: {e}")
            return False
    
    def delete_schedule(self, schedule_id: str) -> bool:
        """
        Delete a schedule.
        
        Args:
            schedule_id: ID of the schedule to delete
            
        Returns:
            True if schedule was deleted successfully, False otherwise
        """
        try:
            # Remove from APScheduler
            try:
                self.scheduler.remove_job(schedule_id)
                self.logger.debug(f"Removed APScheduler job {schedule_id}")
            except:
                pass  # Job might not exist
            
            # Remove from database
            session = self.db_manager.get_session()
            try:
                schedule = session.query(Schedule).filter_by(id=schedule_id).first()
                if schedule:
                    session.delete(schedule)
                    session.commit()
                    self.logger.info(f"Deleted schedule {schedule_id}")
                    return True
                else:
                    self.logger.warning(f"Schedule {schedule_id} not found in database")
                    return False
                    
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to delete schedule {schedule_id}: {e}")
            return False
    
    def pause_schedule(self, schedule_id: str) -> bool:
        """
        Pause a schedule.
        
        Args:
            schedule_id: ID of the schedule to pause
            
        Returns:
            True if schedule was paused successfully, False otherwise
        """
        try:
            # Pause APScheduler job
            self.scheduler.pause_job(schedule_id)
            
            # Update database status
            return self.update_schedule(schedule_id, status=ScheduleStatus.PAUSED.value)
            
        except Exception as e:
            self.logger.error(f"Failed to pause schedule {schedule_id}: {e}")
            return False
    
    def resume_schedule(self, schedule_id: str) -> bool:
        """
        Resume a paused schedule.
        
        Args:
            schedule_id: ID of the schedule to resume
            
        Returns:
            True if schedule was resumed successfully, False otherwise
        """
        try:
            # Resume APScheduler job
            self.scheduler.resume_job(schedule_id)
            
            # Update database status
            return self.update_schedule(schedule_id, status=ScheduleStatus.ACTIVE.value)
            
        except Exception as e:
            self.logger.error(f"Failed to resume schedule {schedule_id}: {e}")
            return False
    
    def get_schedule(self, schedule_id: str) -> Optional[Dict[str, Any]]:
        """
        Get schedule information.
        
        Args:
            schedule_id: ID of the schedule
            
        Returns:
            Dictionary with schedule information or None if not found
        """
        try:
            session = self.db_manager.get_session()
            try:
                schedule = session.query(Schedule).filter_by(id=schedule_id).first()
                if not schedule:
                    return None
                
                show = session.query(Show).filter_by(id=schedule.show_id).first()
                
                return {
                    'id': schedule.id,
                    'show_id': schedule.show_id,
                    'show_name': show.name if show else 'Unknown',
                    'schedule_type': schedule.schedule_type,
                    'start_time': schedule.start_time,
                    'duration_minutes': schedule.duration_minutes,
                    'status': schedule.status,
                    'days_of_week': schedule.days_of_week.split(',') if schedule.days_of_week else None,
                    'cron_expression': schedule.cron_expression,
                    'created_at': schedule.created_at,
                    'updated_at': schedule.updated_at
                }
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to get schedule {schedule_id}: {e}")
            return None
    
    def list_schedules(self, show_id: Optional[int] = None, 
                      status: Optional[ScheduleStatus] = None) -> List[Dict[str, Any]]:
        """
        List schedules with optional filtering.
        
        Args:
            show_id: Filter by show ID (optional)
            status: Filter by status (optional)
            
        Returns:
            List of schedule dictionaries
        """
        try:
            session = self.db_manager.get_session()
            try:
                query = session.query(Schedule)
                
                if show_id is not None:
                    query = query.filter_by(show_id=show_id)
                
                if status is not None:
                    query = query.filter_by(status=status.value)
                
                schedules = query.all()
                
                result = []
                for schedule in schedules:
                    show = session.query(Show).filter_by(id=schedule.show_id).first()
                    result.append({
                        'id': schedule.id,
                        'show_id': schedule.show_id,
                        'show_name': show.name if show else 'Unknown',
                        'schedule_type': schedule.schedule_type,
                        'start_time': schedule.start_time,
                        'duration_minutes': schedule.duration_minutes,
                        'status': schedule.status,
                        'days_of_week': schedule.days_of_week.split(',') if schedule.days_of_week else None,
                        'cron_expression': schedule.cron_expression,
                        'created_at': schedule.created_at,
                        'updated_at': schedule.updated_at
                    })
                
                return result
                
            finally:
                session.close()
                
        except Exception as e:
            self.logger.error(f"Failed to list schedules: {e}")
            return []
    
    def _create_apscheduler_job(self, schedule: Schedule, show: Show) -> None:
        """
        Create an APScheduler job for a schedule.
        
        Args:
            schedule: Schedule database record
            show: Show database record
        """
        try:
            schedule_type = ScheduleType(schedule.schedule_type)
            
            # Create appropriate trigger based on schedule type
            if schedule_type == ScheduleType.ONE_TIME:
                trigger = DateTrigger(run_date=schedule.start_time)
                
            elif schedule_type == ScheduleType.DAILY:
                trigger = CronTrigger(
                    hour=schedule.start_time.hour,
                    minute=schedule.start_time.minute,
                    second=schedule.start_time.second
                )
                
            elif schedule_type == ScheduleType.WEEKDAYS:
                trigger = CronTrigger(
                    day_of_week='mon-fri',
                    hour=schedule.start_time.hour,
                    minute=schedule.start_time.minute,
                    second=schedule.start_time.second
                )
                
            elif schedule_type == ScheduleType.WEEKLY:
                if schedule.days_of_week:
                    days = schedule.days_of_week
                else:
                    days = str(schedule.start_time.weekday())
                
                trigger = CronTrigger(
                    day_of_week=days,
                    hour=schedule.start_time.hour,
                    minute=schedule.start_time.minute,
                    second=schedule.start_time.second
                )
                
            elif schedule_type == ScheduleType.CUSTOM_CRON:
                # Parse cron expression
                cron_parts = schedule.cron_expression.split()
                if len(cron_parts) != 5:
                    raise ValueError(f"Invalid cron expression: {schedule.cron_expression}")
                
                trigger = CronTrigger(
                    minute=cron_parts[0],
                    hour=cron_parts[1],
                    day=cron_parts[2],
                    month=cron_parts[3],
                    day_of_week=cron_parts[4]
                )
            
            else:
                raise ValueError(f"Unsupported schedule type: {schedule_type}")
            
            # Add job to scheduler
            self.scheduler.add_job(
                func=self._execute_recording,
                trigger=trigger,
                id=schedule.id,
                args=[schedule.id, show.id, show.name, show.stream_url, 
                      schedule.duration_minutes, show.output_format],
                name=f"Recording: {show.name}",
                replace_existing=True
            )
            
            self.logger.debug(f"Created APScheduler job for schedule {schedule.id}")
            
        except Exception as e:
            self.logger.error(f"Failed to create APScheduler job for schedule {schedule.id}: {e}")
            raise
    
    def _execute_recording(self, schedule_id: str, show_id: int, show_name: str,
                          stream_url: str, duration_minutes: int, output_format: str) -> None:
        """
        Execute a scheduled recording.
        
        Args:
            schedule_id: ID of the schedule
            show_id: ID of the show
            show_name: Name of the show
            stream_url: Stream URL to record
            duration_minutes: Duration in minutes
            output_format: Output format
        """
        try:
            self.logger.info(f"Executing scheduled recording: {show_name} (schedule: {schedule_id})")
            
            # Call the recording callback if provided
            if self.recording_callback:
                recording_id = f"scheduled_{schedule_id}_{int(datetime.now().timestamp())}"
                success = self.recording_callback(
                    show_id=show_id,
                    show_name=show_name,
                    stream_url=stream_url,
                    duration_minutes=duration_minutes,
                    output_format=output_format,
                    recording_id=recording_id,
                    schedule_id=schedule_id
                )
                
                if success:
                    self.logger.info(f"Successfully started scheduled recording {recording_id}")
                else:
                    self.logger.error(f"Failed to start scheduled recording for schedule {schedule_id}")
            else:
                self.logger.warning(f"No recording callback configured for schedule {schedule_id}")
                
        except Exception as e:
            self.logger.error(f"Error executing scheduled recording {schedule_id}: {e}")
    
    def _job_executed(self, event) -> None:
        """Handle job execution events."""
        self.logger.debug(f"Job {event.job_id} executed successfully")
    
    def _job_error(self, event) -> None:
        """Handle job error events."""
        self.logger.error(f"Job {event.job_id} failed: {event.exception}")
    
    def _job_missed(self, event) -> None:
        """Handle job missed events."""
        self.logger.warning(f"Job {event.job_id} was missed")


# Global scheduler instance (will be initialized with proper dependencies)
recording_scheduler: Optional[RecordingScheduler] = None