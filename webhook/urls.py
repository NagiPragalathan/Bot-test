"""
URL configuration for webhook app
"""

from django.urls import path
from . import views

urlpatterns = [
    # Webhook endpoints
    path('webhook', views.webhook, name='webhook'),
    path('health', views.health, name='health'),
    path('stats', views.stats, name='stats'),
    path('refresh-api-key', views.refresh_api_key, name='refresh_api_key'),
    
    # Admin dashboard
    path('', views.dashboard, name='dashboard'),  # Root URL goes to dashboard
    path('dashboard/', views.dashboard, name='dashboard'),
    path('clusters/', views.clusters_list, name='clusters'),
    path('clusters/add/', views.add_cluster, name='add_cluster'),
    path('properties/', views.properties_list, name='properties'),
    path('properties/add/', views.add_property, name='add_property'),
    path('conversations/', views.conversations_list, name='conversations'),
    path('import-properties/', views.import_properties, name='import_properties'),
]

