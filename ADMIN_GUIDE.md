# Django Admin Dashboard Guide

## Accessing the Admin Dashboard

1. **Start the Django server:**
   ```bash
   python manage.py runserver 0.0.0.0:80
   ```

2. **Access the admin panel:**
   - URL: `http://your-server-ip/admin/`
   - Username: `admin`
   - Password: You'll need to set this (see below)

3. **Set admin password (if not set):**
   ```bash
   python manage.py changepassword admin
   ```

## Adding Properties

### Step 1: Navigate to Properties
- Go to `http://your-server-ip/admin/`
- Click on **Properties** under the **WEBHOOK** section

### Step 2: Add New Property
- Click **"Add Property"** button (top right)
- Fill in the required fields:

#### Required Fields:
- **Property Name**: e.g., "Truliv Whitefield"
- **Cluster**: e.g., "Whitefield", "ITPL", "Electronic City"
- **Location**: e.g., "Whitefield, Bangalore"
- **Address**: Full address of the property
- **Latitude**: Decimal coordinate (e.g., 12.9698)
- **Longitude**: Decimal coordinate (e.g., 77.7499)
- **Config**: Room configuration (Single, Double Sharing, etc.)
- **Price**: Monthly rent in ₹
- **Gender**: Male, Female, or Mixed

#### Optional Fields:
- **Google Maps Link**: Direct link to property location
- **Image Link**: URL to property image
- **Available Beds**: Number of beds currently available
- **Amenities**: JSON array, e.g., `["Wi-Fi", "Power Backup", "Security", "Gym"]`
- **Is Active**: Check this to make property visible to bot

### Step 3: Finding Coordinates (Lat/Long)

#### Method 1: Google Maps
1. Go to [Google Maps](https://www.google.com/maps)
2. Search for your property address
3. Right-click on the location marker
4. Click on the coordinates (e.g., "12.9698, 77.7499")
5. Copy the latitude and longitude

#### Method 2: Using Admin Interface
- You can also add the Google Maps link first
- Extract coordinates from the URL or use a geocoding tool

### Step 4: Save Property
- Click **"Save"** or **"Save and add another"**

## Bulk Import (CSV/Excel)

For bulk importing properties, you can:

1. **Export existing data:**
   - Go to Properties list
   - Select properties
   - Use "Export" action (if available)

2. **Import via Django shell:**
   ```python
   python manage.py shell
   ```
   ```python
   from webhook.models import Property
   import csv
   
   with open('properties.csv', 'r') as f:
       reader = csv.DictReader(f)
       for row in reader:
           Property.objects.create(
               property_name=row['Property Name'],
               cluster=row['Cluster'],
               location=row['Location'],
               address=row['Address'],
               latitude=row['Lat'],
               longitude=row['Long'],
               config=row['Config'].lower(),
               price=row['Prices'],
               gender=row.get('Gender', 'mixed').lower(),
               gmap_link=row.get('Gmap Link', ''),
               image_link=row.get('Image link', ''),
               is_active=True
           )
   ```

## Viewing Conversations

- Go to **Conversations** in admin panel
- View all user conversations with the bot
- Conversations are read-only (for data integrity)

## Property Management Tips

### Activating/Deactivating Properties
- Use bulk actions: Select multiple properties → Choose "Mark as active/inactive"
- Or edit individual property and toggle "Is Active"

### Updating Availability
- Regularly update "Available Beds" field
- Bot uses this for FOMO messaging ("Only X beds left")

### Location Accuracy
- Ensure coordinates are accurate for distance calculations
- Test with location service before marking as active

## Testing Location Search

After adding properties, test the location search:

```python
python manage.py shell
```

```python
from src.services.location_service import PropertyLocationService

service = PropertyLocationService()

# Test finding properties near a location
properties = service.find_nearest_properties(
    user_location="Whitefield, Bangalore",
    max_distance_km=10.0
)

for prop in properties:
    print(f"{prop['property_name']} - {prop['distance_km']}km away")
```

## Troubleshooting

### Properties not showing in bot
- Check "Is Active" is checked
- Verify coordinates are correct
- Check if location name matches cluster/location fields

### Distance calculations wrong
- Verify latitude/longitude are correct (not swapped)
- Ensure coordinates are in decimal format
- Test with Google Maps to confirm location

### Admin login issues
- Reset password: `python manage.py changepassword admin`
- Create new superuser: `python manage.py createsuperuser`

## Security Notes

- Change default admin password immediately
- Use strong passwords
- Consider restricting admin access by IP in production
- Enable HTTPS for admin panel in production

