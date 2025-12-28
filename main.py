#!/usr/bin/env python3
"""
Main entry point for the radio recording system.

This module provides the main application entry point and coordinates
the initialization of all system components.
"""

import sys
import argparse
from pathlib import Path

from logging_config import setup_logging, get_logger
from models import db_manager


def main():
    """Main application entry point."""
    parser = argparse.ArgumentParser(description="Radio Recording and Podcast Automation System")
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        default="INFO",
        help="Set the logging level"
    )
    parser.add_argument(
        "--init-db",
        action="store_true",
        help="Initialize the database (create tables and default config)"
    )
    parser.add_argument(
        "--recreate-db",
        action="store_true",
        help="Recreate the database (drop and create tables)"
    )
    
    args = parser.parse_args()
    
    # Set up logging
    setup_logging(args.log_level)
    logger = get_logger("main")
    
    logger.info("Starting Radio Recording System")
    logger.info(f"Log level: {args.log_level}")
    
    try:
        # Ensure required directories exist
        for directory in ["logs", "config", "recordings", "data", "tests"]:
            Path(directory).mkdir(exist_ok=True)
            logger.debug(f"Ensured directory exists: {directory}")
        
        # Database initialization if requested
        if args.recreate_db:
            logger.info("Recreating database...")
            db_manager.drop_tables()
            db_manager.create_tables()
            db_manager.initialize_default_config()
            logger.info("Database recreated successfully")
        elif args.init_db:
            logger.info("Initializing database...")
            db_manager.create_tables()
            db_manager.initialize_default_config()
            logger.info("Database initialized successfully")
        
        # TODO: Initialize other components (scheduler, recording manager, web interface)
        logger.info("System initialization complete")
        
        # For now, just keep the application running
        logger.info("Radio Recording System is ready")
        logger.info("Press Ctrl+C to stop")
        
        try:
            while True:
                import time
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Shutting down...")
    
    except Exception as e:
        logger.error(f"Application error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()