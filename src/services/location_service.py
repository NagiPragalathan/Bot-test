"""
Location service for finding nearest properties
Uses free Nominatim API for geocoding and geopy for distance calculation
"""

import time
from typing import Dict, List, Optional, Tuple
from geopy.distance import geodesic
from geopy.geocoders import Nominatim


class LocationService:
    """Service for geocoding and finding nearest locations"""
    
    def __init__(self):
        self.geocoder = Nominatim(user_agent="truliv_bot")
        self.last_request_time = 0
        self.min_request_interval = 1.0  # Nominatim rate limit: 1 req/sec
    
    def _rate_limit(self):
        """Ensure we respect Nominatim's rate limit"""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        if time_since_last < self.min_request_interval:
            time.sleep(self.min_request_interval - time_since_last)
        self.last_request_time = time.time()
    
    def geocode_location(self, location_text: str) -> Optional[Dict]:
        """
        Convert location text to coordinates
        
        Args:
            location_text: User input like "Whitefield, Bangalore" or "ITPL, Bangalore"
            
        Returns:
            Dict with 'latitude', 'longitude', 'address' or None if not found
        """
        try:
            self._rate_limit()
            # Add India bias for better results
            location = self.geocoder.geocode(f"{location_text}, India", country_codes="in")
            
            if location:
                return {
                    'latitude': location.latitude,
                    'longitude': location.longitude,
                    'address': location.address,
                    'raw': location.raw
                }
            return None
        except Exception as e:
            print(f"Error geocoding location '{location_text}': {e}")
            return None
    
    def calculate_distance(self, coord1: Tuple[float, float], 
                          coord2: Tuple[float, float]) -> Dict:
        """
        Calculate distance between two coordinates
        
        Args:
            coord1: (latitude, longitude) of first point
            coord2: (latitude, longitude) of second point
            
        Returns:
            Dict with 'distance_km', 'distance_m', 'distance_miles'
        """
        distance = geodesic(coord1, coord2)
        return {
            'distance_km': round(distance.kilometers, 2),
            'distance_m': round(distance.meters, 0),
            'distance_miles': round(distance.miles, 2)
        }
    
    def format_distance_for_whatsapp(self, distance_km: float) -> str:
        """Format distance in WhatsApp-friendly format"""
        if distance_km < 1:
            return f"{int(distance_km * 1000)}m"
        else:
            return f"{distance_km:.1f}km"
    
    def _format_gender(self, gender: str) -> str:
        """Format gender for display: mixed -> Coliving, male -> Men's, female -> Women's"""
        if not gender:
            return "Coliving"
        gender_lower = gender.lower()
        if gender_lower == 'mixed':
            return "Coliving"
        elif gender_lower == 'male':
            return "Men's"
        elif gender_lower == 'female':
            return "Women's"
        else:
            return gender.title()


class PropertyLocationService:
    """Service for finding properties based on location using Django models"""
    
    def __init__(self):
        self.location_service = LocationService()
    
    def find_properties_by_location_name(self, location_name: str) -> List[Dict]:
        """
        Find properties that match a location name (exact match in location field only)
        
        Args:
            location_name: Location name to search for
            
        Returns:
            List of property dictionaries where location field matches
        """
        try:
            from webhook.models import Property
            from django.db import models as db_models
            
            # Only search in the location field for exact matches
            # This prevents "Perambur" from matching "Mambalam" or other similar names
            # Use case-insensitive contains but filter results to ensure actual match
            location_lower = location_name.lower().strip()
            properties = Property.objects.filter(
                is_active=True,
                location__icontains=location_name
            ).select_related('cluster')
            
            # Filter to ensure the location actually matches (not just substring)
            # For example, "perambur" should not match "mambalam"
            filtered_properties = []
            for prop in properties:
                prop_location = prop.location.lower().strip() if prop.location else ""
                if not prop_location:
                    continue
                    
                # Check if location field contains the search term as a word or exact match
                if prop_location == location_lower:
                    # Exact match
                    filtered_properties.append(prop)
                elif location_lower in prop_location:
                    # Check if it's a word boundary match to prevent false positives
                    # For example, "perambur" should not match "mambalam"
                    # Use word boundaries: check if search term appears as a complete word
                    import re
                    # Check if search term appears as a word (surrounded by word boundaries or start/end)
                    word_boundary_pattern = r'\b' + re.escape(location_lower) + r'\b'
                    if re.search(word_boundary_pattern, prop_location):
                        filtered_properties.append(prop)
                    # Also check if search term is at the start or end of location
                    elif prop_location.startswith(location_lower) or prop_location.endswith(location_lower):
                        filtered_properties.append(prop)
                elif prop_location in location_lower:
                    # Property location is contained in search term (e.g., search "Perambur Chennai" matches "Perambur")
                    filtered_properties.append(prop)
            
            return [self._property_to_dict(prop) for prop in filtered_properties]
        except Exception as e:
            print(f"Error finding properties by location: {e}")
            return []
    
    def find_nearest_properties(self, user_location: str, 
                               max_distance_km: float = 10.0,
                               max_results: int = 5,
                               budget: Optional[float] = None,
                               gender: Optional[str] = None,
                               config: Optional[str] = None) -> List[Dict]:
        """
        Find nearest properties to user's location
        
        Args:
            user_location: User's location text (e.g., "Whitefield, Bangalore")
            max_distance_km: Maximum distance in km (default 10km)
            max_results: Maximum number of results to return
            budget: Optional budget filter
            gender: Optional gender filter
            config: Optional room configuration filter
            
        Returns:
            List of properties sorted by distance, with distance info added
        """
        try:
            from webhook.models import Property
            
            # Geocode user location
            user_coords = self.location_service.geocode_location(user_location)
            if not user_coords:
                return []
            
            user_lat = user_coords['latitude']
            user_lon = user_coords['longitude']
            
            # Get all active properties with cluster relationship
            query = Property.objects.filter(is_active=True).select_related('cluster')
            
            # Apply filters
            if budget:
                query = query.filter(price__lte=budget)
            if gender:
                # For women's queries, include both female and mixed
                # For men's queries, include both male and mixed
                gender_lower = gender.lower() if gender else ''
                if gender_lower in ['female', 'women', 'girls']:
                    query = query.filter(gender__in=['female', 'mixed'])
                elif gender_lower in ['male', 'men', 'boys']:
                    query = query.filter(gender__in=['male', 'mixed'])
                else:
                    query = query.filter(gender__in=[gender_lower, 'mixed'])
            if config:
                query = query.filter(config=config)
            
            properties = list(query)
            
            # Calculate distances for all properties
            properties_with_distance = []
            for prop in properties:
                prop_coords = prop.coordinates
                distance_info = self.location_service.calculate_distance(
                    (user_lat, user_lon),
                    prop_coords
                )
                
                # Only include properties within max distance
                if distance_info['distance_km'] <= max_distance_km:
                    prop_dict = self._property_to_dict(prop)
                    prop_dict.update({
                        'distance_km': distance_info['distance_km'],
                        'distance_m': distance_info['distance_m'],
                        'user_location': user_coords['address'],
                        'user_coordinates': (user_lat, user_lon)
                    })
                    properties_with_distance.append(prop_dict)
            
            # Sort by distance and return top results
            properties_with_distance.sort(key=lambda x: x['distance_km'])
            return properties_with_distance[:max_results]
            
        except Exception as e:
            print(f"Error finding nearest properties: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def get_all_locations(self) -> List[str]:
        """
        Get all unique locations/clusters where properties exist
        
        Returns:
            List of location names
        """
        try:
            from webhook.models import Property
            
            from webhook.models import Cluster
            
            # Get all unique cluster names from active properties
            cluster_ids = Property.objects.filter(
                is_active=True
            ).values_list('cluster_id', flat=True).distinct()
            
            clusters = Cluster.objects.filter(id__in=cluster_ids, is_active=True).values_list('name', flat=True)
            
            return sorted(list(clusters))
        except Exception as e:
            print(f"Error getting all locations: {e}")
            return []
    
    def get_all_properties(self, budget: Optional[float] = None,
                          gender: Optional[str] = None,
                          config: Optional[str] = None) -> List[Dict]:
        """
        Get all active properties with optional filters
        
        Args:
            budget: Optional budget filter
            gender: Optional gender filter
            config: Optional room configuration filter
            
        Returns:
            List of all matching properties
        """
        try:
            from webhook.models import Property
            
            query = Property.objects.filter(is_active=True).select_related('cluster')
            
            if budget:
                query = query.filter(price__lte=budget)
            if gender:
                # For women's queries, include both female and mixed
                # For men's queries, include both male and mixed
                gender_lower = gender.lower() if gender else ''
                if gender_lower in ['female', 'women', 'girls']:
                    query = query.filter(gender__in=['female', 'mixed'])
                elif gender_lower in ['male', 'men', 'boys']:
                    query = query.filter(gender__in=['male', 'mixed'])
                else:
                    query = query.filter(gender__in=[gender_lower, 'mixed'])
            if config:
                query = query.filter(config=config)
            
            properties = query.order_by('property_name', 'cluster__name', 'price')
            return [self._property_to_dict(prop) for prop in properties]
            
        except Exception as e:
            print(f"Error getting all properties: {e}")
            return []
    
    def _format_gender(self, gender: str) -> str:
        """Format gender for display: mixed -> Coliving, male -> Men's, female -> Women's"""
        if not gender:
            return "Coliving"
        gender_lower = gender.lower()
        if gender_lower == 'mixed':
            return "Coliving"
        elif gender_lower == 'male':
            return "Men's"
        elif gender_lower == 'female':
            return "Women's"
        else:
            return gender.title()
    
    def _property_to_dict(self, prop) -> Dict:
        """Convert Property model instance to dictionary"""
        # Get cluster name (handle both ForeignKey and string for backward compatibility)
        cluster_name = prop.cluster.name if hasattr(prop.cluster, 'name') else str(prop.cluster)
        
        return {
            'id': prop.id,
            'property_name': prop.property_name,
            'cluster': cluster_name,  # Return cluster name as string
            'cluster_id': prop.cluster.id if hasattr(prop.cluster, 'id') else None,
            'location': prop.location,
            'address': prop.address,
            'latitude': float(prop.latitude),
            'longitude': float(prop.longitude),
            'config': prop.config,
            'config_display': prop.get_config_display(),
            'price': float(prop.price),
            'gender': prop.gender,
            'gender_display': prop.get_gender_display(),  # Keep original for compatibility
            'gender_formatted': self._format_gender(prop.gender),  # Add formatted version
            'gmap_link': prop.gmap_link or '',
            'image_link': prop.image_link or '',
            'available_beds': prop.available_beds,
            'amenities': prop.amenities if prop.amenities else [],
            'is_active': prop.is_active
        }

