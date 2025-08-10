# hubspot.py

import json
import secrets
import base64
import hashlib
from datetime import datetime, timedelta
from fastapi import Request, HTTPException
from fastapi.responses import HTMLResponse
import httpx
import asyncio
from integrations.integration_item import IntegrationItem
from redis_client import add_key_value_redis, get_value_redis, delete_key_redis
import os
import dotenv

dotenv.load_dotenv()

# HubSpot OAuth Configuration
CLIENT_ID = os.getenv("HUBSPOT_CLIENT_ID")
CLIENT_SECRET = os.getenv("HUBSPOT_CLIENT_SECRET")  # Replace with your HubSpot client secret
REDIRECT_URI = os.getenv("HUBSPOT_REDIRECT_URI")
AUTHORIZATION_URL = 'https://app.hubspot.com/oauth/authorize'
TOKEN_URL = 'https://api.hubapi.com/oauth/v1/token'
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
API_BASE_URL = 'https://api.hubapi.com'

# Define scopes - essential scopes for HubSpot integration
SCOPES = [
    'crm.objects.companies.read',
    'crm.objects.contacts.read',
    'crm.objects.deals.read',
    'crm.objects.owners.read',
    'forms',
    'oauth'
]

def get_authorization_url(state):
    """Generate the HubSpot OAuth authorization URL with PKCE."""
    scopes = ' '.join(SCOPES)
    install_url = f"{AUTHORIZATION_URL}?client_id={CLIENT_ID}&redirect_uri={REDIRECT_URI}&scope={scopes}&state={state}"
    return install_url

async def authorize_hubspot(user_id, org_id):
    """Initiate the HubSpot OAuth flow."""
    state_data = {
        'state': secrets.token_urlsafe(32),
        'user_id': user_id,
        'org_id': org_id
    }
    encoded_state = base64.urlsafe_b64encode(json.dumps(state_data).encode('utf-8')).decode('utf-8')
    
    # Generate PKCE code verifier and challenge
    code_verifier = secrets.token_urlsafe(32)
    m = hashlib.sha256()
    m.update(code_verifier.encode('utf-8'))
    code_challenge = base64.urlsafe_b64encode(m.digest()).decode('utf-8').replace('=', '')
    
    # Store state and code_verifier in Redis
    await asyncio.gather(
        add_key_value_redis(f'hubspot_state:{org_id}:{user_id}', json.dumps(state_data), expire=600),
        add_key_value_redis(f'hubspot_verifier:{org_id}:{user_id}', code_verifier, expire=600),
    )
    
    # Generate the authorization URL
    auth_url = f"{get_authorization_url(encoded_state)}&code_challenge={code_challenge}&code_challenge_method=S256"
    return auth_url

async def exchange_code_for_token(code: str, redirect_uri: str = None, refresh_token: str = None):
    """Exchange authorization code for access token or refresh token."""
    data = {
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
    }
    
    if refresh_token:
        data.update({
            'grant_type': 'refresh_token',
            'refresh_token': refresh_token
        })
    else:
        data.update({
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': redirect_uri or REDIRECT_URI
        })
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            TOKEN_URL,
            data=data,
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        )
        
        if response.status_code != 200:
            error_detail = response.json().get('message', 'Failed to authenticate with HubSpot')
            raise HTTPException(status_code=400, detail=error_detail)
        
        return response.json()

async def oauth2callback_hubspot(request: Request):
    """Handle the OAuth callback from HubSpot."""
    if request.query_params.get('error'):
        error_msg = request.query_params.get('error_description') or request.query_params.get('error')
        raise HTTPException(status_code=400, detail=error_msg)
    
    code = request.query_params.get('code')
    encoded_state = request.query_params.get('state')
    
    if not code or not encoded_state:
        raise HTTPException(status_code=400, detail='Missing required parameters')
    
    try:
        state_data = json.loads(base64.urlsafe_b64decode(encoded_state).decode('utf-8'))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f'Invalid state parameter: {str(e)}')
    
    original_state = state_data.get('state')
    user_id = state_data.get('user_id')
    org_id = state_data.get('org_id')
    
    if not all([original_state, user_id, org_id]):
        raise HTTPException(status_code=400, detail='Invalid state data')
    
    # Get saved state and code verifier
    saved_state, code_verifier = await asyncio.gather(
        get_value_redis(f'hubspot_state:{org_id}:{user_id}'),
        get_value_redis(f'hubspot_verifier:{org_id}:{user_id}'),
    )
    
    # Verify state
    if not saved_state or original_state != json.loads(saved_state).get('state'):
        raise HTTPException(status_code=400, detail='State does not match')
    
    try:
        # Exchange authorization code for tokens
        credentials = await exchange_code_for_token(
            code=code,
            redirect_uri=request.url_for('oauth2callback_hubspot_integration')._url
        )
        
        # Store the refresh token with a longer expiration
        refresh_token = credentials.get('refresh_token')
        if refresh_token:
            await add_key_value_redis(
                f'hubspot_refresh_token:{org_id}:{user_id}',
                refresh_token,
                expire=60 * 60 * 24 * 30  # 30 days
            )
        
        # Store credentials in Redis (short-lived)
        await add_key_value_redis(
            f'hubspot_credentials:{org_id}:{user_id}',
            json.dumps(credentials),
            expire=credentials.get('expires_in', 3600) - 60  # 1 min before expiry
        )
        
        # Clean up
        await asyncio.gather(
            delete_key_redis(f'hubspot_state:{org_id}:{user_id}'),
            delete_key_redis(f'hubspot_verifier:{org_id}:{user_id}'),
        )
        
        # Return HTML to close the popup window
        close_window_script = """
        <html>
            <head>
                <title>Authentication Successful</title>
                <style>
                    body { font-family: Arial, sans-serif; text-align: center; padding: 50px; }
                    .success { color: #2e7d32; }
                </style>
            </head>
            <body>
                <h1 class="success">Authentication Successful!</h1>
                <p>You can now close this window and return to the application.</p>
                <script>
                    window.close();
                </script>
            </body>
        </html>
        """
        return HTMLResponse(content=close_window_script)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f'Authentication failed: {str(e)}')

async def refresh_access_token(user_id: str, org_id: str):
    """Refresh an expired access token using the refresh token."""
    refresh_token = await get_value_redis(f'hubspot_refresh_token:{org_id}:{user_id}')
    if not refresh_token:
        raise HTTPException(status_code=400, detail='No refresh token found')
    
    try:
        credentials = await exchange_code_for_token(refresh_token=refresh_token.decode('utf-8'))
        
        # Store the new refresh token if provided
        new_refresh_token = credentials.get('refresh_token')
        if new_refresh_token:
            await add_key_value_redis(
                f'hubspot_refresh_token:{org_id}:{user_id}',
                new_refresh_token,
                expire=60 * 60 * 24 * 30  # 30 days
            )
        
        # Store the new access token
        await add_key_value_redis(
            f'hubspot_credentials:{org_id}:{user_id}',
            json.dumps(credentials),
            expire=credentials.get('expires_in', 3600) - 60  # 1 min before expiry
        )
        
        return credentials
    except Exception as e:
        raise HTTPException(status_code=401, detail=f'Failed to refresh token: {str(e)}')

async def get_hubspot_credentials(user_id: str, org_id: str):
    """Retrieve valid HubSpot credentials, refreshing if necessary."""
    # First try to get existing credentials
    credentials_data = await get_value_redis(f'hubspot_credentials:{org_id}:{user_id}')
    
    if credentials_data:
        try:
            credentials = json.loads(credentials_data)
            # Check if token is expired or about to expire (within 60 seconds)
            expires_at = credentials.get('expires_at', 0)
            if expires_at > int(datetime.now().timestamp()) + 60:
                return credentials
        except (json.JSONDecodeError, KeyError):
            pass
    
    # If we get here, the token is either expired or invalid, so try to refresh it
    try:
        return await refresh_access_token(user_id, org_id)
    except Exception as e:
        # If refresh fails, clear the credentials and re-raise
        await delete_key_redis(f'hubspot_credentials:{org_id}:{user_id}')
        raise HTTPException(
            status_code=401,
            detail='Session expired. Please re-authenticate with HubSpot.'
        )

async def create_integration_item_metadata_object(response_json):
    """Create a standardized integration item from HubSpot API response."""
    try:
        data = json.loads(response_json) if isinstance(response_json, str) else response_json
        
        # Extract relevant information based on the object type
        item_id = data.get('id', '')
        name = data.get('properties', {}).get('name', data.get('properties', {}).get('dealname', 'Unnamed Item'))
        
        return {
            'id': item_id,
            'name': name,
            'metadata': data
        }
    except Exception as e:
        print(f"Error creating integration item: {str(e)}")
        return None

async def get_hubspot_items(credentials: dict):
    """Retrieve items from HubSpot API with proper error handling and token refresh."""
    access_token = credentials.get('access_token')
    if not access_token:
        raise HTTPException(status_code=400, detail='No access token provided')
    
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }
    
    async def fetch_with_retry(url: str, params: dict = None):
        """Helper function to fetch data with retry on token expiration."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url, headers=headers, params=params)
                
                # If unauthorized, try to refresh the token once
                if response.status_code == 401:
                    raise HTTPException(status_code=401, detail='Token expired')
                    
                response.raise_for_status()
                return response.json()
                
        except httpx.HTTPStatusError as e:
            error_detail = f"HubSpot API error: {e.response.text}"
            raise HTTPException(status_code=e.response.status_code, detail=error_detail)
    
    try:
        # Fetch contacts as an example - you can add more object types as needed
        contacts_url = f"{API_BASE_URL}/crm/v3/objects/contacts"
        contacts_data = await fetch_with_retry(contacts_url, {'limit': 100})
        
        # Convert to IntegrationItem objects
        items = []
        for contact in contacts_data.get('results', []):
            item_data = await create_integration_item_metadata_object(contact)
            if item_data:
                items.append(IntegrationItem(
                    id=item_data['id'],
                    name=item_data['name'],
                    metadata=item_data['metadata']
                ))
        
        # Add pagination handling if needed
        while 'paging' in contacts_data and 'next' in contacts_data['paging']:
            next_page_url = contacts_data['paging']['next']['link']
            contacts_data = await fetch_with_retry(next_page_url)
            
            for contact in contacts_data.get('results', []):
                item_data = await create_integration_item_metadata_object(contact)
                if item_data:
                    items.append(IntegrationItem(
                        id=item_data['id'],
                        name=item_data['name'],
                        metadata=item_data['metadata']
                    ))
        
        return items
        
    except HTTPException as e:
        # Re-raise HTTP exceptions
        raise e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch HubSpot data: {str(e)}")

# Alias for backward compatibility
get_items_hubspot = get_hubspot_items