"""
LangChain tools for property search and listing
These tools are registered with the LLM agent so it can decide when to use them
"""

from langchain_core.tools import tool
from typing import Optional, List, Dict
import re


def _extract_price_from_text(text: str) -> Optional[float]:
    """Extract price from text like '10k', '15000', '20k', '₹15000'"""
    import re
    # Remove currency symbols and spaces
    text = text.replace('₹', '').replace('Rs', '').replace('rs', '').replace(',', '').strip()
    
    # Match numbers with optional 'k' suffix
    match = re.search(r'(\d+(?:\.\d+)?)\s*k?', text, re.IGNORECASE)
    if match:
        value = float(match.group(1))
        if 'k' in text.lower():
            value *= 1000
        return value
    return None


def _format_gender_display(gender: str) -> str:
    """
    Format gender for display in property listings
    
    Args:
        gender: Gender value ('mixed', 'male', 'female')
    
    Returns:
        Formatted gender string
    """
    gender_lower = gender.lower() if gender else ''
    if gender_lower == 'mixed':
        return "Coliving"
    elif gender_lower == 'male':
        return "Men's"
    elif gender_lower == 'female':
        return "Women's"
    else:
        return gender.title() if gender else "Mixed"


def _format_property_for_display(prop_dict: Dict, requested_gender: Optional[str] = None) -> str:
    """
    Format a single property for display with proper gender labeling
    
    Args:
        prop_dict: Property dictionary
        requested_gender: The gender the user requested (to add note if showing mixed to gender-specific query)
    
    Returns:
        Formatted property string
    """
    gender_display = _format_gender_display(prop_dict.get('gender', 'mixed'))
    
    # Add note if showing mixed property to gender-specific query
    gender_note = ""
    if requested_gender and requested_gender.lower() in ['female', 'women', 'girls']:
        if prop_dict.get('gender', '').lower() == 'mixed':
            gender_note = " (Note: This is a coliving/mixed PG)"
    elif requested_gender and requested_gender.lower() in ['male', 'men', 'boys']:
        if prop_dict.get('gender', '').lower() == 'mixed':
            gender_note = " (Note: This is a coliving/mixed PG)"
    
    return f"   Config: {prop_dict.get('config_display', 'N/A')} | {gender_display}{gender_note}"


@tool
def search_properties_by_price_range(
    min_price: float,
    max_price: float,
    location: Optional[str] = None,
    cluster: Optional[str] = None,
    config: Optional[str] = None,
    gender: Optional[str] = None
) -> str:
    """
    Search for properties within a price range.
    
    Args:
        min_price: Minimum price (e.g., 10000)
        max_price: Maximum price (e.g., 50000)
        location: Optional location filter (e.g., "Whitefield")
        cluster: Optional cluster name filter (e.g., "ITPL")
        config: Optional room configuration (single, double, triple, four, five)
        gender: Optional gender filter (male, female, mixed)
    
    Returns:
        Formatted string with property details
    """
    try:
        from src.services.location_service import PropertyLocationService
        from webhook.models import Property
        from django.db.models import Q
        
        service = PropertyLocationService()
        
        # Build query
        query = Property.objects.filter(
            is_active=True,
            price__gte=min_price,
            price__lte=max_price
        ).select_related('cluster')
        
        if location:
            query = query.filter(
                Q(location__icontains=location) |
                Q(address__icontains=location) |
                Q(property_name__icontains=location)
            )
        
        if cluster:
            query = query.filter(cluster__name__icontains=cluster)
        
        if config:
            query = query.filter(config=config.lower())
        
        if gender:
            # For women's queries, include both female and mixed
            # For men's queries, include both male and mixed
            # For mixed queries, show all
            gender_lower = gender.lower()
            if gender_lower in ['female', 'women', 'girls']:
                query = query.filter(gender__in=['female', 'mixed'])
            elif gender_lower in ['male', 'men', 'boys']:
                query = query.filter(gender__in=['male', 'mixed'])
            else:
                query = query.filter(gender__in=[gender_lower, 'mixed'])
        
        properties = list(query.order_by('price')[:20])  # Limit to 20
        
        if not properties:
            # If location provided but no properties, try to find nearby
            if location:
                print(f"🔍 No properties found for exact location '{location}', searching nearby...")
                try:
                    # Try geocoding and finding nearby properties
                    user_coords = service.location_service.geocode_location(location)
                    if user_coords:
                        nearby_properties = service.find_nearest_properties(
                            user_location=location,
                            max_distance_km=20.0,
                            max_results=10,
                            budget=max_price,
                            gender=gender,
                            config=config
                        )
                        
                        if nearby_properties:
                            # Return JSON format for LLM to format
                            import json
                            properties_data = []
                            for prop in nearby_properties:
                                properties_data.append({
                                    'property_name': prop['property_name'],
                                    'cluster': prop['cluster'],
                                    'location': prop['location'],
                                    'price': int(prop['price']),
                                    'config': prop['config_display'],
                                    'gender': _format_gender_display(prop.get('gender', 'mixed')),
                                    'distance_km': round(prop.get('distance_km', 0), 1) if 'distance_km' in prop else None,
                                    'is_mixed': prop.get('gender', '').lower() == 'mixed',
                                    'requested_gender': gender
                                })
                            
                            return json.dumps({
                                'type': 'price_range_nearby',
                                'min_price': int(min_price),
                                'max_price': int(max_price),
                                'location': location,
                                'properties': properties_data
                            })
                except Exception as e:
                    print(f"⚠️  Error finding nearby properties: {e}")
            
            # Get clusters that actually have active properties
            try:
                from webhook.models import Property, Cluster
                import json
                clusters_with_properties = Cluster.objects.filter(
                    is_active=True,
                    properties__is_active=True
                ).distinct().values_list('name', flat=True)[:10]
                
                if clusters_with_properties:
                    return json.dumps({
                        'type': 'no_properties_price_range',
                        'min_price': int(min_price),
                        'max_price': int(max_price),
                        'nearby_clusters': list(clusters_with_properties)
                    })
                else:
                    return json.dumps({
                        'type': 'no_properties_price_range',
                        'min_price': int(min_price),
                        'max_price': int(max_price),
                        'nearby_clusters': []
                    })
            except Exception as e:
                import json
                return json.dumps({
                    'type': 'no_properties_price_range',
                    'min_price': int(min_price),
                    'max_price': int(max_price),
                    'nearby_clusters': []
                })
        
        # Return JSON format for LLM to format
        import json
        properties_data = []
        for prop in properties:
            prop_dict = service._property_to_dict(prop)
            properties_data.append({
                'property_name': prop_dict['property_name'],
                'cluster': prop_dict['cluster'],
                'location': prop_dict['location'],
                'price': int(prop_dict['price']),
                'config': prop_dict['config_display'],
                'gender': _format_gender_display(prop_dict.get('gender', 'mixed')),
                'is_mixed': prop_dict.get('gender', '').lower() == 'mixed',
                'requested_gender': gender,
                'available_beds': prop_dict.get('available_beds', 0)
            })
        
        return json.dumps({
            'type': 'price_range_results',
            'min_price': int(min_price),
            'max_price': int(max_price),
            'properties': properties_data
        })
        
    except Exception as e:
        return f"Error searching properties: {str(e)}"


@tool
def search_properties_by_price(
    price: float,
    location: Optional[str] = None,
    cluster: Optional[str] = None,
    config: Optional[str] = None,
    gender: Optional[str] = None
) -> str:
    """
    Search for properties at a specific price or below.
    
    Args:
        price: Maximum price (e.g., 10000)
        location: Optional location filter
        cluster: Optional cluster name filter
        config: Optional room configuration
        gender: Optional gender filter
    
    Returns:
        Formatted string with property details
    """
    try:
        from src.services.location_service import PropertyLocationService
        from webhook.models import Property
        from django.db.models import Q
        
        # Ensure price is a float (handle string conversion from LLM)
        if isinstance(price, str):
            try:
                price = float(price)
            except (ValueError, TypeError):
                price = 100000.0
        
        service = PropertyLocationService()
        
        query = Property.objects.filter(
            is_active=True,
            price__lte=float(price)
        ).select_related('cluster')
        
        if location:
            query = query.filter(
                Q(location__icontains=location) |
                Q(address__icontains=location) |
                Q(property_name__icontains=location)
            )
        
        if cluster:
            query = query.filter(cluster__name__icontains=cluster)
        
        if config:
            query = query.filter(config=config.lower())
        
        if gender:
            # For women's queries, include both female and mixed
            # For men's queries, include both male and mixed
            # For mixed queries, show all
            gender_lower = gender.lower()
            if gender_lower in ['female', 'women', 'girls']:
                query = query.filter(gender__in=['female', 'mixed'])
            elif gender_lower in ['male', 'men', 'boys']:
                query = query.filter(gender__in=['male', 'mixed'])
            else:
                query = query.filter(gender__in=[gender_lower, 'mixed'])
        
        properties = list(query.order_by('price')[:20])
        
        if not properties:
            # If location provided but no properties, try to find nearby
            if location:
                print(f"🔍 No properties found for exact location '{location}', searching nearby...")
                try:
                    # Try geocoding and finding nearby properties
                    user_coords = service.location_service.geocode_location(location)
                    if user_coords:
                        nearby_properties = service.find_nearest_properties(
                            user_location=location,
                            max_distance_km=20.0,
                            max_results=10,
                            budget=price,
                            gender=gender,
                            config=config
                        )
                        
                        if nearby_properties:
                            # Return JSON format for LLM to format
                            import json
                            properties_data = []
                            for prop in nearby_properties:
                                properties_data.append({
                                    'property_name': prop['property_name'],
                                    'cluster': prop['cluster'],
                                    'location': prop['location'],
                                    'price': int(prop['price']),
                                    'config': prop['config_display'],
                                    'gender': _format_gender_display(prop.get('gender', 'mixed')),
                                    'distance_km': round(prop.get('distance_km', 0), 1) if 'distance_km' in prop else None,
                                    'is_mixed': prop.get('gender', '').lower() == 'mixed',
                                    'requested_gender': gender
                                })
                            
                            return json.dumps({
                                'type': 'price_nearby',
                                'max_price': int(price),
                                'location': location,
                                'properties': properties_data
                            })
                except Exception as e:
                    print(f"⚠️  Error finding nearby properties: {e}")
            
            # Get clusters that actually have active properties
            try:
                from webhook.models import Property, Cluster
                import json
                clusters_with_properties = Cluster.objects.filter(
                    is_active=True,
                    properties__is_active=True
                ).distinct().values_list('name', flat=True)[:10]
                
                if clusters_with_properties:
                    return json.dumps({
                        'type': 'no_properties_price',
                        'max_price': int(price),
                        'nearby_clusters': list(clusters_with_properties)
                    })
                else:
                    return json.dumps({
                        'type': 'no_properties_price',
                        'max_price': int(price),
                        'nearby_clusters': []
                    })
            except Exception as e:
                import json
                return json.dumps({
                    'type': 'no_properties_price',
                    'max_price': int(price),
                    'nearby_clusters': []
                })
        
        # Return JSON format for LLM to format
        import json
        properties_data = []
        for prop in properties:
            prop_dict = service._property_to_dict(prop)
            properties_data.append({
                'property_name': prop_dict['property_name'],
                'cluster': prop_dict['cluster'],
                'location': prop_dict['location'],
                'price': int(prop_dict['price']),
                'config': prop_dict['config_display'],
                'gender': _format_gender_display(prop_dict.get('gender', 'mixed')),
                'is_mixed': prop_dict.get('gender', '').lower() == 'mixed',
                'requested_gender': gender
            })
        
        return json.dumps({
            'type': 'price_results',
            'max_price': int(price),
            'properties': properties_data
        })
        
    except Exception as e:
        return f"Error searching properties: {str(e)}"


@tool
def search_properties_by_location(
    location: str,
    max_distance_km: float = 10.0,
    budget: Optional[float] = None,
    config: Optional[str] = None,
    gender: Optional[str] = None
) -> str:
    """
    Search for properties near a specific location.
    
    Use this tool when users ask about properties in a location, area, or place name.
    
    Args:
        location: The location name (e.g., "Whitefield", "ITPL", "Avadi", "Porur", "Mambalam")
        max_distance_km: Maximum distance in kilometers (default: 10.0, must be a number)
        budget: Optional maximum budget in rupees (must be a number if provided)
        config: Optional room configuration: "single", "double", "triple", "four", or "five"
        gender: Optional gender filter: "male", "female", or "mixed"
    
    Returns:
        JSON string with property details or nearby location suggestions
    """
    try:
        from src.services.location_service import PropertyLocationService
        
        # Ensure max_distance_km is a float (handle string conversion from LLM)
        if isinstance(max_distance_km, str):
            try:
                max_distance_km = float(max_distance_km)
            except (ValueError, TypeError):
                max_distance_km = 10.0
        
        # Ensure budget is a float if provided
        if budget is not None and isinstance(budget, str):
            try:
                budget = float(budget)
            except (ValueError, TypeError):
                budget = None
        
        service = PropertyLocationService()
        
        # First try exact match by location name
        # The find_properties_by_location_name function now only searches in location field
        # and filters to ensure actual matches (not just substring matches)
        exact_properties = service.find_properties_by_location_name(location_name=location)
        
        if exact_properties:
            # Found exact match - return structured JSON data for LLM to format
            import json
            properties_data = []
            for prop in exact_properties[:10]:
                properties_data.append({
                    'property_name': prop['property_name'],
                    'cluster': prop['cluster'],
                    'location': prop['location'],
                    'price': int(prop['price']),
                    'config': prop['config_display'],
                    'gender': _format_gender_display(prop.get('gender', 'mixed')),
                    'is_mixed': prop.get('gender', '').lower() == 'mixed',
                    'requested_gender': gender
                })
            
            return json.dumps({
                'type': 'exact_match',
                'location': location,
                'properties': properties_data
            })
        
        # No exact match, try nearby properties
        properties = service.find_nearest_properties(
            user_location=location,
            max_distance_km=float(max_distance_km),
            max_results=10,
            budget=float(budget) if budget is not None else None,
            gender=gender,
            config=config
        )
        
        if not properties:
                # Try to find nearby properties using geocoding - THIS IS THE PRIMARY FALLBACK
                print(f"🔍 No exact match for '{location}', searching for nearby properties...")
                user_coords = None  # Initialize for later use in cluster finding
                try:
                    # Geocode the user's location
                    user_coords = service.location_service.geocode_location(location)
                    if user_coords:
                        # Find nearest properties (within 30km for better coverage)
                        nearby_properties = service.find_nearest_properties(
                            user_location=location,
                            max_distance_km=30.0,  # Increased range to find nearby properties
                            max_results=15,  # Show more nearby options
                            budget=budget,
                            gender=gender,
                            config=config
                        )
                        
                        if nearby_properties:
                            # Return structured JSON data for LLM to format
                            import json
                            properties_data = []
                            for prop in nearby_properties:
                                properties_data.append({
                                    'property_name': prop['property_name'],
                                    'cluster': prop['cluster'],
                                    'location': prop['location'],
                                    'price': int(prop['price']),
                                    'config': prop['config_display'],
                                    'gender': _format_gender_display(prop.get('gender', 'mixed')),
                                    'distance_km': round(prop.get('distance_km', 0), 1),
                                    'is_mixed': prop.get('gender', '').lower() == 'mixed',
                                    'requested_gender': gender
                                })
                            
                            print(f"✅ Found {len(nearby_properties)} nearby properties")
                            return json.dumps({
                                'type': 'nearby_properties',
                                'location': location,
                                'properties': properties_data
                            })
                        else:
                            print(f"⚠️  No nearby properties found within 30km of '{location}'")
                    else:
                        print(f"⚠️  Could not geocode location '{location}'")
                except Exception as e:
                    print(f"⚠️  Error finding nearby properties: {e}")
                    import traceback
                    traceback.print_exc()
                
                # If still no properties (no nearby found), find nearby clusters based on user location
                try:
                    from webhook.models import Property, Cluster
                    from geopy.distance import geodesic
                    
                    # Reuse geocoded coordinates if available from above, otherwise geocode now
                    if not user_coords:
                        try:
                            user_coords = service.location_service.geocode_location(location)
                        except:
                            pass
                    
                    if user_coords:
                        user_lat = user_coords['latitude']
                        user_lon = user_coords['longitude']
                        
                        # Get all clusters with properties and their coordinates
                        clusters_with_properties = Cluster.objects.filter(
                            is_active=True,
                            properties__is_active=True
                        ).distinct()
                        
                        nearby_clusters = []
                        for cluster in clusters_with_properties:
                            # Get first property in cluster to get coordinates
                            first_property = cluster.properties.filter(is_active=True).first()
                            if first_property:
                                cluster_coords = (float(first_property.latitude), float(first_property.longitude))
                                distance = geodesic((user_lat, user_lon), cluster_coords).kilometers
                                
                                # Add all clusters with their distances (no distance filter)
                                nearby_clusters.append({
                                    'name': cluster.name,
                                    'distance': distance
                                })
                        
                        # Sort by distance (nearest first)
                        nearby_clusters.sort(key=lambda x: x['distance'])
                        
                        if nearby_clusters:
                            # Return structured JSON data for LLM to format
                            import json
                            cluster_names = [c['name'] for c in nearby_clusters[:4]]
                            return json.dumps({
                                'type': 'no_properties_nearby_clusters',
                                'location': location,
                                'nearby_clusters': cluster_names
                            })
                        else:
                            # No clusters found
                            import json
                            return json.dumps({
                                'type': 'no_properties',
                                'location': location,
                                'nearby_clusters': []
                            })
                    else:
                        # Could not geocode
                        import json
                        return json.dumps({
                            'type': 'no_properties',
                            'location': location,
                            'nearby_clusters': []
                        })
                except Exception as e:
                    print(f"⚠️  Error finding nearby clusters: {e}")
                    import traceback
                    traceback.print_exc()
                    import json
                    return json.dumps({
                        'type': 'no_properties',
                        'location': location,
                        'nearby_clusters': []
                    })
        
        # Properties found nearby (not exact match) - return structured JSON data
        import json
        properties_data = []
        for prop in properties:
            properties_data.append({
                'property_name': prop['property_name'],
                'cluster': prop['cluster'],
                'location': prop['location'],
                'price': int(prop['price']),
                'config': prop['config_display'],
                'gender': _format_gender_display(prop.get('gender', 'mixed')),
                'distance_km': round(prop.get('distance_km', 0), 1) if 'distance_km' in prop else None,
                'is_mixed': prop.get('gender', '').lower() == 'mixed',
                'requested_gender': gender
            })
        
        return json.dumps({
            'type': 'nearby_properties',
            'location': location,
            'properties': properties_data
        })
        
    except Exception as e:
        return f"Error searching properties: {str(e)}"


@tool
def search_properties_by_cluster(
    cluster: str,
    budget: Optional[float] = None,
    config: Optional[str] = None,
    gender: Optional[str] = None
) -> str:
    """
    Search for properties in a specific cluster.
    
    Args:
        cluster: Cluster name (e.g., "Whitefield", "ITPL")
        budget: Optional maximum budget
        config: Optional room configuration
        gender: Optional gender filter
    
    Returns:
        Formatted string with property details
    """
    try:
        from src.services.location_service import PropertyLocationService
        from webhook.models import Property
        
        service = PropertyLocationService()
        
        # Ensure budget is a float if provided
        if budget is not None and isinstance(budget, str):
            try:
                budget = float(budget)
            except (ValueError, TypeError):
                budget = None
        
        query = Property.objects.filter(
            is_active=True,
            cluster__name__icontains=cluster
        ).select_related('cluster')
        
        if budget:
            query = query.filter(price__lte=float(budget))
        
        if config:
            query = query.filter(config=config.lower())
        
        if gender:
            # For women's queries, include both female and mixed
            # For men's queries, include both male and mixed
            # For mixed queries, show all
            gender_lower = gender.lower()
            if gender_lower in ['female', 'women', 'girls']:
                query = query.filter(gender__in=['female', 'mixed'])
            elif gender_lower in ['male', 'men', 'boys']:
                query = query.filter(gender__in=['male', 'mixed'])
            else:
                query = query.filter(gender__in=[gender_lower, 'mixed'])
        
        properties = list(query.order_by('price')[:20])
        
        if not properties:
            # Get clusters that actually have active properties (excluding the searched cluster)
            try:
                from webhook.models import Property, Cluster
                import json
                clusters_with_properties = Cluster.objects.filter(
                    is_active=True,
                    properties__is_active=True
                ).exclude(name__icontains=cluster).distinct().values_list('name', flat=True)[:10]
                
                if clusters_with_properties:
                    return json.dumps({
                        'type': 'no_properties_cluster',
                        'cluster': cluster,
                        'nearby_clusters': list(clusters_with_properties)
                    })
                else:
                    return json.dumps({
                        'type': 'no_properties_cluster',
                        'cluster': cluster,
                        'nearby_clusters': []
                    })
            except Exception as e:
                import json
                return json.dumps({
                    'type': 'no_properties_cluster',
                    'cluster': cluster,
                    'nearby_clusters': []
                })
        
        # Return JSON format for LLM to format
        import json
        properties_data = []
        for prop in properties:
            prop_dict = service._property_to_dict(prop)
            properties_data.append({
                'property_name': prop_dict['property_name'],
                'cluster': prop_dict['cluster'],
                'location': prop_dict['location'],
                'price': int(prop_dict['price']),
                'config': prop_dict['config_display'],
                'gender': _format_gender_display(prop_dict.get('gender', 'mixed')),
                'is_mixed': prop_dict.get('gender', '').lower() == 'mixed',
                'requested_gender': gender,
                'available_beds': prop_dict.get('available_beds', 0)
            })
        
        return json.dumps({
            'type': 'cluster_results',
            'cluster': cluster,
            'properties': properties_data
        })
        
    except Exception as e:
        return f"Error searching properties: {str(e)}"


@tool
def search_properties_by_name(
    property_name: str,
    exact_match: bool = False
) -> str:
    """
    Search for properties by name.
    
    Args:
        property_name: Property name to search for
        exact_match: If True, search for exact match; if False, partial match
    
    Returns:
        Formatted string with property details
    """
    try:
        from src.services.location_service import PropertyLocationService
        from webhook.models import Property
        
        service = PropertyLocationService()
        
        if exact_match:
            query = Property.objects.filter(
                is_active=True,
                property_name__iexact=property_name
            )
        else:
            query = Property.objects.filter(
                is_active=True,
                property_name__icontains=property_name
            )
        
        properties = list(query.select_related('cluster')[:10])
        
        if not properties:
            # Get clusters that actually have active properties
            try:
                from webhook.models import Property, Cluster
                import json
                clusters_with_properties = Cluster.objects.filter(
                    is_active=True,
                    properties__is_active=True
                ).distinct().values_list('name', flat=True)[:10]
                
                if clusters_with_properties:
                    return json.dumps({
                        'type': 'no_properties_name',
                        'property_name': property_name,
                        'nearby_clusters': list(clusters_with_properties)
                    })
                else:
                    return json.dumps({
                        'type': 'no_properties_name',
                        'property_name': property_name,
                        'nearby_clusters': []
                    })
            except Exception as e:
                import json
                return json.dumps({
                    'type': 'no_properties_name',
                    'property_name': property_name,
                    'nearby_clusters': []
                })
        
        # Return JSON format for LLM to format
        import json
        properties_data = []
        for prop in properties:
            prop_dict = service._property_to_dict(prop)
            properties_data.append({
                'property_name': prop_dict['property_name'],
                'cluster': prop_dict['cluster'],
                'location': prop_dict['location'],
                'address': prop_dict.get('address', ''),
                'price': int(prop_dict['price']),
                'config': prop_dict['config_display'],
                'gender': _format_gender_display(prop_dict.get('gender', 'mixed')),
                'available_beds': prop_dict.get('available_beds', 0)
            })
        
        return json.dumps({
            'type': 'name_results',
            'property_name': property_name,
            'properties': properties_data
        })
        
    except Exception as e:
        return f"Error searching properties: {str(e)}"


@tool
def list_all_properties(
    limit: int = 50,
    budget: Optional[float] = None,
    config: Optional[str] = None,
    gender: Optional[str] = None,
    cluster: Optional[str] = None
) -> str:
    """
    List all available properties with optional filters.
    Use this when user asks for "all properties", "list everything", "show all", etc.
    
    Args:
        limit: Maximum number of properties to return (default 50, max 100)
        budget: Optional maximum budget filter
        config: Optional room configuration filter
        gender: Optional gender filter
        cluster: Optional cluster filter
    
    Returns:
        Formatted string with all property details
    """
    try:
        # Ensure Django is set up
        import django
        from django.conf import settings
        if not settings.configured:
            import os
            os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'truliv_bot.settings')
            django.setup()
        
        from src.services.location_service import PropertyLocationService
        from webhook.models import Property
        
        # Ensure limit is an int (handle string conversion from LLM)
        if isinstance(limit, str):
            try:
                limit = int(limit)
            except (ValueError, TypeError):
                limit = 30
        
        # Ensure budget is a float if provided
        if budget is not None and isinstance(budget, str):
            try:
                budget = float(budget)
            except (ValueError, TypeError):
                budget = None
        
        print(f"🔍 list_all_properties called with limit={limit}, budget={budget}, config={config}, gender={gender}, cluster={cluster}")
        
        service = PropertyLocationService()
        
        # Limit to prevent context overflow (reduce default for faster response)
        limit = min(int(limit) if limit else 30, 50)  # Default to 30, max 50 for faster response
        
        query = Property.objects.filter(is_active=True).select_related('cluster')
        
        if budget:
            query = query.filter(price__lte=float(budget))
        
        if config:
            query = query.filter(config=config.lower())
        
        if gender:
            # For women's queries, include both female and mixed
            # For men's queries, include both male and mixed
            # For mixed queries, show all
            gender_lower = gender.lower()
            if gender_lower in ['female', 'women', 'girls']:
                query = query.filter(gender__in=['female', 'mixed'])
            elif gender_lower in ['male', 'men', 'boys']:
                query = query.filter(gender__in=['male', 'mixed'])
            else:
                query = query.filter(gender__in=[gender_lower, 'mixed'])
        
        if cluster:
            query = query.filter(cluster__name__icontains=cluster)
        
        print(f"🔍 Querying database for properties...")
        properties = list(query.order_by('cluster__name', 'property_name', 'price')[:limit])
        print(f"🔍 Found {len(properties)} properties")
        
        if not properties:
            # Get clusters that actually have active properties
            try:
                from webhook.models import Property, Cluster
                clusters_with_properties = Cluster.objects.filter(
                    is_active=True,
                    properties__is_active=True
                ).distinct().values_list('name', flat=True)[:10]
                
                if clusters_with_properties:
                    clusters_list = ", ".join(clusters_with_properties)
                    return f"No properties found matching your criteria.\n\nBut we have properties in these locations:\n{clusters_list}\n\nWould you like me to show you properties from any of these locations? Or I can list all properties we have."
                else:
                    return "No properties found matching your criteria. Would you like me to list all available properties?"
            except Exception as e:
                return "No properties found matching your criteria. Would you like me to list all available properties?"
        
        # Group by cluster for better organization
        clusters_dict = {}
        for prop in properties:
            try:
                prop_dict = service._property_to_dict(prop)
                cluster_name = prop_dict['cluster']
                if cluster_name not in clusters_dict:
                    clusters_dict[cluster_name] = []
                clusters_dict[cluster_name].append(prop_dict)
            except Exception as e:
                print(f"⚠️  Error converting property {prop.id}: {e}")
                continue
        
        result_parts = [f"We are offering {len(properties)} properties in the following clusters:\n"]
        
        for cluster_name, cluster_props in clusters_dict.items():
            result_parts.append(f"\n*{cluster_name}* ({len(cluster_props)} properties):")
            for i, prop in enumerate(cluster_props, 1):
                gender_display = _format_gender_display(prop.get('gender', 'mixed'))
                location_info = f"Location: {prop.get('location', 'N/A')}"
                address_info = f"Address: {prop.get('address', 'N/A')}"
                result_parts.append(
                    f"  {i}. {prop['property_name']} - ₹{int(prop['price']):,}/month"
                    f" ({prop['config_display']}, {gender_display})"
                    f"\n     {location_info}"
                    f"\n     {address_info}"
                    f"\n     Do you want to know more about this property? Or wanna book it? Let me know for further process."
                )
        
        result = "\n".join(result_parts)
        print(f"🔍 Result length: {len(result)} characters")
        return result
        
    except Exception as e:
        error_msg = f"Error listing properties: {str(e)}"
        print(f"❌ {error_msg}")
        import traceback
        traceback.print_exc()
        return error_msg


@tool
def get_available_clusters() -> str:
    """
    Get list of all available clusters/locations where properties exist.
    Use this when user asks "what locations do you have", "show me all areas", "list all places", "list all locations", etc.
    
    Returns:
        Formatted string with all cluster names
    """
    try:
        # Ensure Django is set up
        import django
        from django.conf import settings
        if not settings.configured:
            import os
            os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'truliv_bot.settings')
            django.setup()
        
        from src.services.location_service import PropertyLocationService
        
        print(f"🔍 get_available_clusters called")
        service = PropertyLocationService()
        clusters = service.get_all_locations()
        
        if not clusters:
            return "No clusters available."
        
        result = f"Available locations/clusters ({len(clusters)}):\n" + "\n".join([f"• {cluster}" for cluster in clusters])
        print(f"✅ Found {len(clusters)} clusters")
        return result
        
    except Exception as e:
        error_msg = f"Error getting clusters: {str(e)}"
        print(f"❌ {error_msg}")
        import traceback
        traceback.print_exc()
        return error_msg


def get_all_property_tools() -> List:
    """
    Get all property search tools for registration with LLM agent
    
    Returns:
        List of LangChain tools
    """
    return [
        search_properties_by_price_range,
        search_properties_by_price,
        search_properties_by_location,
        search_properties_by_cluster,
        search_properties_by_name,
        list_all_properties,
        get_available_clusters,
    ]

