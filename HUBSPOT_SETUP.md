# HubSpot Integration Setup Guide

This guide will walk you through setting up the HubSpot OAuth 2.0 integration for the VectorShift technical assessment.

## Prerequisites

1. Python 3.8+
2. Node.js 16+ and npm/yarn
3. Redis server
4. HubSpot Developer Account (https://developers.hubspot.com/)

## Backend Setup

1. **Install Python Dependencies**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. **Set Up HubSpot Developer App**
   - Go to [HubSpot Developer Portal](https://developers.hubspot.com/)
   - Create a new app
   - In the app settings, configure the following:
     - Redirect URIs: `http://localhost:8000/integrations/hubspot/oauth2callback`
     - Scopes: `contacts`, `content`, `content` (or as needed)
   - Note down your Client ID and Client Secret

3. **Configure Environment Variables**
   Create a `.env` file in the backend directory with:
   ```
   HUBSPOT_CLIENT_ID=your_client_id
   HUBSPOT_CLIENT_SECRET=your_client_secret
   HUBSPOT_REDIRECT_URI=http://localhost:8000/integrations/hubspot/oauth2callback
   REDIS_URL=redis://localhost:6379/0
   ```

4. **Update HubSpot Configuration**
   Open `backend/integrations/hubspot.py` and ensure the following constants are set:
   ```python
   HUBSPOT_CLIENT_ID = os.getenv("HUBSPOT_CLIENT_ID")
   HUBSPOT_CLIENT_SECRET = os.getenv("HUBSPOT_CLIENT_SECRET")
   HUBSPOT_REDIRECT_URI = os.getenv("HUBSPOT_REDIRECT_URI")
   REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
   ```

## Frontend Setup

1. **Install Dependencies**
   ```bash
   cd frontend
   npm install
   # or
   yarn install
   ```

2. **Configure Frontend**
   The frontend is already configured to work with the backend. Ensure the following in `frontend/src/integrations/hubspot.js`:
   - The API endpoints point to your backend (default: `http://localhost:8000`)
   - The OAuth flow is properly set up

## Running the Application

1. **Start Redis Server**
   ```bash
   # On Linux/macOS
   redis-server
   
   # On Windows
   # Use the Redis Windows Service or run:
   redis-server
   ```

2. **Start Backend Server**
   ```bash
   cd backend
   uvicorn main:app --reload
   ```

3. **Start Frontend Development Server**
   ```bash
   cd frontend
   npm start
   # or
   yarn start
   ```

4. **Access the Application**
   - Open http://localhost:3000 in your browser
   - Select "HubSpot" from the integration type dropdown
   - Click "Connect to HubSpot"
   - Follow the OAuth flow to authorize the application

## Testing the Integration

1. After connecting, you should see a success message
2. The integration will automatically fetch your HubSpot contacts
3. You can test different API endpoints by modifying the `get_items_hubspot` function in `backend/integrations/hubspot.py`

## Troubleshooting

1. **OAuth Errors**
   - Ensure redirect URIs match exactly in HubSpot Developer Portal and your code
   - Check that your client ID and secret are correct
   - Verify that the required scopes are enabled in your HubSpot app

2. **Connection Issues**
   - Make sure Redis is running
   - Check that both frontend and backend servers are running
   - Look for error messages in the browser console and backend logs

3. **Token Refresh**
   - The integration automatically handles token refresh
   - If you encounter token issues, try disconnecting and reconnecting the integration

## Extending the Integration

To fetch additional data from HubSpot:

1. Add new API endpoints in `backend/integrations/hubspot.py`
2. Update the frontend component to display the new data
3. Add new scopes to your HubSpot app if needed

## Security Considerations

- Never commit your client secret or access tokens to version control
- Use environment variables for sensitive configuration
- Implement proper error handling and logging
- Regularly rotate your client secrets in production
