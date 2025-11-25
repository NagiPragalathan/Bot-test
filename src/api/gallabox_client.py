"""
Gallabox WhatsApp API Client
Handles all communication with Gallabox API
"""

import requests
import os
from typing import Optional, Dict, Any
from dotenv import load_dotenv

load_dotenv()

class GallaboxClient:
    """Client for Gallabox WhatsApp API"""
    
    def __init__(self, api_key: Optional[str] = None, api_secret: Optional[str] = None, workspace_id: Optional[str] = None):
        """
        Initialize Gallabox client
        
        Args:
            api_key: Gallabox API key (defaults to env var)
            api_secret: Gallabox API secret (defaults to env var)
            workspace_id: Gallabox workspace ID (defaults to env var)
        """
        self.api_key = api_key or os.getenv("GALLABOX_API_KEY")
        self.api_secret = api_secret or os.getenv("GALLABOX_API_SECRET")
        self.workspace_id = workspace_id or os.getenv("GALLABOX_WORKSPACE_ID")
        self.base_url = "https://server.gallabox.com/devapi"
        
        if not all([self.api_key, self.api_secret, self.workspace_id]):
            raise ValueError("Missing Gallabox credentials. Check your .env file.")
    
    def _get_headers(self) -> Dict[str, str]:
        """Get authentication headers"""
        return {
            "apiKey": self.api_key,
            "apiSecret": self.api_secret,
            "Content-Type": "application/json"
        }
    
    def send_text_message(self, phone_number: str, message: str, recipient_name: Optional[str] = None) -> Dict[str, Any]:
        """
        Send a text message via WhatsApp
        
        Args:
            phone_number: Recipient phone number (with country code)
            message: Message text to send
            recipient_name: Optional recipient name
            
        Returns:
            API response dictionary
        """
        url = f"{self.base_url}/messages/whatsapp"
        
        payload = {
            "channelId": self.workspace_id,
            "channelType": "whatsapp",
            "recipient": {
                "name": recipient_name or phone_number,
                "phone": phone_number
            },
            "whatsapp": {
                "type": "text",
                "text": {
                    "body": message
                }
            }
        }
        
        try:
            response = requests.post(
                url,
                headers=self._get_headers(),
                json=payload,
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            error_msg = f"Error sending message: {e}"
            if hasattr(e, 'response') and e.response is not None:
                error_msg += f" | Status: {e.response.status_code} | Response: {e.response.text[:200]}"
            raise Exception(error_msg) from e
    
    def send_template_message(
        self, 
        phone_number: str, 
        template_name: str, 
        template_variables: Optional[Dict[str, str]] = None,
        recipient_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Send a template message (for starting new conversations)
        
        Args:
            phone_number: Recipient phone number
            template_name: Name of approved WhatsApp template
            template_variables: Template variable values
            recipient_name: Optional recipient name
            
        Returns:
            API response dictionary
        """
        url = f"{self.base_url}/messages/whatsapp"
        
        body_values = template_variables if template_variables else {}
        
        payload = {
            "channelId": self.workspace_id,
            "channelType": "whatsapp",
            "recipient": {
                "name": recipient_name or phone_number,
                "phone": phone_number
            },
            "whatsapp": {
                "type": "template",
                "template": {
                    "templateName": template_name,
                    "bodyValues": body_values
                }
            }
        }
        
        try:
            response = requests.post(
                url,
                headers=self._get_headers(),
                json=payload,
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            error_msg = f"Error sending template message: {e}"
            if hasattr(e, 'response') and e.response is not None:
                error_msg += f" | Status: {e.response.status_code} | Response: {e.response.text[:200]}"
            raise Exception(error_msg) from e
    
    def list_webhooks(self) -> Dict[str, Any]:
        """
        List all webhooks
        
        Returns:
            API response with webhooks list
        """
        url = f"{self.base_url}/webhooks"
        
        try:
            response = requests.get(url, headers=self._get_headers(), timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            error_msg = f"Error listing webhooks: {e}"
            if hasattr(e, 'response') and e.response is not None:
                error_msg += f" | Status: {e.response.status_code}"
            raise Exception(error_msg) from e
    
    def create_webhook(self, name: str, request_url: str, events: list) -> Dict[str, Any]:
        """
        Create a new webhook
        
        Args:
            name: Webhook name
            request_url: URL where webhooks will be sent
            events: List of event names
            
        Returns:
            API response
        """
        url = f"{self.base_url}/webhooks"
        
        payload = {
            "name": name,
            "requestUrl": request_url,
            "events": events,
            "enabled": True
        }
        
        try:
            response = requests.post(url, headers=self._get_headers(), json=payload, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            error_msg = f"Error creating webhook: {e}"
            if hasattr(e, 'response') and e.response is not None:
                error_msg += f" | Status: {e.response.status_code} | Response: {e.response.text[:200]}"
            raise Exception(error_msg) from e
    
    def delete_webhook(self, webhook_id: str) -> Dict[str, Any]:
        """
        Delete a webhook by ID
        
        Args:
            webhook_id: Webhook ID to delete
            
        Returns:
            API response
        """
        url = f"{self.base_url}/webhooks/{webhook_id}"
        
        try:
            response = requests.delete(url, headers=self._get_headers(), timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            error_msg = f"Error deleting webhook: {e}"
            if hasattr(e, 'response') and e.response is not None:
                error_msg += f" | Status: {e.response.status_code}"
            raise Exception(error_msg) from e

