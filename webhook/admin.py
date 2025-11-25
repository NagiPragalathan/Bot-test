"""
Django admin configuration for webhook app
"""

from django.contrib import admin
from .models import Property, Conversation, Cluster


@admin.register(Cluster)
class ClusterAdmin(admin.ModelAdmin):
    """Admin interface for Cluster model"""
    
    list_display = ('name', 'city', 'property_count', 'is_active', 'created_at')
    list_filter = ('is_active', 'city', 'created_at')
    search_fields = ('name', 'city', 'description')
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'city', 'description')
        }),
        ('Status', {
            'fields': ('is_active',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def property_count(self, obj):
        """Count of properties in this cluster"""
        return obj.properties.count()
    property_count.short_description = 'Properties'
    
    actions = ['mark_active', 'mark_inactive']
    
    def mark_active(self, request, queryset):
        """Mark selected clusters as active"""
        queryset.update(is_active=True)
        self.message_user(request, f"{queryset.count()} clusters marked as active.")
    mark_active.short_description = "Mark selected clusters as active"
    
    def mark_inactive(self, request, queryset):
        """Mark selected clusters as inactive"""
        queryset.update(is_active=False)
        self.message_user(request, f"{queryset.count()} clusters marked as inactive.")
    mark_inactive.short_description = "Mark selected clusters as inactive"


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    """Admin interface for Property model"""
    
    list_display = ('property_name', 'cluster', 'location', 'config', 'price', 'gender', 'available_beds', 'is_active', 'created_at')
    list_filter = ('cluster', 'config', 'gender', 'is_active', 'created_at')
    autocomplete_fields = ['cluster']
    search_fields = ('property_name', 'cluster__name', 'location', 'address')
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('property_name', 'cluster', 'location', 'address')
        }),
        ('Location', {
            'fields': ('latitude', 'longitude', 'gmap_link')
        }),
        ('Property Details', {
            'fields': ('config', 'price', 'gender', 'amenities')
        }),
        ('Availability', {
            'fields': ('is_active', 'available_beds')
        }),
        ('Media', {
            'fields': ('image_link',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def get_queryset(self, request):
        """Optimize queryset"""
        qs = super().get_queryset(request)
        return qs.select_related()
    
    actions = ['mark_active', 'mark_inactive']
    
    def mark_active(self, request, queryset):
        """Mark selected properties as active"""
        queryset.update(is_active=True)
        self.message_user(request, f"{queryset.count()} properties marked as active.")
    mark_active.short_description = "Mark selected properties as active"
    
    def mark_inactive(self, request, queryset):
        """Mark selected properties as inactive"""
        queryset.update(is_active=False)
        self.message_user(request, f"{queryset.count()} properties marked as inactive.")
    mark_inactive.short_description = "Mark selected properties as inactive"


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    """Admin interface for Conversation model"""
    
    list_display = ('user_phone', 'user_message_preview', 'assistant_message_preview', 'timestamp')
    list_filter = ('timestamp',)
    search_fields = ('user_phone', 'user_message', 'assistant_message')
    readonly_fields = ('timestamp',)
    
    def user_message_preview(self, obj):
        """Show preview of user message"""
        return obj.user_message[:50] + "..." if len(obj.user_message) > 50 else obj.user_message
    user_message_preview.short_description = 'User Message'
    
    def assistant_message_preview(self, obj):
        """Show preview of assistant message"""
        return obj.assistant_message[:50] + "..." if len(obj.assistant_message) > 50 else obj.assistant_message
    assistant_message_preview.short_description = 'Assistant Message'
    
    def has_add_permission(self, request):
        """Disable manual addition of conversations"""
        return False
    
    def has_change_permission(self, request, obj=None):
        """Disable editing of conversations"""
        return False

