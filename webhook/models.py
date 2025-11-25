"""
Django models for conversation memory
"""

from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator
import json


class Conversation(models.Model):
    """Stores conversation history per user"""
    
    user_phone = models.CharField(max_length=20, db_index=True)
    user_message = models.TextField()
    assistant_message = models.TextField()
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    metadata = models.JSONField(default=dict, blank=True, null=True)
    
    class Meta:
        db_table = 'conversations'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['user_phone', '-timestamp']),
        ]
    
    def __str__(self):
        return f"Conversation with {self.user_phone} at {self.timestamp}"


class ConversationMemory:
    """Django-based conversation memory manager"""
    
    def add_message(self, user_phone: str, user_message: str, assistant_message: str, metadata: dict = None):
        """
        Add a message exchange to memory
        
        Args:
            user_phone: User's phone number
            user_message: User's message
            assistant_message: Assistant's response
            metadata: Optional metadata dictionary
        """
        Conversation.objects.create(
            user_phone=user_phone,
            user_message=user_message,
            assistant_message=assistant_message,
            metadata=metadata or {}
        )
    
    def get_history(self, user_phone: str, limit: int = 10) -> list:
        """
        Get conversation history for a user
        
        Args:
            user_phone: User's phone number
            limit: Maximum number of messages to retrieve
            
        Returns:
            List of message dictionaries with 'user' and 'assistant' keys
        """
        conversations = Conversation.objects.filter(
            user_phone=user_phone
        ).order_by('timestamp')[:limit]
        
        return [
            {"user": conv.user_message, "assistant": conv.assistant_message}
            for conv in conversations
        ]
    
    def clear_history(self, user_phone: str):
        """
        Clear conversation history for a user
        
        Args:
            user_phone: User's phone number
        """
        Conversation.objects.filter(user_phone=user_phone).delete()
    
    def get_user_count(self) -> int:
        """Get total number of unique users"""
        return Conversation.objects.values('user_phone').distinct().count()
    
    def get_total_messages(self) -> int:
        """Get total number of messages stored"""
        return Conversation.objects.count()


class Cluster(models.Model):
    """Property Cluster/Area"""
    name = models.CharField(max_length=100, unique=True, help_text="Cluster name (e.g., Whitefield, ITPL)")
    description = models.TextField(blank=True, null=True, help_text="Optional description")
    city = models.CharField(max_length=100, blank=True, help_text="City name")
    is_active = models.BooleanField(default=True, help_text="Is this cluster active?")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'clusters'
        ordering = ['name']
    
    def __str__(self):
        return self.name


class Property(models.Model):
    """Truliv Property information"""
    
    CONFIG_CHOICES = [
        ('single', 'Single'),
        ('double', 'Double Sharing'),
        ('triple', 'Triple Sharing'),
        ('four', 'Four Sharing'),
        ('five', 'Five Sharing'),
    ]
    
    GENDER_CHOICES = [
        ('male', 'Male'),
        ('female', 'Female'),
        ('mixed', 'Mixed'),
    ]
    
    property_name = models.CharField(max_length=200, help_text="Property Name")
    cluster = models.ForeignKey(Cluster, on_delete=models.PROTECT, related_name='properties', help_text="Cluster/Area")
    location = models.CharField(max_length=200, help_text="Location description")
    address = models.TextField(help_text="Full address")
    latitude = models.DecimalField(max_digits=10, decimal_places=7, help_text="Latitude coordinate")
    longitude = models.DecimalField(max_digits=10, decimal_places=7, help_text="Longitude coordinate")
    config = models.CharField(max_length=20, choices=CONFIG_CHOICES, help_text="Room configuration")
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)], help_text="Price per month")
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default='mixed', help_text="Gender restriction")
    gmap_link = models.URLField(blank=True, null=True, help_text="Google Maps link")
    image_link = models.URLField(blank=True, null=True, help_text="Property image URL")
    is_active = models.BooleanField(default=True, help_text="Is this property currently available?")
    available_beds = models.IntegerField(default=0, validators=[MinValueValidator(0)], help_text="Number of beds available")
    amenities = models.JSONField(default=list, blank=True, help_text="List of amenities (e.g., ['Wi-Fi', 'Power Backup'])")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'properties'
        ordering = ['property_name', 'cluster', 'price']
        indexes = [
            models.Index(fields=['cluster', 'is_active']),
            models.Index(fields=['latitude', 'longitude']),
            models.Index(fields=['is_active', 'gender']),
        ]
    
    @property
    def cluster_name(self):
        """Return cluster name for backward compatibility"""
        return self.cluster.name if self.cluster else ''
    
    def __str__(self):
        return f"{self.property_name} - {self.config} ({self.cluster.name})"
    
    @property
    def coordinates(self):
        """Return coordinates as tuple for distance calculations"""
        return (float(self.latitude), float(self.longitude))

