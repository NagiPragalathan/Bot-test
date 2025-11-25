"""
Script to send a test WhatsApp message
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.api import GallaboxClient
from dotenv import load_dotenv

load_dotenv()

def main():
    """Send a test message"""
    client = GallaboxClient()
    
    phone_number = os.getenv("TEST_PHONE", "917401268091")
    message = "Hello! This is a test message from Truliv WhatsApp Bot."
    
    print(f"\n📤 Sending test message to {phone_number}...")
    
    try:
        response = client.send_text_message(phone_number, message)
        print("✅ Message sent successfully!")
        print(f"   Message ID: {response.get('id', 'N/A')}")
        print(f"   Status: {response.get('status', 'N/A')}")
    except Exception as e:
        print(f"❌ Error: {e}")
        print("\n💡 Note: Free-form messages only work if recipient messaged you within last 24 hours.")
        print("   For new conversations, use template messages instead.")

if __name__ == "__main__":
    main()

