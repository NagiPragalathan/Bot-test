"""
Persistent conversation memory management
Stores and retrieves conversation history per user
"""

import sqlite3
import json
import os
from typing import List, Dict, Optional
from datetime import datetime

class ConversationMemory:
    """Manages persistent conversation history per user"""
    
    def __init__(self, db_path: str = "storage/conversations.db"):
        """
        Initialize conversation memory
        
        Args:
            db_path: Path to SQLite database file
        """
        # Ensure storage directory exists
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        
        self.db_path = db_path
        self._init_database()
    
    def _init_database(self):
        """Initialize the database schema"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Create conversations table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_phone TEXT NOT NULL,
                user_message TEXT NOT NULL,
                assistant_message TEXT NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                metadata TEXT
            )
        """)
        
        # Create index for faster lookups
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_user_phone 
            ON conversations(user_phone)
        """)
        
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_timestamp 
            ON conversations(timestamp)
        """)
        
        conn.commit()
        conn.close()
    
    def add_message(self, user_phone: str, user_message: str, assistant_message: str, metadata: Optional[Dict] = None):
        """
        Add a message exchange to memory
        
        Args:
            user_phone: User's phone number
            user_message: User's message
            assistant_message: Assistant's response
            metadata: Optional metadata dictionary
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        metadata_json = json.dumps(metadata) if metadata else None
        
        cursor.execute("""
            INSERT INTO conversations (user_phone, user_message, assistant_message, metadata)
            VALUES (?, ?, ?, ?)
        """, (user_phone, user_message, assistant_message, metadata_json))
        
        conn.commit()
        conn.close()
    
    def get_history(self, user_phone: str, limit: int = 10) -> List[Dict[str, str]]:
        """
        Get conversation history for a user
        
        Args:
            user_phone: User's phone number
            limit: Maximum number of messages to retrieve
            
        Returns:
            List of message dictionaries with 'user' and 'assistant' keys
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT user_message, assistant_message 
            FROM conversations 
            WHERE user_phone = ? 
            ORDER BY timestamp DESC 
            LIMIT ?
        """, (user_phone, limit))
        
        rows = cursor.fetchall()
        conn.close()
        
        # Reverse to get chronological order (oldest first)
        history = [
            {"user": row[0], "assistant": row[1]}
            for row in reversed(rows)
        ]
        
        return history
    
    def clear_history(self, user_phone: str):
        """
        Clear conversation history for a user
        
        Args:
            user_phone: User's phone number
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            DELETE FROM conversations 
            WHERE user_phone = ?
        """, (user_phone,))
        
        conn.commit()
        conn.close()
    
    def get_user_count(self) -> int:
        """Get total number of unique users"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(DISTINCT user_phone) FROM conversations")
        count = cursor.fetchone()[0]
        
        conn.close()
        return count
    
    def get_total_messages(self) -> int:
        """Get total number of messages stored"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM conversations")
        count = cursor.fetchone()[0]
        
        conn.close()
        return count

