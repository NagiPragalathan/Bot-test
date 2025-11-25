# Admin Dashboard Guide

## Accessing the Dashboard

1. **Start the Django server:**
   ```bash
   python manage.py runserver 0.0.0.0:80
   ```

2. **Access the dashboard:**
   - URL: `http://your-server-ip/`
   - You must be logged in as a staff user (admin)

3. **Login:**
   - If not logged in, you'll be redirected to Django admin login
   - Use your admin credentials
   - After login, you'll be redirected back to the dashboard

## Features

### 1. Dashboard (`/`)
- Overview statistics:
  - Total Active Properties
  - Total Conversations
  - Unique Users
- Recent conversations preview
- Quick action buttons

### 2. Properties (`/properties/`)
- View all properties in a table
- Search by name, cluster, or location
- Filter by active/inactive status
- Pagination for large datasets
- Quick edit link to Django admin

### 3. Import Properties (`/import-properties/`)
- Upload Excel file to bulk import properties
- Drag & drop or click to browse
- Supports `.xlsx` and `.xls` formats
- Real-time file validation
- Shows import results (success/errors)

### 4. Conversations (`/conversations/`)
- View all user conversations
- Search by phone, message, or response
- Pagination support
- Timestamp information

## Excel Import Format

### Required Columns:
- **Property Name** - Name of the property
- **Cluster** - Cluster/Area name
- **Location** - Location description
- **Address** - Full address
- **Lat** - Latitude (decimal, e.g., 12.9698)
- **Long** - Longitude (decimal, e.g., 77.7499)
- **Config** - Room configuration (Single, Double, Triple, Four, Five)
- **Prices** - Monthly price in ₹ (numeric)

### Optional Columns:
- **Gender** - Male, Female, or Mixed (defaults to Mixed)
- **Gmap Link** - Google Maps URL
- **Image link** - Property image URL

### Example Excel Format:

| Property Name | Cluster | Location | Address | Lat | Long | Config | Prices | Gmap Link | Image link |
|--------------|---------|----------|---------|-----|------|--------|--------|-----------|------------|
| Truliv Whitefield | Whitefield | Whitefield, Bangalore | 123 Main St | 12.9698 | 77.7499 | Double | 12000 | https://... | https://... |

### Notes:
- First row must contain column headers
- Column names are case-insensitive
- Empty rows are automatically skipped
- Duplicate properties (same name, cluster, config) will be updated instead of created

## Navigation

The sidebar provides quick access to:
- **Dashboard** - Main overview
- **Properties** - Manage properties
- **Import Excel** - Bulk import
- **Conversations** - View conversations
- **Django Admin** - Full Django admin panel

## Authentication

- Only staff users can access the dashboard
- Login is required for all pages
- Uses Django's built-in authentication system

## Troubleshooting

### Can't access dashboard
- Make sure you're logged in as a staff user
- Check if user has `is_staff=True` in Django admin

### Excel import fails
- Verify column names match required format
- Check that Lat/Long are valid decimal numbers
- Ensure Config values are valid (Single, Double, Triple, etc.)
- Check browser console for detailed error messages

### Properties not showing
- Verify properties are marked as "Active"
- Check search/filter settings
- Ensure properties exist in database

## Design Features

- **Modern UI** - Clean, professional design
- **Responsive** - Works on desktop and mobile
- **Fast** - Optimized queries with pagination
- **User-friendly** - Intuitive navigation and clear feedback

