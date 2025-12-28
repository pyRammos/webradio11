# Implementation Plan: Radio Recording and Podcast Automation System

## Overview

This implementation plan breaks down the radio recording system into discrete coding tasks that build incrementally. The approach focuses on core functionality first, then adds advanced features like recovery, RSS generation, and web interface. Each task builds on previous work to ensure a working system at each checkpoint.

## Tasks

- [x] 1. Set up project structure and core data models
  - Create Python virtual environment and install dependencies (Flask, APScheduler, SQLAlchemy, requests, ffmpeg-python, hypothesis)
  - Create explicit directory structure for Docker compatibility: `logs/`, `config/`, `recordings/`, `data/`, `tests/`
  - Define SQLAlchemy models for Show, Podcast, Schedule, Recording, and system configuration
  - Create database initialization and migration scripts
  - Set up basic logging configuration with explicit log directory
  - _Requirements: 8.1, 9.4_

- [x] 1.1 Write property test for data model persistence
  - **Property 2: Show Metadata Round Trip**
  - **Validates: Requirements 1.2**

- [x] 2. Implement configuration management system
  - [x] 2.1 Create ConfigurationManager class with database storage
    - Implement get/set methods for Pushover, Nextcloud, and schedule defaults
    - Add configuration validation for external services
    - Store configuration database in data/ directory for persistence
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.6_

  - [x] 2.2 Write property tests for configuration management
    - **Property 34: Configuration Persistence**
    - **Property 35: Configuration Validation**
    - **Validates: Requirements 9.3, 9.4**

- [x] 3. Build core recording functionality
  - [x] 3.1 Implement AudioRecorder class with ffmpeg integration
    - Create ffmpeg process management for stream recording
    - Implement basic recording start/stop functionality
    - Add recording status monitoring and file size tracking
    - _Requirements: 3.1, 4.1, 4.2_

  - [x] 3.2 Write property test for ffmpeg invocation
    - **Property 8: FFmpeg Recording Invocation**
    - **Validates: Requirements 3.1**

  - [x] 3.3 Implement FileSystemManager for organized storage
    - Create directory structure generation ([ShowName]/YYYY/MM-MMM/) within recordings/ folder
    - Implement filename generation with format [ShowName]YYMMDD-DDD.[ext]
    - Add file operations with proper error handling and explicit directory creation
    - Ensure all recording paths are relative to recordings/ base directory for Docker compatibility
    - _Requirements: 4.1, 4.2, 4.3_

  - [x] 3.4 Write property tests for file organization
    - **Property 14: Filename Format Generation**
    - **Property 15: Directory Structure Creation**
    - **Validates: Requirements 4.1, 4.2**

- [x] 4. Implement scheduling system
  - [x] 4.1 Create Scheduler class using APScheduler
    - Implement schedule creation for one-time, daily, weekdays, and weekly patterns
    - Add schedule persistence and retrieval from database
    - Integrate with RecordingManager for automatic recording triggers
    - _Requirements: 2.1, 2.2, 2.3, 8.2_

  - [x] 4.2 Write property test for schedule patterns
    - **Property 6: Schedule Pattern Support**
    - **Property 7: Timezone Consistency**
    - **Validates: Requirements 2.1, 2.2**

  - [x] 4.3 Implement schedule defaults and stream format detection
    - Add default value generation (start time +2 min, duration 5 min)
    - Implement stream format auto-detection using ffprobe
    - _Requirements: 2.5_

  - [x] 4.4 Write property test for schedule defaults
    - **Property 33: Schedule Default Values**
    - **Validates: Requirements 2.5**

- [x] 5. Build recording manager and recovery system
  - [x] 5.1 Create RecordingManager class
    - Implement recording lifecycle management (start, monitor, stop)
    - Add concurrent recording support for multiple shows
    - Implement recording status classification (complete, partial, failed)
    - _Requirements: 1.5, 3.6, 3.7, 3.8_

  - [x] 5.2 Write property tests for recording management
    - **Property 5: Concurrent Recording Capability**
    - **Property 13: Recording Status Classification**
    - **Validates: Requirements 1.5, 3.6, 3.7, 3.8**

  - [x] 5.3 Implement stream recovery and retry logic with refined strategy
    - Add 2-minute retry intervals for stream interruptions
    - Implement segment-based recording with temporary recording folder
    - Add 30-second file size monitoring to detect stalled FFmpeg processes
    - Implement FFmpeg process crash recovery with segment file creation
    - Add segment file naming with .tmp1, .tmp2, etc. pattern
    - Implement FFmpeg concat for merging segments into final recording
    - Add maximum 100 segments limit to prevent runaway recovery
    - Use FFprobe for accurate duration measurement of merged files
    - Implement simple journal for atomic merge operations
    - Ensure recording never exceeds scheduled end time
    - _Requirements: 3.2, 3.3, 3.4, 3.5, 3.9, 3.10, 3.11, 3.12, 3.13_

  - [x] 5.4 Write property tests for recovery behavior
    - **Property 9: Stream Recovery Retry Timing**
    - **Property 10: Stream Recovery Segment Creation**
    - **Property 11: Process Recovery and Monitoring**
    - **Property 12: Recording Time Boundary Enforcement**
    - **Property 14: Segment File Naming**
    - **Property 15: Segment File Merging**
    - **Property 16: Recovery Segment Limits**
    - **Property 17: Duration Measurement Accuracy**
    - **Property 18: Atomic Merge Operations**
    - **Validates: Requirements 3.2, 3.3, 3.4, 3.5, 3.9, 3.10, 3.11, 3.12, 3.13**

- [x] 6. Checkpoint - Core recording system validation
  - Ensure all tests pass, verify basic recording functionality works end-to-end

- [ ] 7. Implement startup recovery system
  - [-] 7.1 Add startup recording detection and resumption
    - Check for active recordings that should be running on application start
    - Calculate remaining recording time and resume if still within window
    - Handle edge cases for recordings that should have ended
    - _Requirements: 8.6_

  - [x] 7.2 Write property test for startup recovery
    - **Property 29: Startup Recording Recovery**
    - **Validates: Requirements 8.6**

- [ ] 8. Build RSS feed generation system
  - [ ] 8.1 Create RSSGenerator class
    - Implement Apple podcast format RSS feed generation
    - Add UUID-based RSS feed URLs (/rss/{uuid})
    - Implement automatic feed updates when recordings complete
    - _Requirements: 5.1, 5.2, 5.3, 5.6_

  - [ ] 8.2 Write property tests for RSS generation
    - **Property 19: RSS Feed Generation per Show**
    - **Property 20: RSS URL Pattern**
    - **Property 24: RSS Metadata Inclusion**
    - **Validates: Requirements 5.1, 5.2, 5.6**

  - [ ] 8.3 Implement RSS feed maintenance
    - Add recording removal from RSS feeds when deleted
    - Ensure RSS feeds include all available recordings
    - Handle RSS feed updates for podcast associations
    - _Requirements: 5.4, 5.5_

  - [ ] 8.4 Write property tests for RSS maintenance
    - **Property 21: Automatic RSS Feed Updates**
    - **Property 22: RSS Feed Recording Removal**
    - **Property 23: RSS Feed Completeness**
    - **Validates: Requirements 5.3, 5.4, 5.5**

- [ ] 9. Implement external service integrations
  - [ ] 9.1 Create PushoverClient for notifications
    - Implement notification sending with recording status, duration, and file size
    - Add retry logic for failed notifications
    - Integrate with configuration management for credentials
    - _Requirements: 7.1, 7.2_

  - [ ] 9.2 Write property tests for notifications
    - **Property 25: Notification Delivery**
    - **Property 26: Notification Content Completeness**
    - **Validates: Requirements 7.1, 7.2**

  - [ ] 9.3 Create NextcloudClient for file uploads
    - Implement automatic recording uploads with directory structure preservation
    - Add upload retry logic and status tracking
    - Integrate with configuration management for connection details
    - _Requirements: 4.4, 4.5_

  - [ ] 9.4 Write property tests for Nextcloud integration
    - **Property 17: Nextcloud Upload Structure Preservation**
    - **Property 18: Local File Serving**
    - **Validates: Requirements 4.4, 4.5**

- [ ] 10. Build Flask web interface
  - [ ] 10.1 Create basic Flask application structure
    - Set up Flask app with blueprints for shows, podcasts, recordings, and config
    - Implement basic HTML templates with responsive design
    - Add static file serving for CSS/JS
    - _Requirements: 6.7_

  - [ ] 10.2 Implement show management interface
    - Create forms for show CRUD operations with stream URL validation
    - Add show listing with search and filtering capabilities
    - Implement schedule creation and management for each show
    - _Requirements: 1.1, 1.4, 2.1_

  - [ ] 10.3 Write unit tests for show management
    - Test show creation, editing, and deletion workflows
    - Test stream URL validation
    - **Validates: Requirements 1.1, 1.4**

  - [ ] 10.4 Implement podcast management interface
    - Create forms for podcast CRUD operations
    - Add podcast listing and recording association functionality
    - Implement RSS feed display and sharing
    - _Requirements: 6.1, 6.2_

  - [ ] 10.5 Write property tests for podcast operations
    - **Property 30: Podcast CRUD Operations**
    - **Property 31: Recording-Podcast Association**
    - **Validates: Requirements 6.1, 6.2**

- [ ] 11. Implement recording management interface
  - [ ] 11.1 Create recording list and playback interface
    - Display recordings with status, duration, and file size
    - Add audio playback capability with HTML5 audio controls
    - Implement recording download functionality
    - _Requirements: 6.3_

  - [ ] 11.2 Add bulk operations for recordings
    - Implement multi-select functionality with checkboxes
    - Add bulk delete and bulk download operations
    - Include confirmation dialogs for destructive operations
    - _Requirements: 6.4_

  - [ ] 11.3 Write property test for bulk operations
    - **Property 32: Bulk Recording Operations**
    - **Validates: Requirements 6.4**

- [ ] 12. Implement system configuration interface
  - [ ] 12.1 Create configuration forms
    - Add Pushover configuration form with credential validation
    - Add Nextcloud configuration form with connection testing
    - Add schedule defaults configuration
    - _Requirements: 9.1, 9.2, 9.3, 9.6_

  - [ ] 12.2 Write property test for service independence
    - **Property 36: Service Toggle Independence**
    - **Validates: Requirements 9.5**

- [ ] 13. Add logging and monitoring interface
  - [ ] 13.1 Implement system logging display
    - Create log viewer with filtering by component and level
    - Add real-time log updates using WebSocket or polling
    - Include log export functionality
    - _Requirements: 7.3, 7.4_

  - [ ] 13.2 Write property test for comprehensive logging
    - **Property 27: Comprehensive Logging**
    - **Validates: Requirements 7.3**

- [ ] 14. Final integration and testing
  - [ ] 14.1 Implement end-to-end workflow testing
    - Test complete workflow: create show → schedule recording → record → generate RSS → upload to Nextcloud
    - Verify all components work together correctly
    - Test error scenarios and recovery mechanisms

  - [ ] 14.2 Write integration tests for critical paths
    - Test recording lifecycle from schedule to completion
    - Test RSS feed generation and updates
    - Test external service integrations

- [ ] 15. Final checkpoint - Complete system validation
  - Ensure all tests pass, verify system works end-to-end, ask user if questions arise

## Notes

- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation of system functionality
- Property tests validate universal correctness properties using Hypothesis library
- Unit tests validate specific examples and integration points
- The system uses Flask in debug mode for development, with future Docker deployment support
- All tests are required for comprehensive development from the start