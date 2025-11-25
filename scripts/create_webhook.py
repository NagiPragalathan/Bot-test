"""
Script to create and manage Gallabox webhooks
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.api import GallaboxClient
import json

def main():
    """Main function to create webhook"""
    client = GallaboxClient()
    
    print("\n" + "=" * 60)
    print("🔗 Gallabox Webhook Manager")
    print("=" * 60)
    
    # List existing webhooks
    print("\n➡ Listing all existing webhooks...")
    try:
        webhooks = client.list_webhooks()
        print("✔ Webhooks List:")
        print(json.dumps(webhooks, indent=2))
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Create new webhook
    print("\n➡ Creating new webhook...")
    webhook_url = os.getenv("WEBHOOK_URL", "http://72.61.145.102/webhook")
    
    # NOTE: You may need to adjust the events format based on Gallabox API documentation
    try:
        response = client.create_webhook(
            name="Truliv WhatsApp Bot",
            request_url=webhook_url,
            events=["message.in", "message.out"]  # TODO: Verify correct event format
        )
        print("✔ Webhook Created:")
        print(json.dumps(response, indent=2))
    except Exception as e:
        print(f"❌ Error creating webhook: {e}")
        print("\n💡 Tip: Check Gallabox API documentation for valid event names.")
    
    print("\n" + "=" * 60)

if __name__ == "__main__":
    main()

