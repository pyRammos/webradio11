# Design Document: Radio Recording and Podcast Automation System

## Overview

The radio recording and podcast automation system is a Python-based application that automatically records internet radio streams according to user-defined schedules, converts them into podcast episodes, and serves them via RSS feeds. The system emphasizes reliability through robust error handling, automatic recovery mechanisms, and comprehensive logging.

The architecture follows a modular design with clear separation between scheduling, recording, file management, RSS generation, and web interface components. The system uses APScheduler for internal job scheduling, ffmpeg for audio recording, Flask for the web interface, and integrates with Pushover for notifications and Nextcloud for backup storage.

## Development Principles

The following principles guide the development and maintenance of this system:

### 1. Root Cause Resolution Over Workarounds
When encountering issues during development, always identify and fix the underlying problem rather than implementing workarounds. If something isn't working correctly:
- Stop and analyze the root cause
- Design a proper solution that addresses the fundamental issue
- Implement the fix even if it requires significant refactoring
- Avoid quick patches that mask deeper problems

### 2. Clean Data Model Evolution
During development, data model changes should be handled cleanly:
- When modifying database schema or data structures, drop and recreate the database
- Do not write migration scripts during development phase
- Start with fresh, clean data that matches the new model
- This ensures data integrity and prevents legacy data issues

### 3. Debugging and Investigation Scripts
When creating scripts to test functionality or investigate issues:
- Place all debugging and investigation scripts in a dedicated `tests/` folder
- Use descriptive names that explain the script's purpose
- Keep scripts for future reference and debugging
- Document any findings or insights within the scripts

### 4. Docker-Ready Directory Structure
Since the system will eventually be containerized:
- Explicitly create all directories that require persistence (`logs/`, `config/`, `recordings/`, `data/`)
- Do not rely on implicit directory creation
- Design file paths to be easily mounted as Docker volumes
- Separate application code from persistent data storage

These principles ensure clean development practices and smooth transition to production deployment.

## Architecture

The system follows a layered architecture with the following main components:

```mermaid
graph TB
    subgraph "Web Layer"
        WEB[Flask Web Interface]
        API[REST API Endpoints]
    end
    
    subgraph "Application Layer"
        SCHED[APScheduler]
        MGR[Recording Manager]
        RSS[RSS Generator]
        NOTIF[Notification Service]
    end
    
    subgraph "Recording Layer"
        REC[Audio Recorder]
        FFMPEG[FFmpeg Process Manager]
        RECOVERY[Recovery Handler]
    end
    
    subgraph "Storage Layer"
        FS[File System Manager]
        DB[SQLite Database]
        NC[Nextcloud Client]
    end
    
    WEB --> MGR
    API --> MGR
    SCHED --> MGR
    MGR --> REC
    MGR --> RSS
    MGR --> NOTIF
    REC --> FFMPEG
    REC --> RECOVERY
    REC --> FS
    FS --> NC
    MGR --> DB
    RSS --> FS
```

**Key Architectural Principles:**
- **Separation of Concerns**: Each component has a single, well-defined responsibility
- **Fault Tolerance**: Robust error handling and recovery mechanisms throughout
- **Modularity**: Components can be tested and maintained independently
- **Extensibility**: Design supports future enhancements like Docker deployment

## Component Communication

Components communicate through well-defined interfaces using dependency injection and event-driven patterns:

- **Synchronous Communication**: Direct method calls for immediate operations (CRUD, validation)
- **Asynchronous Communication**: Event queues for recording lifecycle events
- **Shared State**: SQLite database for persistent data, in-memory state for active recordings
- **Configuration**: Centralized configuration management for all components

```python
# Example communication flow
scheduler.schedule_recording(show, schedule) 
  -> recording_manager.start_recording(show, schedule)
  -> audio_recorder.start_stream_capture(stream_url, output_path, duration)
  -> file_manager.create_recording_path(show, date)
  -> rss_generator.update_feed(show, recording)
  -> notification_service.send_completion_notice(recording)
```

## Components and Interfaces

### 1. Web Interface (Flask Application)

**Responsibilities:**
- Provide web-based management interface for shows, podcasts, and recordings
- Display recording status and logs
- Handle user interactions for CRUD operations on shows, podcasts, and schedules
- Support bulk operations for recordings (multi-select delete/download)

**Key Interfaces:**
```python
class WebInterface:
    def show_list() -> List[Show]
    def create_show(show_data: dict) -> Show
    def edit_show(show_id: str, show_data: dict) -> Show
    def delete_show(show_id: str) -> bool
    
    def podcast_list() -> List[Podcast]
    def create_podcast(podcast_data: dict) -> Podcast
    def edit_podcast(podcast_id: str, podcast_data: dict) -> Podcast
    def delete_podcast(podcast_id: str) -> bool
    
    def recording_list(show_id: str) -> List[Recording]
    def delete_recordings(recording_ids: List[str]) -> bool
    def download_recordings(recording_ids: List[str]) -> bytes
    def associate_recording_with_podcast(recording_id: str, podcast_id: str) -> bool
    def system_logs() -> List[LogEntry]
```

### 2. Recording Manager

**Responsibilities:**
- Coordinate recording operations across all shows
- Manage recording lifecycle (start, monitor, stop) based on start time + duration
- Handle concurrent recordings for different shows
- Check for missed recordings during application startup and resume if still within recording window
- Interface with scheduler and other components

**Key Interfaces:**
```python
class RecordingManager:
    def start_recording(show: Show, schedule: Schedule) -> Recording
    def stop_recording(recording_id: str) -> RecordingResult
    def get_active_recordings() -> List[Recording]
    def handle_recording_failure(recording: Recording, error: Exception)
    def check_missed_recordings_on_startup() -> List[Recording]
    def resume_missed_recording(schedule: Schedule) -> Optional[Recording]
    def calculate_remaining_duration(start_time: datetime, duration_minutes: int) -> int
```

### 3. Audio Recorder

**Responsibilities:**
- Execute ffmpeg processes to capture audio streams
- Monitor recording progress and detect failures
- Implement recovery logic for stream interruptions
- Generate recording metadata (duration, file size)

**Key Interfaces:**
```python
class AudioRecorder:
    def start_stream_capture(stream_url: str, output_path: str, duration: int) -> Process
    def monitor_recording(process: Process) -> RecordingStatus
    def resume_recording(existing_file: str, stream_url: str, remaining_time: int) -> Process
    def get_recording_stats(file_path: str) -> RecordingStats
```

### 4. Scheduler (APScheduler Integration)

**Responsibilities:**
- Manage recording schedules (one-time and recurring)
- Trigger recording start events at scheduled times
- Handle schedule modifications and deletions
- Persist schedule information across application restarts

**Key Interfaces:**
```python
class Scheduler:
    def add_schedule(show: Show, schedule_config: dict) -> str
    def remove_schedule(schedule_id: str) -> bool
    def update_schedule(schedule_id: str, schedule_config: dict) -> bool
    def get_upcoming_recordings() -> List[ScheduledRecording]
```

### 5. RSS Generator

**Responsibilities:**
- Generate Apple-compatible RSS feeds for each show
- Update feeds automatically when recordings complete
- Serve RSS feeds via unique UUID-based URLs
- Handle RSS metadata and episode information

**Key Interfaces:**
```python
class RSSGenerator:
    def generate_feed(show: Show) -> str
    def update_feed(show: Show, new_recording: Recording)
    def get_feed_url(show: Show) -> str
    def validate_feed(feed_content: str) -> bool
```

### 6. File System Manager

**Responsibilities:**
- Organize recordings in structured directory hierarchy
- Generate standardized filenames
- Handle file operations (create, delete, move)
- Manage storage space and cleanup operations

**Key Interfaces:**
```python
class FileSystemManager:
    def create_recording_path(show: Show, date: datetime) -> str
    def generate_filename(show: Show, date: datetime, format: str) -> str
    def ensure_directory_structure(path: str)
    def delete_recording_files(recording: Recording) -> bool
```

### 8. Configuration Manager

**Responsibilities:**
- Manage system-wide configuration settings
- Handle external service credentials (Pushover, Nextcloud)
- Provide default values for scheduling and recording
- Validate configuration on startup

**Key Interfaces:**
```python
class ConfigurationManager:
    def get_pushover_config() -> PushoverConfig
    def set_pushover_config(api_token: str, user_key: str) -> bool
    def get_nextcloud_config() -> NextcloudConfig
    def set_nextcloud_config(url: str, username: str, password: str, base_path: str) -> bool
    def get_schedule_defaults() -> ScheduleDefaults
    def validate_all_configs() -> List[ConfigError]
```

**Responsibilities:**
- Upload completed recordings to Nextcloud storage
- Maintain directory structure consistency
- Handle upload failures and retries
- Provide upload status and progress information

**Key Interfaces:**
```python
class NextcloudClient:
    def upload_recording(local_path: str, remote_path: str) -> bool
    def create_remote_directory(path: str) -> bool
    def check_connection() -> bool
    def get_upload_status(file_path: str) -> UploadStatus
```

## Data Models

### Show Model
```python
@dataclass
class Show:
    id: str  # UUID
    name: str
    stream_url: str
    output_format: str  # mp3, aac, etc.
    created_at: datetime
    updated_at: datetime
```

### Podcast Model
```python
@dataclass
class Podcast:
    id: str  # UUID
    title: str
    description: str
    image_url: str
    language: str
    category: str
    author: str
    rss_uuid: str  # UUID for RSS feed URL
    created_at: datetime
    updated_at: datetime
```

### Schedule Model
```python
@dataclass
class Schedule:
    id: str  # UUID
    show_id: str
    schedule_type: str  # 'once', 'daily', 'weekdays', 'weekly'
    start_time: time
    duration_minutes: int
    start_date: date
    days_of_week: Optional[List[int]]  # For weekly schedules
    is_active: bool
```

### Recording Model
```python
@dataclass
class Recording:
    id: str  # UUID
    show_id: str
    podcast_id: Optional[str]  # Can be associated with a podcast
    schedule_id: str
    start_time: datetime
    end_time: datetime
    status: str  # 'scheduled', 'recording', 'complete', 'partial', 'failed'
    file_path: str
    file_size: int
    duration_seconds: int
    interruption_count: int
    error_message: Optional[str]
    created_at: datetime
```

### Configuration Models
```python
@dataclass
class PushoverConfig:
    api_token: str
    user_key: str
    enabled: bool = True

@dataclass
class NextcloudConfig:
    url: str
    username: str
    password: str
    base_path: str
    enabled: bool = True

@dataclass
class ScheduleDefaults:
    default_start_offset_minutes: int = 2  # Start time = now + 2 minutes
    default_duration_minutes: int = 5
    auto_detect_format: bool = True  # Use stream's format as default
```

### Database Schema

The system uses SQLite for persistence with the following tables:

```sql
CREATE TABLE shows (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    stream_url TEXT NOT NULL,
    output_format TEXT DEFAULT 'mp3',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE podcasts (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    image_url TEXT,
    language TEXT DEFAULT 'en',
    category TEXT,
    author TEXT,
    rss_uuid TEXT NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE schedules (
    id TEXT PRIMARY KEY,
    show_id TEXT NOT NULL,
    schedule_type TEXT NOT NULL,
    start_time TIME NOT NULL,
    duration_minutes INTEGER NOT NULL,
    start_date DATE NOT NULL,
    days_of_week TEXT,  -- JSON array for weekly schedules
    is_active BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (show_id) REFERENCES shows (id) ON DELETE CASCADE
);

CREATE TABLE recordings (
    id TEXT PRIMARY KEY,
    show_id TEXT NOT NULL,
    podcast_id TEXT,
    schedule_id TEXT,
    start_time TIMESTAMP NOT NULL,
    end_time TIMESTAMP NOT NULL,
    status TEXT NOT NULL,
    file_path TEXT,
    file_size INTEGER DEFAULT 0,
    duration_seconds INTEGER DEFAULT 0,
    interruption_count INTEGER DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (show_id) REFERENCES shows (id) ON DELETE CASCADE,
    FOREIGN KEY (podcast_id) REFERENCES podcasts (id) ON DELETE SET NULL
);

CREATE TABLE system_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    level TEXT NOT NULL,
    component TEXT NOT NULL,
    message TEXT NOT NULL,
    recording_id TEXT,
    FOREIGN KEY (recording_id) REFERENCES recordings (id)
);

CREATE TABLE system_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Default configuration values
INSERT INTO system_config (key, value) VALUES 
    ('pushover_api_token', ''),
    ('pushover_user_key', ''),
    ('pushover_enabled', 'true'),
    ('nextcloud_url', ''),
    ('nextcloud_username', ''),
    ('nextcloud_password', ''),
    ('nextcloud_base_path', '/recordings'),
    ('nextcloud_enabled', 'true'),
    ('schedule_default_start_offset_minutes', '2'),
    ('schedule_default_duration_minutes', '5'),
    ('schedule_auto_detect_format', 'true');
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

The following properties define the correctness requirements for the radio recording system. Each property represents a universal rule that must hold across all valid inputs and system states.

### Property 1: Stream URL Validation
*For any* stream URL provided when creating a show, the system should validate accessibility before storing the show configuration.
**Validates: Requirements 1.1, 8.5**

### Property 2: Show Metadata Round Trip
*For any* valid show metadata (title, description, image URL, language, category), storing and then retrieving the show should return equivalent metadata.
**Validates: Requirements 1.2**

### Property 3: RSS UUID Uniqueness
*For any* set of shows created in the system, all generated RSS feed UUIDs should be unique.
**Validates: Requirements 1.3**

### Property 4: Show Deletion Cascade
*For any* show with associated schedules and recordings, deleting the show should remove all associated data and stop any active recordings.
**Validates: Requirements 1.4**

### Property 5: Concurrent Recording Capability
*For any* set of shows with different names, the system should allow simultaneous recording without interference between recordings.
**Validates: Requirements 1.5, 2.4, 8.3**

### Property 6: Schedule Pattern Support
*For any* valid schedule configuration (one-time, daily, weekdays, weekly), the system should store and retrieve the schedule pattern correctly.
**Validates: Requirements 2.1**

### Property 7: Timezone Consistency
*For any* schedule created in the system, all time calculations should use the computer's local timezone consistently.
**Validates: Requirements 2.2**

### Property 8: FFmpeg Recording Invocation
*For any* recording start request, the system should invoke ffmpeg with correct stream URL and output parameters.
**Validates: Requirements 3.1**

### Property 9: Stream Recovery Retry Timing
*For any* stream interruption during recording, the system should retry connection attempts at 2-minute intervals.
**Validates: Requirements 3.2**

### Property 10: Stream Recovery Segment Creation
*For any* recovered stream connection, new audio data should be captured in segment files using temporary recording folder with proper naming pattern.
**Validates: Requirements 3.3, 3.9**

### Property 11: Process Recovery and Monitoring
*For any* ffmpeg process that stops unexpectedly, the system should detect the failure within 30 seconds using file size monitoring and restart recording.
**Validates: Requirements 3.4**

### Property 12: Recording Time Boundary Enforcement
*For any* scheduled recording, the system should never record past the scheduled end time, regardless of recovery attempts.
**Validates: Requirements 3.5**

### Property 13: Recording Status Classification
*For any* completed recording, the status should be classified as:
- "complete" if no interruptions occurred
- "partial" if duration is ≥10% of planned duration with interruptions  
- "failed" if duration is <10% of planned duration
**Validates: Requirements 3.6, 3.7, 3.8**

### Property 14: Segment File Naming
*For any* recording requiring recovery, segment files should follow the naming pattern [ShowName]YYMMDD-DDD.tmp1.[ext] with incrementing numeric parts.
**Validates: Requirements 3.9**

### Property 15: Segment File Merging
*For any* recording with multiple segments, the system should merge all segments using FFmpeg concat and move to final location.
**Validates: Requirements 3.10**

### Property 16: Recovery Segment Limits
*For any* recording recovery process, the system should limit creation to maximum 100 segments to prevent runaway processes.
**Validates: Requirements 3.11**

### Property 17: Duration Measurement Accuracy
*For any* merged recording, the system should use FFprobe to measure accurate duration.
**Validates: Requirements 3.12**

### Property 18: Atomic Merge Operations
*For any* segment merging operation, the system should use simple journal for atomic operations.
**Validates: Requirements 3.13**

### Property 19: Filename Format Generation
*For any* show and recording date, the generated filename should follow the format [ShowName]YYMMDD-DDD.[extension].
**Validates: Requirements 4.1**

### Property 20: Directory Structure Creation
*For any* recording, the file should be organized in the folder structure [ShowName]/YYYY/MM-MMM/filename.
**Validates: Requirements 4.2**

### Property 21: Audio Format Configuration
*For any* configured output format, recordings should be created in the specified audio format.
**Validates: Requirements 4.3**

### Property 22: Nextcloud Upload Structure Preservation
*For any* recording uploaded to Nextcloud, the remote folder structure should match the local folder structure.
**Validates: Requirements 4.4**

### Property 23: Local File Serving
*For any* audio file request (RSS or web), the system should serve files from local storage.
**Validates: Requirements 4.5**

### Property 24: RSS Feed Generation per Show
*For any* show in the system, a separate RSS feed should be generated using Apple podcast format.
**Validates: Requirements 5.1**

### Property 25: RSS URL Pattern
*For any* show's RSS feed, the URL should follow the pattern /rss/{show-uuid}.
**Validates: Requirements 5.2**

### Property 26: Automatic RSS Feed Updates
*For any* completed recording, the recording should automatically appear in the show's RSS feed.
**Validates: Requirements 5.3**

### Property 27: RSS Feed Recording Removal
*For any* deleted recording, the recording should be removed from the show's RSS feed.
**Validates: Requirements 5.4**

### Property 28: RSS Feed Completeness
*For any* show's RSS feed, all available recordings for that show should be included (no automatic cleanup).
**Validates: Requirements 5.5**

### Property 29: RSS Metadata Inclusion
*For any* show's RSS feed, the feed should include all user-provided metadata (title, description, image, language, category).
**Validates: Requirements 5.6**

### Property 30: Notification Delivery
*For any* completed recording, a Pushover notification should be sent with the recording status.
**Validates: Requirements 7.1**

### Property 31: Notification Content Completeness
*For any* successful recording notification, the notification should include audio length and file size.
**Validates: Requirements 7.2**

### Property 32: Comprehensive Logging
*For any* recording attempt or system event, detailed logs should be maintained with timestamp and context.
**Validates: Requirements 7.3**

### Property 33: Persistent Retry Behavior
*For any* failed recording, the system should continue retry attempts until manually cancelled by the user.
**Validates: Requirements 7.5**

### Property 34: Startup Recording Recovery
*For any* application restart during a scheduled recording window, the system should resume recording for the remaining duration if the recording window is still active.
**Validates: Requirements 8.6**

### Property 35: Podcast CRUD Operations
*For any* valid podcast data, the system should support create, read, update, and delete operations with proper data persistence.
**Validates: Requirements 6.1**

### Property 36: Recording-Podcast Association
*For any* recording and podcast, the system should allow associating recordings with podcasts and maintain this relationship.
**Validates: Requirements 6.2**

### Property 37: Bulk Recording Operations
*For any* set of selected recordings, the system should support bulk delete and download operations.
**Validates: Requirements 6.4**

### Property 38: Schedule Default Values
*For any* new schedule creation, the system should provide sensible defaults: start time as current time plus 2 minutes, duration of 5 minutes, and output format matching the stream's detected format.
**Validates: Requirements 2.5**

### Property 39: Configuration Persistence
*For any* valid configuration data (Pushover, Nextcloud, defaults), storing and retrieving the configuration should return equivalent values.
**Validates: Requirements 9.4**

### Property 40: Configuration Validation
*For any* external service configuration (Pushover API token, Nextcloud URL), the system should validate connectivity before storing the configuration.
**Validates: Requirements 9.3**

### Property 41: Service Toggle Independence
*For any* combination of Pushover and Nextcloud enable/disable states, each service should operate independently without affecting the other.
**Validates: Requirements 9.5**

## Stream Recovery Strategy

The system implements a sophisticated recovery strategy to handle stream interruptions and FFmpeg failures while maintaining audio quality and preventing data loss.

### Recovery Architecture

The recovery system operates on the principle of segment-based recording with atomic merging:

1. **Primary Recording**: Initial recording attempts use the final filename in a temporary recording folder
2. **Segment Creation**: When recovery is needed, subsequent attempts create numbered segment files
3. **Atomic Merging**: Upon completion, all segments are merged using FFmpeg concat and moved to final location
4. **Failure Detection**: Multiple detection mechanisms ensure rapid response to failures

### File Naming Strategy

**Primary Recording**: `[ShowName]YYMMDD-DDD.[ext]` in temporary recording folder
**Recovery Segments**: `[ShowName]YYMMDD-DDD.tmp1.[ext]`, `[ShowName]YYMMDD-DDD.tmp2.[ext]`, etc.
**Final Location**: `recordings/[ShowName]/YYYY/MM-MMM/[ShowName]YYMMDD-DDD.[ext]`

### Failure Detection Mechanisms

1. **FFmpeg Process Monitoring**: Direct process status checking
2. **File Size Monitoring**: 30-second intervals to detect stalled processes
3. **Stream Connectivity**: Network-level connection validation
4. **Recovery Thread**: Background monitoring every 2 minutes

### Recovery Process Flow

```
1. Detect FFmpeg failure or stream interruption
2. Check if recording window is still active (current time < end_time)
3. Create new segment file with incremented number (.tmp1, .tmp2, etc.)
4. Restart FFmpeg with remaining duration
5. Continue monitoring and repeat if necessary
6. Upon completion or timeout:
   a. Use FFmpeg concat to merge all segments
   b. Use FFprobe to measure accurate final duration
   c. Move merged file to final location
   d. Clean up temporary files
   e. Update database with final statistics
```

### Recovery Limits and Safety

- **Maximum Segments**: 100 segments per recording to prevent runaway processes
- **Time Boundary**: Never record past scheduled end time, regardless of recovery attempts
- **Retry Interval**: 2-minute intervals between recovery attempts
- **File Size Monitoring**: 30-second intervals to detect stalled FFmpeg processes

### Atomic Operations

The system uses a simple journal approach for atomic operations:

1. **Journal Entry**: Record intended operation before starting
2. **Perform Operation**: Execute FFmpeg concat and file moves
3. **Verify Success**: Check file integrity and update database
4. **Clean Journal**: Remove journal entry upon successful completion
5. **Recovery on Startup**: Check for incomplete operations and retry

### FFmpeg Integration

**Concat Demuxer**: Uses FFmpeg's concat demuxer for seamless audio merging
**Header Preservation**: Ensures proper audio headers in merged files
**Format Consistency**: Maintains consistent audio format across segments
**Duration Accuracy**: Uses FFprobe for precise duration measurement

### Error Handling

- **Network Failures**: Treated the same as other FFmpeg failures
- **Disk Space**: Graceful degradation with user notification
- **Permission Errors**: Clear error messages with suggested remediation
- **Corruption Detection**: File integrity checks during merge operations

This recovery strategy ensures maximum audio capture while maintaining system stability and preventing resource exhaustion.

The system implements comprehensive error handling across all components:

### Recording Failures
- **Stream Unavailable**: Retry every 2 minutes with exponential backoff for network errors
- **FFmpeg Crashes**: Automatic process restart with file appending
- **Disk Space Issues**: Graceful degradation with user notification
- **Permission Errors**: Clear error messages with suggested remediation

### Network Failures
- **Nextcloud Upload Failures**: Queue uploads for retry with exponential backoff
- **Pushover Notification Failures**: Log failures and retry up to 3 times
- **Stream Connection Issues**: Distinguish between temporary and permanent failures

### Data Integrity
- **Database Corruption**: Automatic backup and recovery mechanisms
- **File System Issues**: Validation of file operations with rollback capability
- **Concurrent Access**: Proper locking mechanisms for shared resources

### Recovery Strategies
- **Graceful Degradation**: System continues operating with reduced functionality
- **State Persistence**: Critical state saved to survive application restarts
- **User Notification**: Clear communication of issues and required actions

## Testing Strategy

The system employs a dual testing approach combining unit tests and property-based tests for comprehensive coverage.

### Property-Based Testing
Property-based tests validate universal correctness properties using the **Hypothesis** library for Python. Each correctness property listed above will be implemented as a property-based test with:

- **Minimum 100 iterations** per test to ensure comprehensive input coverage
- **Smart generators** that create realistic test data within valid input domains
- **Test tags** referencing design properties: **Feature: radio-recorder, Property N: [property description]**

Key property test categories:
- **Data integrity**: Round-trip properties for persistence operations
- **Concurrent behavior**: Multi-threaded recording scenarios
- **Error recovery**: Simulated failures with recovery validation
- **Format compliance**: RSS feed and filename format validation

### Unit Testing
Unit tests focus on specific examples, edge cases, and integration points:

- **Component Integration**: Interface contracts between components
- **Edge Cases**: Boundary conditions and error scenarios  
- **Example Validation**: Specific known-good inputs and outputs
- **Mock Integration**: External service interactions (Nextcloud, Pushover)

### Testing Configuration
- **Framework**: pytest for unit tests, Hypothesis for property-based tests
- **Coverage Target**: 90% code coverage with focus on critical paths
- **CI Integration**: Automated test execution on code changes
- **Performance Tests**: Recording duration and concurrent load validation

### Test Data Management
- **Isolated Test Environment**: Separate database and file system for tests
- **Cleanup Procedures**: Automatic cleanup of test artifacts
- **Realistic Data**: Test with actual radio stream URLs (when available)
- **Synthetic Streams**: Mock streams for reliable testing scenarios