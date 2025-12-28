# Requirements Document

## Introduction

A radio recording and podcast automation system that records internet radio streams on scheduled times, converts them to podcast episodes with RSS feeds, and provides a web interface for management. The system handles stream interruptions gracefully with automatic recovery and provides reliable notifications about recording status.

## Glossary

- **System**: The radio recording and podcast automation application
- **Show**: A radio program with a specific name, stream URL, and recording schedule
- **Recording**: A single instance of capturing audio from a stream for a specific time period
- **Episode**: A completed recording file that becomes available in the RSS feed
- **Stream**: An internet audio stream URL (typically MP3 format)
- **Schedule**: The timing configuration for when recordings should occur
- **RSS_Feed**: An Apple-compatible RSS feed containing episodes for a specific show
- **Web_Interface**: The Flask-based web application for managing shows and recordings
- **Scheduler**: The internal system component that manages recording timing
- **Recorder**: The component that uses ffmpeg to capture audio streams
- **Nextcloud_Client**: The component that uploads recordings to Nextcloud storage

## Requirements

### Requirement 1: Show Management

**User Story:** As a user, I want to create and manage radio shows, so that I can configure what streams to record and when.

#### Acceptance Criteria

1. WHEN a user creates a new show, THE System SHALL validate the stream URL is accessible
2. WHEN a user provides show metadata, THE System SHALL store title, description, image URL, language, and category
3. THE System SHALL generate a unique UUID for each show's RSS feed
4. WHEN a user deletes a show, THE System SHALL remove all associated schedules and stop active recordings
5. THE System SHALL allow multiple shows with different names to record simultaneously

### Requirement 2: Recording Scheduling

**User Story:** As a user, I want to schedule recordings at specific times, so that I can automatically capture my favorite radio shows.

#### Acceptance Criteria

1. WHEN a user creates a schedule, THE System SHALL support one-time and recurring patterns (daily, weekdays, weekly)
2. THE System SHALL use the computer's local timezone for all scheduling
3. WHEN a scheduled recording time arrives, THE System SHALL start recording automatically
4. THE System SHALL allow different shows to record simultaneously
5. WHEN creating a new schedule, THE System SHALL provide default values: start time as current time plus 2 minutes, duration of 5 minutes, and output format matching the stream's detected format

### Requirement 3: Audio Recording and Recovery

**User Story:** As a user, I want reliable audio recording with automatic recovery, so that I don't miss content due to temporary stream issues.

#### Acceptance Criteria

1. WHEN recording starts, THE Recorder SHALL use ffmpeg to capture the audio stream
2. WHEN a stream becomes unavailable during recording, THE System SHALL retry connection every 2 minutes
3. WHEN a stream recovers, THE Recorder SHALL continue recording with segment files using temporary recording folder
4. WHEN ffmpeg crashes or stops unexpectedly, THE System SHALL detect the failure within 30 seconds using file size monitoring
5. THE System SHALL never record past the scheduled end time, even during recovery attempts
6. WHEN recording duration is at least 10% of planned duration, THE System SHALL classify it as "partial" if interrupted
7. WHEN recording completes without interruptions, THE System SHALL classify it as "complete"
8. WHEN recording captures less than 10% of planned duration, THE System SHALL classify it as "failed"
9. WHEN recovery is needed, THE System SHALL create segment files with naming pattern [ShowName]YYMMDD-DDD.tmp1.[ext], incrementing the numeric part
10. WHEN recording completes, THE System SHALL merge all segment files using FFmpeg concat and move to final location
11. THE System SHALL limit recovery to maximum 100 segments to prevent runaway processes
12. THE System SHALL use FFprobe to measure accurate duration of merged recordings
13. THE System SHALL use simple journal for atomic operations during segment merging

### Requirement 4: File Organization and Storage

**User Story:** As a user, I want recordings organized in a predictable folder structure, so that I can easily find and manage files.

#### Acceptance Criteria

1. THE System SHALL create recordings with filename format: [ShowName]YYMMDD-DDD.[extension]
2. THE System SHALL organize files in folder structure: [ShowName]/YYYY/MM-MMM/filename
3. THE System SHALL support configurable output audio formats (MP3, AAC, etc.)
4. THE Nextcloud_Client SHALL automatically upload recordings maintaining the same folder structure
5. THE System SHALL serve audio files from local storage for RSS feeds and web playback

### Requirement 5: RSS Feed Generation

**User Story:** As a user, I want automatic RSS feed generation, so that I can subscribe to my recorded shows as podcasts.

#### Acceptance Criteria

1. THE System SHALL generate a separate RSS feed for each show using Apple podcast format
2. THE RSS_Feed SHALL be accessible at URL pattern /rss/{show-uuid}
3. WHEN a recording completes, THE System SHALL automatically add it to the show's RSS feed
4. WHEN a user deletes a recording, THE System SHALL remove it from the RSS feed
5. THE RSS_Feed SHALL include all available recordings for the show (no automatic cleanup)
6. THE RSS_Feed SHALL use show metadata provided by the user (title, description, image, language, category)

### Requirement 6: Podcast and Recording Management

**User Story:** As a user, I want to organize recordings into podcasts and manage them through a web interface, so that I can create curated podcast feeds and efficiently manage my content.

#### Acceptance Criteria

1. THE Web_Interface SHALL provide forms to create, edit, and delete podcasts
2. THE Web_Interface SHALL allow users to associate recordings with podcasts
3. THE Web_Interface SHALL display a list of completed recordings with playback capability
4. THE Web_Interface SHALL support bulk operations (multi-select) for deleting or downloading recordings
5. THE Web_Interface SHALL show recording logs and system activity
6. THE Web_Interface SHALL display recording status (complete, partial, failed) for each episode
7. THE Web_Interface SHALL be built using Flask in debug mode for development

### Requirement 7: Notifications and Monitoring

**User Story:** As a user, I want notifications about recording status, so that I know when recordings succeed or fail.

#### Acceptance Criteria

1. WHEN a scheduled recording ends, THE System SHALL send a Pushover notification with recording status
2. THE notification SHALL include recorded audio length and file size for successful recordings
3. THE System SHALL maintain detailed logs of all recording attempts and system events
4. THE Web_Interface SHALL display system logs for troubleshooting
5. THE System SHALL continue attempting failed recordings until manually cancelled by the user

### Requirement 9: System Configuration Management

**User Story:** As a user, I want to configure external services and system defaults, so that the system can integrate with my Pushover and Nextcloud accounts and provide convenient defaults.

#### Acceptance Criteria

1. THE Web_Interface SHALL provide forms to configure Pushover API credentials (API token, user key)
2. THE Web_Interface SHALL provide forms to configure Nextcloud connection details (URL, username, password, base path)
3. THE System SHALL validate Pushover and Nextcloud configurations when entered
4. THE System SHALL store configuration securely and persist across application restarts
5. THE System SHALL allow enabling/disabling Pushover notifications and Nextcloud uploads independently
6. THE System SHALL provide configurable default values for new schedules (start time offset, duration, format detection)

**User Story:** As a system administrator, I want a robust and maintainable system, so that recordings are reliable and the system is easy to deploy.

#### Acceptance Criteria

1. THE System SHALL be implemented in Python using virtual environments for development
2. THE Scheduler SHALL manage recording timing internally without relying on external cron
3. THE System SHALL handle multiple concurrent recordings for different shows
4. THE System SHALL be designed for future Docker deployment while supporting local development
5. THE System SHALL validate stream URLs when shows are created but not before each recording
6. WHEN the application starts, THE System SHALL check for any recordings that should be active and resume them for the remaining duration if still within the recording window

### Requirement 9: System Configuration Management

**User Story:** As a user, I want to configure external services and system defaults, so that the system can integrate with my Pushover and Nextcloud accounts and provide convenient defaults.

#### Acceptance Criteria

1. THE Web_Interface SHALL provide forms to configure Pushover API credentials (API token, user key)
2. THE Web_Interface SHALL provide forms to configure Nextcloud connection details (URL, username, password, base path)
3. THE System SHALL validate Pushover and Nextcloud configurations when entered
4. THE System SHALL store configuration securely and persist across application restarts
5. THE System SHALL allow enabling/disabling Pushover notifications and Nextcloud uploads independently
6. THE System SHALL provide configurable default values for new schedules (start time offset, duration, format detection)