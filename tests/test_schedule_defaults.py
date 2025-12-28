#!/usr/bin/env python3
"""
Test script for the ScheduleDefaultsManager functionality.

This debugging script tests the ScheduleDefaultsManager class functionality
following the development principle of placing investigation scripts in tests/.
"""

import sys
import os
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from schedule_defaults import ScheduleDefaultsManager, StreamInfo
from config_manager import ConfigurationManager
from logging_config import setup_logging, get_logger


def test_schedule_defaults():
    """Test the ScheduleDefaultsManager functionality."""
    # Set up logging
    setup_logging("DEBUG")
    logger = get_logger("test_schedule_defaults")
    
    logger.info("Starting ScheduleDefaultsManager tests...")
    
    try:
        # Initialize configuration manager
        config_manager = ConfigurationManager()
        
        # Set some test defaults
        config_manager.set_schedule_defaults(
            start_offset_minutes=3,
            duration_minutes=10,
            auto_detect_format=True
        )
        
        # Initialize schedule defaults manager
        defaults_manager = ScheduleDefaultsManager(config_manager)
        
        # Test 1: Get schedule defaults
        logger.info("Test 1: Get schedule defaults")
        defaults = defaults_manager.get_schedule_defaults()
        logger.info(f"Schedule defaults: {defaults}")
        
        assert defaults.start_offset_minutes == 3, "Start offset should be 3 minutes"
        assert defaults.duration_minutes == 10, "Duration should be 10 minutes"
        assert defaults.auto_detect_format == True, "Auto-detect should be enabled"
        
        # Test 2: Generate default schedule values (without stream URL)
        logger.info("Test 2: Generate default schedule values (no stream)")
        default_values = defaults_manager.generate_default_schedule_values()
        logger.info(f"Default values: {default_values}")
        
        # Verify start time is approximately 3 minutes from now
        time_diff = (default_values['start_time'] - datetime.now()).total_seconds()
        assert 170 <= time_diff <= 190, f"Start time should be ~3 minutes from now, got {time_diff} seconds"
        assert default_values['duration_minutes'] == 10, "Duration should be 10 minutes"
        assert default_values['output_format'] == 'mp3', "Default format should be mp3"
        assert default_values['auto_detected'] == False, "Should not be auto-detected without URL"
        
        # Test 3: Test stream format detection with invalid URL
        logger.info("Test 3: Test stream format detection (invalid URL)")
        invalid_stream_info = defaults_manager.detect_stream_format("http://invalid.example.com/stream.mp3")
        logger.info(f"Invalid stream info: {invalid_stream_info}")
        
        assert invalid_stream_info.error_message is not None, "Should have error message for invalid URL"
        assert invalid_stream_info.format == "mp3", "Should fallback to mp3 format"
        
        # Test 4: Test stream URL validation with invalid URL
        logger.info("Test 4: Test stream URL validation (invalid URL)")
        is_valid, error_msg = defaults_manager.validate_stream_url("http://invalid.example.com/stream.mp3")
        logger.info(f"Validation result: valid={is_valid}, error='{error_msg}'")
        
        assert is_valid == False, "Invalid URL should not be valid"
        assert len(error_msg) > 0, "Should have error message"
        
        # Test 5: Test format determination logic
        logger.info("Test 5: Test format determination logic")
        
        # Test various format/codec combinations
        test_cases = [
            ("mp3", "mp3", "mp3"),
            ("aac", "aac", "aac"),
            ("hls", "aac", "aac"),
            ("mpegts", "mp3", "mp3"),
            ("unknown", "vorbis", "ogg"),
            ("unknown", "unknown", "mp3"),  # fallback
        ]
        
        for format_name, codec_name, expected in test_cases:
            result = defaults_manager._determine_output_format(format_name, codec_name)
            logger.info(f"Format determination: {format_name}/{codec_name} -> {result} (expected: {expected})")
            assert result == expected, f"Expected {expected}, got {result}"
        
        # Test 6: Test safe conversion methods
        logger.info("Test 6: Test safe conversion methods")
        
        # Test _safe_int
        assert defaults_manager._safe_int("123") == 123
        assert defaults_manager._safe_int("123.45") == 123
        assert defaults_manager._safe_int(None) is None
        assert defaults_manager._safe_int("invalid") is None
        
        # Test _safe_float
        assert defaults_manager._safe_float("123.45") == 123.45
        assert defaults_manager._safe_float("123") == 123.0
        assert defaults_manager._safe_float(None) is None
        assert defaults_manager._safe_float("invalid") is None
        
        logger.info("Safe conversion tests passed")
        
        # Test 7: Test with different configuration values
        logger.info("Test 7: Test with different configuration values")
        
        # Update configuration
        config_manager.set_schedule_defaults(
            start_offset_minutes=5,
            duration_minutes=15,
            auto_detect_format=False
        )
        
        # Get updated defaults
        updated_defaults = defaults_manager.get_schedule_defaults()
        logger.info(f"Updated defaults: {updated_defaults}")
        
        assert updated_defaults.start_offset_minutes == 5, "Start offset should be updated to 5"
        assert updated_defaults.duration_minutes == 15, "Duration should be updated to 15"
        assert updated_defaults.auto_detect_format == False, "Auto-detect should be disabled"
        
        # Test 8: Test fallback behavior when config fails
        logger.info("Test 8: Test fallback behavior")
        
        # Create manager without config (should use fallbacks)
        fallback_manager = ScheduleDefaultsManager(None)
        fallback_defaults = fallback_manager.get_schedule_defaults()
        logger.info(f"Fallback defaults: {fallback_defaults}")
        
        # Should have reasonable fallback values
        assert fallback_defaults.start_offset_minutes > 0, "Fallback start offset should be positive"
        assert fallback_defaults.duration_minutes > 0, "Fallback duration should be positive"
        assert fallback_defaults.output_format in ['mp3', 'aac', 'wav'], "Fallback format should be valid"
        
        # Test 9: Test generate defaults with stream URL (will fail but test the logic)
        logger.info("Test 9: Test generate defaults with stream URL")
        
        # This will fail to detect format but should still return defaults
        stream_defaults = defaults_manager.generate_default_schedule_values("http://example.com/test.mp3")
        logger.info(f"Stream defaults: {stream_defaults}")
        
        assert 'start_time' in stream_defaults, "Should have start_time"
        assert 'duration_minutes' in stream_defaults, "Should have duration_minutes"
        assert 'output_format' in stream_defaults, "Should have output_format"
        assert 'auto_detected' in stream_defaults, "Should have auto_detected flag"
        
        logger.info("All ScheduleDefaultsManager tests completed successfully!")
        
    except Exception as e:
        logger.error(f"ScheduleDefaultsManager test failed: {e}")
        raise


if __name__ == "__main__":
    test_schedule_defaults()