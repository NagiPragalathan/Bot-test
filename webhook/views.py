"""
Django views for webhook handling and admin dashboard
"""

import json
import sys
import os
import django
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.paginator import Paginator
from django.db.models import Q
from dotenv import load_dotenv
import openpyxl
from openpyxl import load_workbook

# Ensure Django is set up
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'truliv_bot.settings')
django.setup()

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.core import WhatsAppChatbot
from .models import Property, Conversation, Cluster


# Initialize chatbot with persistent memory (singleton pattern with API key refresh)
_chatbot_instance = None
_cached_api_key = None

def get_chatbot(force_refresh: bool = False):
    """
    Get or create chatbot instance, reloading if API key changed
    
    Args:
        force_refresh: Force refresh even if API key hasn't changed
    """
    global _chatbot_instance, _cached_api_key
    
    # Reload environment variables to get latest API key
    load_dotenv(override=True)
    current_api_key = os.getenv("GROQ_API_KEY")
    
    if not current_api_key:
        raise ValueError("GROQ_API_KEY not found in .env file. Please check your configuration.")
    
    # Recreate instance if API key changed, doesn't exist, or force refresh
    if _chatbot_instance is None:
        print(f"🔄 Creating chatbot instance...")
        print(f"📋 API key from .env: {current_api_key[:30] if current_api_key else 'NOT FOUND'}...")
        _chatbot_instance = WhatsAppChatbot(use_persistent_memory=True)
        _cached_api_key = current_api_key
        print(f"✅ Chatbot instance created")
    elif force_refresh or _cached_api_key != current_api_key:
        if force_refresh:
            print(f"🔄 Force refreshing chatbot instance...")
        else:
            print(f"🔄 API key changed! Refreshing chatbot instance...")
            print(f"   Old key (first 30): {_cached_api_key[:30] if _cached_api_key else 'None'}...")
        print(f"   New key (first 30): {current_api_key[:30] if current_api_key else 'None'}...")
        _chatbot_instance.refresh_api_key()
        _cached_api_key = current_api_key
        print(f"✅ Chatbot instance refreshed")
    
    return _chatbot_instance


# ==================== Webhook Endpoints ====================

@csrf_exempt
@require_http_methods(["POST"])
def webhook(request):
    """
    Handle incoming webhook from Gallabox
    Processes WhatsApp messages and sends AI responses
    """
    try:
        data = json.loads(request.body)
        
        # Extract phone and message from Gallabox webhook payload
        sender_phone = None
        message_text = None
        
        # Priority 1: Check whatsapp object (most common Gallabox format)
        if 'whatsapp' in data:
            whatsapp_data = data['whatsapp']
            sender_phone = whatsapp_data.get('from')
            if 'text' in whatsapp_data:
                message_text = whatsapp_data['text'].get('body')
        
        # Priority 2: Direct message object
        if not sender_phone and 'message' in data:
            message_data = data['message']
            sender_phone = (message_data.get('whatsapp', {}).get('from') or
                          message_data.get('from', {}).get('phone') or 
                          message_data.get('from') or
                          message_data.get('sender'))
            message_text = (message_data.get('whatsapp', {}).get('text', {}).get('body') or
                          message_data.get('text', {}).get('body') or 
                          message_data.get('text') or
                          message_data.get('body') or
                          message_data.get('message'))
        
        # Priority 3: Direct fields in root
        if not sender_phone:
            sender_phone = (data.get('whatsapp', {}).get('from') or
                          data.get('from', {}).get('phone') or 
                          data.get('phone'))
        
        if not message_text:
            message_text = (data.get('whatsapp', {}).get('text', {}).get('body') or
                          data.get('text', {}).get('body') or 
                          data.get('text') or
                          data.get('body') or
                          data.get('message') or
                          data.get('content'))
        
        if sender_phone and message_text:
            # Normalize phone number for comparison (remove +, spaces, etc.)
            normalized_phone = sender_phone.replace('+', '').replace(' ', '').replace('-', '').strip()
            allowed_phone = "7401268091"
            normalized_allowed = allowed_phone.replace('+', '').replace(' ', '').replace('-', '').strip()
            
            # Check if phone number ends with allowed number (handles country codes)
            if not (normalized_phone.endswith(normalized_allowed) or normalized_phone == normalized_allowed):
                print(f"🚫 Message from unauthorized number: {sender_phone} (normalized: {normalized_phone}) - No response will be sent")
                # Return 200 to acknowledge webhook (prevents retries) but don't process or send any response
                return JsonResponse({
                    "status": "ignored",
                    "message": "Service not available for this number"
                }, status=200)
            
            print(f"📱 Received message from authorized number {sender_phone}: {message_text}")
            
            # Get chatbot instance and process message
            # This will automatically refresh if API key changed
            chatbot = get_chatbot()
            response = chatbot.respond_to_message(sender_phone, message_text)
            
            return JsonResponse({
                "status": "success",
                "message": "Response sent",
                "response_id": response.get('id') if response else None
            }, status=200)
        else:
            print(f"⚠️  Missing data - Phone: {sender_phone}, Message: {message_text}")
            return JsonResponse({
                "status": "error", 
                "message": "Missing phone or message",
                "received_keys": list(data.keys()) if data else []
            }, status=400)
            
    except json.JSONDecodeError:
        return JsonResponse({
            "status": "error",
            "message": "Invalid JSON payload"
        }, status=400)
    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        print(f"❌ Webhook error: {e}")
        print(f"   Traceback: {error_trace}")
        return JsonResponse({
            "status": "error",
            "message": str(e)
        }, status=500)

@require_http_methods(["GET"])
def health(request):
    """Health check endpoint"""
    return JsonResponse({"status": "healthy"}, status=200)

@require_http_methods(["GET"])
def stats(request):
    """Get conversation statistics"""
    try:
        from .models import ConversationMemory
        memory = ConversationMemory()
        return JsonResponse({
            "status": "success",
            "total_users": memory.get_user_count(),
            "total_messages": memory.get_total_messages()
        }, status=200)
    except Exception as e:
        return JsonResponse({
            "status": "error",
            "message": str(e)
        }, status=500)

@csrf_exempt
@require_http_methods(["POST"])
def refresh_api_key(request):
    """Force refresh the API key from .env file"""
    try:
        global _chatbot_instance, _cached_api_key
        _chatbot_instance = None
        _cached_api_key = None
        chatbot = get_chatbot(force_refresh=True)
        return JsonResponse({
            "status": "success",
            "message": "API key refreshed successfully"
        }, status=200)
    except Exception as e:
        return JsonResponse({
            "status": "error",
            "message": str(e)
        }, status=500)


# ==================== Admin Dashboard Views ====================

@staff_member_required
def dashboard(request):
    """Main dashboard view"""
    total_properties = Property.objects.filter(is_active=True).count()
    total_conversations = Conversation.objects.count()
    total_users = Conversation.objects.values('user_phone').distinct().count()
    recent_conversations = Conversation.objects.order_by('-timestamp')[:5]
    
    context = {
        'total_properties': total_properties,
        'total_conversations': total_conversations,
        'total_users': total_users,
        'recent_conversations': recent_conversations,
    }
    return render(request, 'webhook/dashboard.html', context)

@staff_member_required
def clusters_list(request):
    """List all clusters"""
    clusters = Cluster.objects.all().order_by('name')
    
    # Search
    search_query = request.GET.get('search', '')
    if search_query:
        clusters = clusters.filter(
            Q(name__icontains=search_query) |
            Q(city__icontains=search_query) |
            Q(description__icontains=search_query)
        )
    
    # Filter by active status
    active_filter = request.GET.get('active', '')
    if active_filter == 'true':
        clusters = clusters.filter(is_active=True)
    elif active_filter == 'false':
        clusters = clusters.filter(is_active=False)
    
    # Add property count
    for cluster in clusters:
        cluster.property_count = cluster.properties.count()
    
    context = {
        'clusters': clusters,
        'search_query': search_query,
        'active_filter': active_filter,
        'total_count': clusters.count(),
    }
    return render(request, 'webhook/clusters.html', context)

@staff_member_required
def add_cluster(request):
    """Add a new cluster"""
    if request.method == 'POST':
        try:
            name = request.POST.get('name', '').strip()
            city = request.POST.get('city', '').strip()
            description = request.POST.get('description', '').strip()
            is_active = request.POST.get('is_active') == 'on'
            
            if not name:
                messages.error(request, 'Cluster name is required.')
                return render(request, 'webhook/add_cluster.html')
            
            # Check if cluster already exists
            if Cluster.objects.filter(name__iexact=name).exists():
                messages.error(request, f'Cluster "{name}" already exists.')
                return render(request, 'webhook/add_cluster.html')
            
            cluster = Cluster.objects.create(
                name=name,
                city=city,
                description=description,
                is_active=is_active
            )
            
            messages.success(request, f'Cluster "{name}" created successfully!')
            return redirect('clusters')
            
        except Exception as e:
            messages.error(request, f'Error creating cluster: {str(e)}')
            import traceback
            traceback.print_exc()
    
    return render(request, 'webhook/add_cluster.html')

@staff_member_required
def properties_list(request):
    """List all properties with search and filter"""
    properties = Property.objects.select_related('cluster').all().order_by('-created_at')
    
    # Search
    search_query = request.GET.get('search', '')
    if search_query:
        properties = properties.filter(
            Q(property_name__icontains=search_query) |
            Q(cluster__name__icontains=search_query) |
            Q(location__icontains=search_query)
        )
    
    # Filter by active status
    active_filter = request.GET.get('active', '')
    if active_filter == 'true':
        properties = properties.filter(is_active=True)
    elif active_filter == 'false':
        properties = properties.filter(is_active=False)
    
    # Filter by cluster
    cluster_filter = request.GET.get('cluster', '')
    if cluster_filter:
        properties = properties.filter(cluster_id=cluster_filter)
    
    # Pagination
    paginator = Paginator(properties, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    clusters = Cluster.objects.filter(is_active=True).order_by('name')
    
    context = {
        'properties': page_obj,
        'search_query': search_query,
        'active_filter': active_filter,
        'cluster_filter': cluster_filter,
        'clusters': clusters,
        'total_count': properties.count(),
    }
    return render(request, 'webhook/properties.html', context)

@staff_member_required
def conversations_list(request):
    """List all conversations"""
    conversations = Conversation.objects.all().order_by('-timestamp')
    
    # Search
    search_query = request.GET.get('search', '')
    if search_query:
        conversations = conversations.filter(
            Q(user_phone__icontains=search_query) |
            Q(user_message__icontains=search_query) |
            Q(assistant_message__icontains=search_query)
        )
    
    # Pagination
    paginator = Paginator(conversations, 30)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'conversations': page_obj,
        'search_query': search_query,
        'total_count': conversations.count(),
    }
    return render(request, 'webhook/conversations.html', context)

@staff_member_required
def import_properties(request):
    """Import properties from Excel file"""
    if request.method == 'POST':
        if 'excel_file' not in request.FILES:
            messages.error(request, 'Please select an Excel file to upload.')
            return render(request, 'webhook/import_properties.html')
        
        excel_file = request.FILES['excel_file']
        
        try:
            # Load workbook
            workbook = load_workbook(excel_file)
            sheet = workbook.active
            
            # Get header row
            headers = [cell.value for cell in sheet[1]]
            
            # Expected columns
            expected_columns = ['Property', 'Config', 'Prices', 'Cluster', 'Location', 
                             'Property Name', 'Address', 'Lat', 'Long', 'Gmap Link', 'Image link']
            
            # Map headers to indices (improved matching)
            column_map = {}
            header_lower_map = {str(h).strip().lower(): i for i, h in enumerate(headers) if h}
            
            # More flexible column matching
            column_aliases = {
                'Property Name': ['property name', 'property', 'name', 'property_name'],
                'Cluster': ['cluster', 'area', 'region'],
                'Location': ['location', 'loc', 'city'],
                'Address': ['address', 'addr', 'full address'],
                'Lat': ['lat', 'latitude', 'lat.', 'lat '],
                'Long': ['long', 'longitude', 'lng', 'lon', 'long.', 'long '],
                'Config': ['config', 'configuration', 'room config', 'room type'],
                'Prices': ['prices', 'price', 'cost', 'rent', 'monthly price'],
                'Gmap Link': ['gmap link', 'gmap', 'google maps', 'maps link', 'map link'],
                'Image link': ['image link', 'image', 'image url', 'photo', 'picture'],
            }
            
            for expected_col, aliases in column_aliases.items():
                for alias in aliases:
                    if alias in header_lower_map:
                        column_map[expected_col] = header_lower_map[alias]
                        break
            
            # Debug: Print column mapping
            print(f"📊 Column mapping: {column_map}")
            print(f"📋 Headers found: {headers}")
            
            # Check if required columns exist
            required = ['Property Name', 'Cluster', 'Location', 'Address', 'Lat', 'Long', 'Config', 'Prices']
            missing = [col for col in required if col not in column_map]
            if missing:
                error_msg = f'Missing required columns: {", ".join(missing)}. Found columns: {", ".join([str(h) for h in headers if h])}'
                messages.error(request, error_msg)
                print(f"❌ {error_msg}")
                return render(request, 'webhook/import_properties.html')
            
            # Process rows
            imported = 0
            updated = 0
            errors = []
            
            for row_num, row in enumerate(sheet.iter_rows(min_row=2, values_only=False), start=2):
                try:
                    # Skip empty rows
                    if not any(cell.value for cell in row):
                        continue
                    
                    # Extract data with better error handling
                    try:
                        property_name = str(row[column_map['Property Name']].value or '').strip()
                        cluster_name = str(row[column_map['Cluster']].value or '').strip()
                        location = str(row[column_map['Location']].value or '').strip()
                        address = str(row[column_map['Address']].value or '').strip()
                        lat = row[column_map['Lat']].value
                        long = row[column_map['Long']].value
                        config = str(row[column_map['Config']].value or '').lower().strip()
                        price = row[column_map['Prices']].value
                        gmap_link = str(row[column_map['Gmap Link']].value or '').strip() if 'Gmap Link' in column_map else ''
                        image_link = str(row[column_map['Image link']].value or '').strip() if 'Image link' in column_map else ''
                    except (IndexError, KeyError) as e:
                        errors.append(f'Row {row_num}: Error accessing cell - {str(e)}')
                        continue
                    
                    # Validate required fields
                    if not all([property_name, cluster_name, location, address]):
                        errors.append(f'Row {row_num}: Missing required text fields (name, cluster, location, or address)')
                        continue
                    
                    # Get or create cluster
                    try:
                        cluster, _ = Cluster.objects.get_or_create(
                            name=cluster_name,
                            defaults={'is_active': True}
                        )
                    except Exception as e:
                        errors.append(f'Row {row_num}: Error creating cluster "{cluster_name}" - {str(e)}')
                        continue
                    
                    if lat is None or long is None:
                        errors.append(f'Row {row_num}: Missing coordinates (Lat/Long)')
                        continue
                    
                    if not config:
                        errors.append(f'Row {row_num}: Missing config')
                        continue
                    
                    if price is None:
                        errors.append(f'Row {row_num}: Missing price')
                        continue
                    
                    # Convert config to valid choice
                    config_map = {
                        'single': 'single',
                        'double': 'double',
                        'triple': 'triple',
                        'four': 'four',
                        'five': 'five',
                        'double sharing': 'double',
                        'triple sharing': 'triple',
                        'four sharing': 'four',
                        'five sharing': 'five',
                    }
                    config = config_map.get(config, 'double')
                    
                    # Convert price to float
                    try:
                        price = float(price)
                    except (ValueError, TypeError):
                        errors.append(f'Row {row_num}: Invalid price value')
                        continue
                    
                    # Convert lat/long to float
                    try:
                        lat = float(lat)
                        long = float(long)
                    except (ValueError, TypeError):
                        errors.append(f'Row {row_num}: Invalid coordinates')
                        continue
                    
                    # Create or update property
                    try:
                        property_obj, created = Property.objects.update_or_create(
                            property_name=property_name,
                            cluster=cluster,
                            config=config,
                            defaults={
                                'location': location,
                                'address': address,
                                'latitude': lat,
                                'longitude': long,
                                'price': price,
                                'gmap_link': gmap_link or '',
                                'image_link': image_link or '',
                                'is_active': True,
                            }
                        )
                        
                        if created:
                            imported += 1
                            print(f"✅ Row {row_num}: Created property '{property_name}'")
                        else:
                            updated += 1
                            print(f"🔄 Row {row_num}: Updated property '{property_name}'")
                    except Exception as e:
                        errors.append(f'Row {row_num}: Database error - {str(e)}')
                        import traceback
                        traceback.print_exc()
                        continue
                        
                except Exception as e:
                    errors.append(f'Row {row_num}: {str(e)}')
                    import traceback
                    traceback.print_exc()
                    continue
            
            # Show results
            if imported > 0 or updated > 0:
                messages.success(request, f'Successfully imported {imported} new properties and updated {updated} existing properties.')
            elif not errors:
                messages.info(request, 'No properties were imported. Please check your Excel file format.')
            if errors:
                error_details = '\n'.join(errors[:10])
                messages.warning(request, f'{len(errors)} errors occurred. First 10 errors:\n{error_details}')
                for error in errors:
                    print(f"❌ Import error: {error}")
        
        except Exception as e:
            messages.error(request, f'Error processing Excel file: {str(e)}')
            import traceback
            traceback.print_exc()
        
        return redirect('properties')
    
    return render(request, 'webhook/import_properties.html')

@staff_member_required
def add_property(request):
    """Add a new property manually"""
    if request.method == 'POST':
        try:
            # Extract form data
            property_name = request.POST.get('property_name', '').strip()
            cluster_id = request.POST.get('cluster', '').strip()
            location = request.POST.get('location', '').strip()
            address = request.POST.get('address', '').strip()
            lat = request.POST.get('latitude', '').strip()
            long = request.POST.get('longitude', '').strip()
            config = request.POST.get('config', 'double').strip()
            price = request.POST.get('price', '').strip()
            gender = request.POST.get('gender', 'mixed').strip()
            gmap_link = request.POST.get('gmap_link', '').strip()
            image_link = request.POST.get('image_link', '').strip()
            available_beds = request.POST.get('available_beds', '0').strip()
            is_active = request.POST.get('is_active') == 'on'
            
            # Validate required fields
            if not all([property_name, cluster_id, location, address, lat, long, config, price]):
                messages.error(request, 'Please fill in all required fields.')
                from .models import Cluster
                clusters = Cluster.objects.filter(is_active=True).order_by('name')
                return render(request, 'webhook/add_property.html', {'clusters': clusters})
            
            # Get cluster
            from .models import Cluster
            try:
                cluster = Cluster.objects.get(id=cluster_id)
            except Cluster.DoesNotExist:
                messages.error(request, 'Invalid cluster selected.')
                clusters = Cluster.objects.filter(is_active=True).order_by('name')
                return render(request, 'webhook/add_property.html', {'clusters': clusters})
            
            # Convert and validate
            try:
                lat = float(lat)
                long = float(long)
                price = float(price)
                available_beds = int(available_beds) if available_beds else 0
            except ValueError:
                messages.error(request, 'Invalid numeric values for coordinates, price, or beds.')
                clusters = Cluster.objects.filter(is_active=True).order_by('name')
                return render(request, 'webhook/add_property.html', {'clusters': clusters})
            
            # Create property
            property_obj = Property.objects.create(
                property_name=property_name,
                cluster=cluster,
                location=location,
                address=address,
                latitude=lat,
                longitude=long,
                config=config,
                price=price,
                gender=gender,
                gmap_link=gmap_link,
                image_link=image_link,
                available_beds=available_beds,
                is_active=is_active
            )
            
            messages.success(request, f'Property "{property_name}" created successfully!')
            return redirect('properties')
            
        except Exception as e:
            messages.error(request, f'Error creating property: {str(e)}')
            import traceback
            traceback.print_exc()
    
    from .models import Cluster
    clusters = Cluster.objects.filter(is_active=True).order_by('name')
    return render(request, 'webhook/add_property.html', {'clusters': clusters})
