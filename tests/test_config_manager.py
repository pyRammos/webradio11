#!/usr/bin/env python3
"""
Test script for the configuration manager.

This debugging script tests the ConfigurationManager functionality
following the development principle of placing investigation scripts in tests/.
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config_manager import ConfigurationManager, ConfigError
from models import PushoverConfig, NextcloudConfig, ScheduleDefaults
from logging_config import setup_logging, get_logger


def test_configuration_manager():
    """Test the configuration manager functionality."""
    # Set up logging
    setup_logging("DEBUG")
    logger = get_logger("test_config_manager")
    
    logger.info("Starting configuration manager tests...")
    
    try:
        # Initialize configuration manager
        config_mgr = ConfigurationManager()
        
        # Test schedule defaults
        logger.info("Testing schedule defaults...")
        defaults = config_mgr.get_schedule_defaults()
        logger.info(f"Current defaults: {defaults}")
        
        # Update schedule defaults
        config_mgr.set_schedule_defaults(
            start_offset_minutes=3,
            duration_minutes=10,
            auto_detect_format=False
        )
        
        # Verify update
        updated_defaults = config_mgr.get_schedule_defaults()
        assert updated_defaults.default_start_offset_minutes == 3
        assert updated_defaults.default_duration_minutes == 10
        assert updated_defaults.auto_detect_format == False
        logger.info("Schedule defaults test passed!")
        
        # Test Pushover configuration (without validation)
        logger.info("Testing Pushover configuration...")
        pushover_config = config_mgr.get_pushover_config()
        logger.info(f"Current Pushover config: enabled={pushover_config.enabled}")
        
        # Set test Pushover config (will fail validation but should store)
        try:
            config_mgr.set_pushover_config("test_token", "test_user", enabled=False)
            logger.info("Pushover config set (validation expected to fail)")
        except ConfigError as e:
            logger.info(f"Expected validation error: {e}")
        
        # Test Nextcloud configuration (without validation)
        logger.info("Testing Nextcloud configuration...")
        nextcloud_config = config_mgr.get_nextcloud_config()
        logger.info(f"Current Nextcloud config: enabled={nextcloud_config.enabled}")
        
        # Set test Nextcloud config (will fail validation but should store)
        try:
            config_mgr.set_nextcloud_config(
                "https://test.example.com", 
                "testuser", 
                "testpass",
                "/test_recordings",
                enabled=False
            )
            logger.info("Nextcloud config set (validation expected to fail)")
        except ConfigError as e:
            logger.info(f"Expected validation error: {e}")
        
        # Test getting all configuration
        logger.info("Testing get_all_config...")
        all_config = config_mgr.get_all_config()
        logger.info(f"All config (masked): {all_config}")
        
        # Test validation (should find errors with test credentials)
        logger.info("Testing validate_all_configs...")
        errors = config_mgr.validate_all_configs()
        logger.info(f"Validation errors: {errors}")
        
        logger.info("All configuration manager tests completed successfully!")
        
    except Exception as e:
        logger.error(f"Configuration manager test failed: {e}")
        raise


if __name__ == "__main__":
    test_configuration_manager()