"""
Integrated WhatsApp Chatbot
Combines Gallabox WhatsApp API with Groq AI chatbot
"""

import os
import sys
from typing import Optional, Dict, Any
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../..'))

# Reload environment variables
load_dotenv(override=True)

from src.core.chatbot import GroqChatbot, create_chatbot
from src.api.gallabox_client import GallaboxClient

class WhatsAppChatbot:
    """WhatsApp chatbot that uses Groq AI for responses with persistent memory"""
    
    def __init__(self, use_persistent_memory: bool = True):
        """
        Initialize the WhatsApp chatbot
        
        Args:
            use_persistent_memory: Whether to use persistent conversation memory
        """
        # Reload environment to get latest API key
        load_dotenv(override=True)
        
        # Initialize Groq chatbot with persistent memory
        groq_api_key = os.getenv("GROQ_API_KEY")
        if not groq_api_key:
            raise ValueError("GROQ_API_KEY not found in environment. Please check your .env file.")
        
        self.chatbot = create_chatbot(
            api_key=groq_api_key,
            use_persistent_memory=use_persistent_memory
        )
        
        # Initialize Gallabox client
        self.gallabox = GallaboxClient()
    
    def refresh_api_key(self):
        """Refresh the API key from environment and recreate chatbot instance"""
        load_dotenv(override=True)
        new_api_key = os.getenv("GROQ_API_KEY")
        if not new_api_key:
            raise ValueError("GROQ_API_KEY not found in environment after refresh")
        
        old_key = self.chatbot.api_key if self.chatbot else None
        print(f"🔄 Refreshing API key...")
        print(f"   Old key ends with: ...{old_key[-10:] if old_key else 'None'}")
        print(f"   New key ends with: ...{new_api_key[-10:]}")
        
        # Always recreate to ensure latest API key is used
        use_memory = self.chatbot.use_persistent_memory
        self.chatbot = create_chatbot(
            api_key=new_api_key,
            use_persistent_memory=use_memory
        )
        print(f"✅ API key refreshed successfully")
    
    def process_incoming_message(self, user_phone: str, user_message: str) -> str:
        """
        Process incoming message and generate AI response
        
        The chatbot automatically handles property queries using tools,
        so we just need to pass the message to get_response().
        
        Args:
            user_phone: User's phone number
            user_message: The message from user
            
        Returns:
            AI-generated response
        """
        # Get AI response - the chatbot will automatically use tools for property queries
        ai_response = self.chatbot.get_response(
            user_message=user_message,
            user_phone=user_phone,
            use_history=True
        )
        
        return ai_response
    
    def respond_to_message(self, user_phone: str, user_message: str) -> Dict[str, Any]:
        """
        Process incoming message and send AI response
        
        Args:
            user_phone: User's phone number
            user_message: The message from user
            
        Returns:
            API response from sending the message
        """
        # Get AI response
        ai_response = self.process_incoming_message(user_phone, user_message)
        
        # Send response via Gallabox
        return self.gallabox.send_text_message(user_phone, ai_response)
    
    def send_message(self, phone_number: str, message: str) -> Dict[str, Any]:
        """
        Send a WhatsApp message directly
        
        Args:
            phone_number: Recipient phone number
            message: Message text to send
            
        Returns:
            API response
        """
        print(f"Sending message to {phone_number}: {message}")
        return self.gallabox.send_text_message(phone_number, message)
    
    def clear_user_history(self, user_phone: str):
        """Clear conversation history for a specific user"""
        self.chatbot.clear_history(user_phone)

