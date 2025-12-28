#!/usr/bin/env python3
"""
Recovery journal manager for atomic operations during recording recovery.

This module provides the RecoveryJournal class for managing atomic operations
during segment merging and recovery processes to ensure data integrity.
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from enum import Enum

from logging_config import get_logger

logger = get_logger("recovery_journal")


class JournalOperationType(Enum):
    """Types of journal operations."""
    SEGMENT_MERGE = "segment_merge"
    FILE_MOVE = "file_move"
    CLEANUP = "cleanup"


@dataclass
class JournalEntry:
    """A single journal entry for an atomic operation."""
    recording_id: str
    operation_type: JournalOperationType
    timestamp: datetime
    status: str  # 'pending', 'in_progress', 'completed', 'failed'
    segments: List[str]  # List of segment file paths
    target_path: str  # Final target path
    temp_path: Optional[str] = None  # Temporary path during operation
    error_message: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        data = asdict(self)
        data['operation_type'] = self.operation_type.value
        data['timestamp'] = self.timestamp.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'JournalEntry':
        """Create from dictionary (JSON deserialization)."""
        data['operation_type'] = JournalOperationType(data['operation_type'])
        data['timestamp'] = datetime.fromisoformat(data['timestamp'])
        return cls(**data)


class RecoveryJournal:
    """
    Manages recovery journal for atomic operations.
    
    The journal ensures that segment merging and file operations can be
    recovered in case of system crashes or failures during the process.
    """
    
    def __init__(self, journal_dir: str = "data"):
        """
        Initialize the recovery journal.
        
        Args:
            journal_dir: Directory to store journal files
        """
        self.journal_dir = Path(journal_dir)
        self.journal_file = self.journal_dir / "recovery_journal.json"
        self.logger = logger
        
        # Ensure journal directory exists
        self.journal_dir.mkdir(parents=True, exist_ok=True)
        
        # Load existing journal entries
        self.entries: Dict[str, JournalEntry] = {}
        self._load_journal()
        
        self.logger.info(f"Recovery journal initialized with {len(self.entries)} existing entries")
    
    def create_entry(self, recording_id: str, operation_type: JournalOperationType,
                    segments: List[str], target_path: str, 
                    temp_path: Optional[str] = None) -> str:
        """
        Create a new journal entry for an atomic operation.
        
        Args:
            recording_id: ID of the recording
            operation_type: Type of operation
            segments: List of segment file paths
            target_path: Final target path
            temp_path: Temporary path during operation
            
        Returns:
            Entry ID for tracking the operation
        """
        try:
            entry_id = f"{recording_id}_{operation_type.value}_{int(datetime.now().timestamp())}"
            
            entry = JournalEntry(
                recording_id=recording_id,
                operation_type=operation_type,
                timestamp=datetime.now(),
                status='pending',
                segments=segments,
                target_path=target_path,
                temp_path=temp_path
            )
            
            self.entries[entry_id] = entry
            self._save_journal()
            
            self.logger.info(f"Created journal entry {entry_id} for recording {recording_id}")
            return entry_id
            
        except Exception as e:
            self.logger.error(f"Failed to create journal entry: {e}")
            raise
    
    def update_entry_status(self, entry_id: str, status: str, 
                          error_message: Optional[str] = None) -> None:
        """
        Update the status of a journal entry.
        
        Args:
            entry_id: ID of the journal entry
            status: New status ('pending', 'in_progress', 'completed', 'failed')
            error_message: Error message if status is 'failed'
        """
        try:
            if entry_id not in self.entries:
                self.logger.warning(f"Journal entry {entry_id} not found")
                return
            
            entry = self.entries[entry_id]
            entry.status = status
            entry.error_message = error_message
            
            self._save_journal()
            
            self.logger.debug(f"Updated journal entry {entry_id} status to {status}")
            
        except Exception as e:
            self.logger.error(f"Failed to update journal entry {entry_id}: {e}")
    
    def complete_entry(self, entry_id: str) -> None:
        """
        Mark a journal entry as completed and remove it.
        
        Args:
            entry_id: ID of the journal entry to complete
        """
        try:
            if entry_id in self.entries:
                recording_id = self.entries[entry_id].recording_id
                del self.entries[entry_id]
                self._save_journal()
                
                self.logger.info(f"Completed and removed journal entry {entry_id} for recording {recording_id}")
            
        except Exception as e:
            self.logger.error(f"Failed to complete journal entry {entry_id}: {e}")
    
    def get_pending_entries(self) -> List[JournalEntry]:
        """
        Get all pending journal entries that need recovery.
        
        Returns:
            List of pending journal entries
        """
        return [entry for entry in self.entries.values() 
                if entry.status in ['pending', 'in_progress']]
    
    def get_entry(self, entry_id: str) -> Optional[JournalEntry]:
        """
        Get a specific journal entry.
        
        Args:
            entry_id: ID of the journal entry
            
        Returns:
            Journal entry or None if not found
        """
        return self.entries.get(entry_id)
    
    def cleanup_old_entries(self, max_age_hours: int = 24) -> None:
        """
        Clean up old completed or failed entries.
        
        Args:
            max_age_hours: Maximum age in hours for entries to keep
        """
        try:
            cutoff_time = datetime.now().timestamp() - (max_age_hours * 3600)
            entries_to_remove = []
            
            for entry_id, entry in self.entries.items():
                if (entry.status in ['completed', 'failed'] and 
                    entry.timestamp.timestamp() < cutoff_time):
                    entries_to_remove.append(entry_id)
            
            for entry_id in entries_to_remove:
                del self.entries[entry_id]
            
            if entries_to_remove:
                self._save_journal()
                self.logger.info(f"Cleaned up {len(entries_to_remove)} old journal entries")
            
        except Exception as e:
            self.logger.error(f"Failed to cleanup old journal entries: {e}")
    
    def _load_journal(self) -> None:
        """Load journal entries from disk."""
        try:
            if self.journal_file.exists():
                with open(self.journal_file, 'r') as f:
                    data = json.load(f)
                
                for entry_id, entry_data in data.items():
                    try:
                        self.entries[entry_id] = JournalEntry.from_dict(entry_data)
                    except Exception as e:
                        self.logger.warning(f"Failed to load journal entry {entry_id}: {e}")
                
                self.logger.debug(f"Loaded {len(self.entries)} journal entries from disk")
            
        except Exception as e:
            self.logger.error(f"Failed to load journal from disk: {e}")
            # Continue with empty journal
            self.entries = {}
    
    def _save_journal(self) -> None:
        """Save journal entries to disk."""
        try:
            data = {entry_id: entry.to_dict() 
                   for entry_id, entry in self.entries.items()}
            
            # Write to temporary file first, then rename (atomic operation)
            temp_file = self.journal_file.with_suffix('.tmp')
            with open(temp_file, 'w') as f:
                json.dump(data, f, indent=2)
            
            # Atomic rename
            temp_file.replace(self.journal_file)
            
            self.logger.debug(f"Saved {len(self.entries)} journal entries to disk")
            
        except Exception as e:
            self.logger.error(f"Failed to save journal to disk: {e}")
            raise


# Global recovery journal instance
recovery_journal = RecoveryJournal()