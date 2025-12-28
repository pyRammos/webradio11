#!/usr/bin/env python3
"""
Configuration management system for the radio recording application.

This module provides centralized configuration management with database storage,
validation for external services, and type-safe configuration objects.
"""

import json
import requests
from typing import Optional, List, Dict, Any
from dataclasses import asdict

from models import (
    db_manager, SystemConfig, PushoverConfig, NextcloudConfig, ScheduleDefaults
)
from logging_config import get_config_logger

logger = get_config_logger()


class ConfigError(Exception):
    """Exception raised for configuration-related errors."""
    pass


class ConfigurationManager:
    """
    Manages system-wide configuration with database persistence and validation.
    
    This class provides a centralized interface for managing all system configuration,
    including external service credentials and default values.
    """
    
    def __init__(self):
        """Initialize the configuration manager."""
        self.logger = logger
        self.logger.info("Configuration manager initialized")
    
    def _get_config_value(self, key: str, default: str = "") -> str:
        """
        Get a configuration value from the database.
        
        Args:
            key: Configuration key
            default: Default value if key doesn't exist
            
        Returns:
            Configuration value as string
        """
        session = db_manager.get_session()
        try:
            config = session.query(SystemConfig).filter_by(key=key).first()
            if config:
                return config.value
            return default
        finally:
            session.close()
    
    def _set_config_value(self, key: str, value: str) -> None:
        """
        Set a configuration value in the database.
        
        Args:
            key: Configuration key
            value: Configuration value
        """
        session = db_manager.get_session()
        try:
            config = session.query(SystemConfig).filter_by(key=key).first()
            if config:
                config.value = value
            else:
                config = SystemConfig(key=key, value=value)
                session.add(config)
            session.commit()
            self.logger.debug(f"Set configuration: {key}")
        except Exception as e:
            session.rollback()
            self.logger.error(f"Failed to set configuration {key}: {e}")
            raise ConfigError(f"Failed to set configuration {key}: {e}")
        finally:
            session.close()
    
    def _bool_from_string(self, value: str) -> bool:
        """Convert string to boolean."""
        return value.lower() in ('true', '1', 'yes', 'on')
    
    def _bool_to_string(self, value: bool) -> str:
        """Convert boolean to string."""
        return 'true' if value else 'false'
    
    # Pushover Configuration
    def get_pushover_config(self) -> PushoverConfig:
        """
        Get Pushover notification configuration.
        
        Returns:
            PushoverConfig object with current settings
        """
        try:
            api_token = self._get_config_value('pushover_api_token', '')
            user_key = self._get_config_value('pushover_user_key', '')
            enabled = self._bool_from_string(self._get_config_value('pushover_enabled', 'true'))
            
            config = PushoverConfig(
                api_token=api_token,
                user_key=user_key,
                enabled=enabled
            )
            
            self.logger.debug("Retrieved Pushover configuration")
            return config
            
        except Exception as e:
            self.logger.error(f"Failed to get Pushover configuration: {e}")
            raise ConfigError(f"Failed to get Pushover configuration: {e}")
    
    def set_pushover_config(self, api_token: str, user_key: str, enabled: bool = True) -> bool:
        """
        Set Pushover notification configuration with validation.
        
        Args:
            api_token: Pushover API token
            user_key: Pushover user key
            enabled: Whether notifications are enabled
            
        Returns:
            True if configuration was set successfully
            
        Raises:
            ConfigError: If validation fails
        """
        try:
            # Validate configuration if credentials are provided
            if api_token and user_key:
                if not self._validate_pushover_config(api_token, user_key):
                    raise ConfigError("Invalid Pushover credentials")
            
            # Store configuration
            self._set_config_value('pushover_api_token', api_token)
            self._set_config_value('pushover_user_key', user_key)
            self._set_config_value('pushover_enabled', self._bool_to_string(enabled))
            
            self.logger.info("Pushover configuration updated successfully")
            return True
            
        except ConfigError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to set Pushover configuration: {e}")
            raise ConfigError(f"Failed to set Pushover configuration: {e}")
    
    def _validate_pushover_config(self, api_token: str, user_key: str) -> bool:
        """
        Validate Pushover configuration by testing API connectivity.
        
        Args:
            api_token: Pushover API token
            user_key: Pushover user key
            
        Returns:
            True if credentials are valid
        """
        try:
            # Test Pushover API with validation endpoint
            url = "https://api.pushover.net/1/users/validate.json"
            data = {
                'token': api_token,
                'user': user_key
            }
            
            response = requests.post(url, data=data, timeout=10)
            
            if response.status_code == 200:
                result = response.json()
                if result.get('status') == 1:
                    self.logger.info("Pushover credentials validated successfully")
                    return True
                else:
                    self.logger.warning(f"Pushover validation failed: {result.get('errors', [])}")
                    return False
            else:
                self.logger.warning(f"Pushover API returned status {response.status_code}")
                return False
                
        except requests.RequestException as e:
            self.logger.warning(f"Failed to validate Pushover credentials: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Unexpected error validating Pushover: {e}")
            return False
    
    # Nextcloud Configuration
    def get_nextcloud_config(self) -> NextcloudConfig:
        """
        Get Nextcloud file upload configuration.
        
        Returns:
            NextcloudConfig object with current settings
        """
        try:
            url = self._get_config_value('nextcloud_url', '')
            username = self._get_config_value('nextcloud_username', '')
            password = self._get_config_value('nextcloud_password', '')
            base_path = self._get_config_value('nextcloud_base_path', '/recordings')
            enabled = self._bool_from_string(self._get_config_value('nextcloud_enabled', 'true'))
            
            config = NextcloudConfig(
                url=url,
                username=username,
                password=password,
                base_path=base_path,
                enabled=enabled
            )
            
            self.logger.debug("Retrieved Nextcloud configuration")
            return config
            
        except Exception as e:
            self.logger.error(f"Failed to get Nextcloud configuration: {e}")
            raise ConfigError(f"Failed to get Nextcloud configuration: {e}")
    
    def set_nextcloud_config(self, url: str, username: str, password: str, 
                           base_path: str = "/recordings", enabled: bool = True) -> bool:
        """
        Set Nextcloud file upload configuration with validation.
        
        Args:
            url: Nextcloud server URL
            username: Nextcloud username
            password: Nextcloud password
            base_path: Base path for uploads
            enabled: Whether uploads are enabled
            
        Returns:
            True if configuration was set successfully
            
        Raises:
            ConfigError: If validation fails
        """
        try:
            # Validate configuration if credentials are provided
            if url and username and password:
                if not self._validate_nextcloud_config(url, username, password):
                    raise ConfigError("Invalid Nextcloud credentials or connection failed")
            
            # Store configuration
            self._set_config_value('nextcloud_url', url)
            self._set_config_value('nextcloud_username', username)
            self._set_config_value('nextcloud_password', password)
            self._set_config_value('nextcloud_base_path', base_path)
            self._set_config_value('nextcloud_enabled', self._bool_to_string(enabled))
            
            self.logger.info("Nextcloud configuration updated successfully")
            return True
            
        except ConfigError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to set Nextcloud configuration: {e}")
            raise ConfigError(f"Failed to set Nextcloud configuration: {e}")
    
    def _validate_nextcloud_config(self, url: str, username: str, password: str) -> bool:
        """
        Validate Nextcloud configuration by testing connectivity.
        
        Args:
            url: Nextcloud server URL
            username: Nextcloud username
            password: Nextcloud password
            
        Returns:
            True if connection is successful
        """
        try:
            # Clean up URL
            if not url.startswith(('http://', 'https://')):
                url = f"https://{url}"
            
            # Test WebDAV endpoint
            webdav_url = f"{url.rstrip('/')}/remote.php/dav/files/{username}/"
            
            response = requests.request(
                'PROPFIND',
                webdav_url,
                auth=(username, password),
                timeout=10,
                headers={'Depth': '0'}
            )
            
            if response.status_code in (200, 207):  # 207 is Multi-Status for WebDAV
                self.logger.info("Nextcloud connection validated successfully")
                return True
            else:
                self.logger.warning(f"Nextcloud returned status {response.status_code}")
                return False
                
        except requests.RequestException as e:
            self.logger.warning(f"Failed to validate Nextcloud connection: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Unexpected error validating Nextcloud: {e}")
            return False
    
    # Schedule Defaults Configuration
    def get_schedule_defaults(self) -> ScheduleDefaults:
        """
        Get default values for new schedules.
        
        Returns:
            ScheduleDefaults object with current settings
        """
        try:
            start_offset = int(self._get_config_value('schedule_default_start_offset_minutes', '2'))
            duration = int(self._get_config_value('schedule_default_duration_minutes', '5'))
            auto_detect = self._bool_from_string(self._get_config_value('schedule_auto_detect_format', 'true'))
            
            config = ScheduleDefaults(
                default_start_offset_minutes=start_offset,
                default_duration_minutes=duration,
                auto_detect_format=auto_detect
            )
            
            self.logger.debug("Retrieved schedule defaults")
            return config
            
        except Exception as e:
            self.logger.error(f"Failed to get schedule defaults: {e}")
            raise ConfigError(f"Failed to get schedule defaults: {e}")
    
    def set_schedule_defaults(self, start_offset_minutes: int = 2, 
                            duration_minutes: int = 5, 
                            auto_detect_format: bool = True) -> bool:
        """
        Set default values for new schedules.
        
        Args:
            start_offset_minutes: Default start time offset from now
            duration_minutes: Default recording duration
            auto_detect_format: Whether to auto-detect stream format
            
        Returns:
            True if configuration was set successfully
        """
        try:
            self._set_config_value('schedule_default_start_offset_minutes', str(start_offset_minutes))
            self._set_config_value('schedule_default_duration_minutes', str(duration_minutes))
            self._set_config_value('schedule_auto_detect_format', self._bool_to_string(auto_detect_format))
            
            self.logger.info("Schedule defaults updated successfully")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to set schedule defaults: {e}")
            raise ConfigError(f"Failed to set schedule defaults: {e}")
    
    # Validation and Health Checks
    def validate_all_configs(self) -> List[str]:
        """
        Validate all external service configurations.
        
        Returns:
            List of error messages (empty if all valid)
        """
        errors = []
        
        try:
            # Validate Pushover if configured
            pushover_config = self.get_pushover_config()
            if pushover_config.enabled and pushover_config.api_token and pushover_config.user_key:
                if not self._validate_pushover_config(pushover_config.api_token, pushover_config.user_key):
                    errors.append("Pushover configuration is invalid")
            
            # Validate Nextcloud if configured
            nextcloud_config = self.get_nextcloud_config()
            if (nextcloud_config.enabled and nextcloud_config.url and 
                nextcloud_config.username and nextcloud_config.password):
                if not self._validate_nextcloud_config(
                    nextcloud_config.url, 
                    nextcloud_config.username, 
                    nextcloud_config.password
                ):
                    errors.append("Nextcloud configuration is invalid")
            
            if not errors:
                self.logger.info("All configurations validated successfully")
            else:
                self.logger.warning(f"Configuration validation found {len(errors)} errors")
                
        except Exception as e:
            self.logger.error(f"Error during configuration validation: {e}")
            errors.append(f"Configuration validation failed: {e}")
        
        return errors
    
    def get_all_config(self) -> Dict[str, Any]:
        """
        Get all configuration as a dictionary for debugging/export.
        
        Returns:
            Dictionary containing all configuration (passwords masked)
        """
        try:
            pushover_config = self.get_pushover_config()
            nextcloud_config = self.get_nextcloud_config()
            schedule_defaults = self.get_schedule_defaults()
            
            # Mask sensitive information
            config_dict = {
                'pushover': {
                    'api_token': '***' if pushover_config.api_token else '',
                    'user_key': '***' if pushover_config.user_key else '',
                    'enabled': pushover_config.enabled
                },
                'nextcloud': {
                    'url': nextcloud_config.url,
                    'username': nextcloud_config.username,
                    'password': '***' if nextcloud_config.password else '',
                    'base_path': nextcloud_config.base_path,
                    'enabled': nextcloud_config.enabled
                },
                'schedule_defaults': asdict(schedule_defaults)
            }
            
            return config_dict
            
        except Exception as e:
            self.logger.error(f"Failed to get all configuration: {e}")
            raise ConfigError(f"Failed to get all configuration: {e}")


# Global configuration manager instance
config_manager = ConfigurationManager()