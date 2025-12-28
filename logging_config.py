"""
Logging configuration for the radio recording system.

This module sets up structured logging with file and console handlers,
following the development principle of explicit directory creation for Docker compatibility.
"""

import logging
import logging.handlers
import os
from pathlib import Path
from datetime import datetime


def setup_logging(log_level: str = "INFO", log_to_file: bool = True):
    """
    Set up logging configuration for the application.
    
    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_to_file: Whether to log to file in addition to console
    """
    # Ensure logs directory exists
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)
    
    # Create root logger
    logger = logging.getLogger()
    logger.setLevel(getattr(logging, log_level.upper()))
    
    # Clear any existing handlers
    logger.handlers.clear()
    
    # Create formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, log_level.upper()))
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    if log_to_file:
        # File handler with rotation
        log_file = logs_dir / "radio_recorder.log"
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5
        )
        file_handler.setLevel(getattr(logging, log_level.upper()))
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        
        # Error log file
        error_log_file = logs_dir / "radio_recorder_errors.log"
        error_handler = logging.handlers.RotatingFileHandler(
            error_log_file,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(formatter)
        logger.addHandler(error_handler)
    
    # Log startup message
    logger.info("Logging system initialized")
    logger.info(f"Log level: {log_level}")
    logger.info(f"Logging to file: {log_to_file}")
    
    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a specific component.
    
    Args:
        name: Name of the component/module
        
    Returns:
        Logger instance
    """
    return logging.getLogger(name)


# Component-specific loggers
def get_recording_logger() -> logging.Logger:
    """Get logger for recording operations."""
    return get_logger("radio_recorder.recording")


def get_scheduler_logger() -> logging.Logger:
    """Get logger for scheduler operations."""
    return get_logger("radio_recorder.scheduler")


def get_web_logger() -> logging.Logger:
    """Get logger for web interface operations."""
    return get_logger("radio_recorder.web")


def get_config_logger() -> logging.Logger:
    """Get logger for configuration operations."""
    return get_logger("radio_recorder.config")


def get_rss_logger() -> logging.Logger:
    """Get logger for RSS generation operations."""
    return get_logger("radio_recorder.rss")


def get_external_logger() -> logging.Logger:
    """Get logger for external service operations."""
    return get_logger("radio_recorder.external")