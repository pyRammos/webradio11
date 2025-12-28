#!/usr/bin/env python3
"""
Database initialization script for the radio recording system.

This script creates the database tables and initializes default configuration.
Following the development principle of clean data model evolution, this script
can be run to recreate the database from scratch during development.
"""

import os
import sys
from pathlib import Path

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from models import db_manager, DatabaseManager


def init_database(recreate: bool = False):
    """
    Initialize the database with tables and default configuration.
    
    Args:
        recreate: If True, drop existing tables and recreate them
    """
    # Ensure data directory exists
    data_dir = Path("data")
    data_dir.mkdir(exist_ok=True)
    
    print("Initializing radio recorder database...")
    
    if recreate:
        print("Dropping existing tables...")
        db_manager.drop_tables()
    
    print("Creating database tables...")
    db_manager.create_tables()
    
    print("Initializing default configuration...")
    db_manager.initialize_default_config()
    
    print("Database initialization complete!")


def main():
    """Main entry point for the script."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Initialize radio recorder database")
    parser.add_argument(
        "--recreate", 
        action="store_true", 
        help="Drop existing tables and recreate them"
    )
    
    args = parser.parse_args()
    
    try:
        init_database(recreate=args.recreate)
    except Exception as e:
        print(f"Error initializing database: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()