// hubspot.js

import { useState, useEffect } from 'react';
import {
    Box,
    Button,
    CircularProgress,
    Typography,
    Alert,
    AlertTitle,
    Link,
    Divider
} from '@mui/material';
import { Link as RouterLink } from 'react-router-dom';
import axios from 'axios';

export const HubSpotIntegration = ({ user, org, integrationParams, setIntegrationParams }) => {
    const [isConnected, setIsConnected] = useState(false);
    const [isConnecting, setIsConnecting] = useState(false);
    const [error, setError] = useState(null);
    const [connectionStatus, setConnectionStatus] = useState('disconnected');

    // Check connection status when component mounts or user/org changes
    useEffect(() => {
        const checkConnection = async () => {
            try {
                const response = await axios.get(
                    'http://localhost:8000/integrations/hubspot/check-connection', 
                    { params: { user_id: user, org_id: org } }
                );
                
                if (response.data.connected) {
                    setIsConnected(true);
                    setConnectionStatus('connected');
                    
                    // Update integration params if not already set
                    if (!integrationParams?.type || integrationParams.type !== 'HubSpot') {
                        setIntegrationParams(prev => ({
                            ...prev,
                            type: 'HubSpot',
                            credentials: response.data.credentials || {}
                        }));
                    }
                } else {
                    setIsConnected(false);
                    setConnectionStatus('disconnected');
                }
            } catch (err) {
                console.error('Error checking HubSpot connection:', err);
                setError({
                    title: 'Connection Check Failed',
                    message: err.response?.data?.detail || 'Failed to check HubSpot connection status.'
                });
                setConnectionStatus('error');
            }
        };
        
        checkConnection();
    }, [user, org]);

    // Handle the Connect to HubSpot button click
    const handleConnectClick = async () => {
        if (isConnected) return;
        
        setIsConnecting(true);
        setError(null);
        
        try {
            const formData = new FormData();
            formData.append('user_id', user);
            formData.append('org_id', org);
            
            const response = await axios.post(
                'http://localhost:8000/integrations/hubspot/authorize',
                formData,
                { headers: { 'Content-Type': 'multipart/form-data' } }
            );
            
            const authURL = response?.data;
            if (!authURL) {
                throw new Error('No authorization URL returned from server');
            }
            
            // Open the OAuth window
            const width = 800;
            const height = 600;
            const left = window.screenX + (window.outerWidth - width) / 2;
            const top = window.screenY + (window.outerHeight - height) / 2;
            
            const authWindow = window.open(
                authURL,
                'HubSpot Authorization',
                `width=${width},height=${height},left=${left},top=${top}`
            );
            
            // Poll to check if window is closed
            const checkWindow = setInterval(() => {
                if (authWindow.closed) {
                    clearInterval(checkWindow);
                    handleAuthComplete();
                }
            }, 500);
            
            // Set a timeout to clear the interval if the window doesn't close
            setTimeout(() => {
                clearInterval(checkWindow);
            }, 600000); // 10 minutes timeout
            
        } catch (err) {
            console.error('Error initiating HubSpot OAuth:', err);
            setError({
                title: 'Connection Failed',
                message: err.response?.data?.detail || 'Failed to initiate HubSpot connection.'
            });
            setIsConnecting(false);
        }
    };

    // Handle completion of OAuth flow
    const handleAuthComplete = async () => {
        try {
            const formData = new FormData();
            formData.append('user_id', user);
            formData.append('org_id', org);
            
            const response = await axios.post(
                'http://localhost:8000/integrations/hubspot/credentials',
                formData,
                { headers: { 'Content-Type': 'multipart/form-data' } }
            );
            
            const credentials = response.data;
            if (credentials) {
                setIsConnected(true);
                setConnectionStatus('connected');
                setIntegrationParams(prev => ({
                    ...prev,
                    credentials: credentials,
                    type: 'HubSpot'
                }));
            }
        } catch (err) {
            console.error('Error completing HubSpot OAuth:', err);
            setError({
                title: 'Authentication Failed',
                message: err.response?.data?.detail || 'Failed to complete HubSpot authentication.'
            });
            setConnectionStatus('error');
        } finally {
            setIsConnecting(false);
        }
    };

    // Handle disconnection
    const handleDisconnect = async () => {
        try {
            setIsConnecting(true);
            // Add any cleanup logic here if needed
            setIsConnected(false);
            setConnectionStatus('disconnected');
            setIntegrationParams({});
        } catch (err) {
            console.error('Error disconnecting HubSpot:', err);
            setError({
                title: 'Disconnect Failed',
                message: 'Failed to disconnect from HubSpot. Please try again.'
            });
        } finally {
            setIsConnecting(false);
        }
    };

    return (
        <Box sx={{ mt: 2, maxWidth: 600, mx: 'auto' }}>
            <Box sx={{ mb: 3 }}>
                <Typography variant="h5" component="h2" gutterBottom>
                    HubSpot Integration
                </Typography>
                <Typography variant="body1" color="text.secondary" paragraph>
                    Connect your HubSpot account to access contacts, companies, deals, and more.
                </Typography>
                <Divider sx={{ my: 2 }} />
            </Box>
            
            {error && (
                <Alert 
                    severity="error" 
                    sx={{ mb: 3 }}
                    onClose={() => setError(null)}
                >
                    <AlertTitle>{error.title}</AlertTitle>
                    {error.message}
                </Alert>
            )}
            
            {connectionStatus === 'connected' ? (
                <Box>
                    <Alert 
                        severity="success" 
                        sx={{ mb: 3 }}
                        action={
                            <Button 
                                color="inherit" 
                                size="small"
                                onClick={handleDisconnect}
                                disabled={isConnecting}
                            >
                                {isConnecting ? (
                                    <CircularProgress size={20} color="inherit" />
                                ) : (
                                    'Disconnect'
                                )}
                            </Button>
                        }
                    >
                        <AlertTitle>Connected to HubSpot</AlertTitle>
                        Your HubSpot account is successfully connected.
                    </Alert>
                    
                    <Box sx={{ mt: 3, p: 2, bgcolor: 'background.paper', borderRadius: 1, border: '1px solid', borderColor: 'divider' }}>
                        <Typography variant="subtitle1" gutterBottom>
                            Connected Account
                        </Typography>
                        <Typography variant="body2" color="text.secondary">
                            You can now use HubSpot data in your workflows. Visit the{' '}
                            <Link component={RouterLink} to="/workflows">workflows page</Link> to get started.
                        </Typography>
                    </Box>
                </Box>
            ) : (
                <Box sx={{ textAlign: 'center', py: 4 }}>
                    <Button
                        variant="contained"
                        color="primary"
                        size="large"
                        onClick={handleConnectClick}
                        disabled={isConnecting}
                        startIcon={
                            isConnecting ? (
                                <CircularProgress size={20} color="inherit" />
                            ) : null
                        }
                        sx={{
                            minWidth: 220,
                            py: 1.5,
                            fontSize: '1rem',
                            textTransform: 'none',
                            fontWeight: 500,
                            borderRadius: 2,
                            boxShadow: '0 4px 14px 0 rgba(0, 0, 0, 0.1)'
                        }}
                    >
                        {isConnecting ? 'Connecting...' : 'Connect to HubSpot'}
                    </Button>
                    
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 2, maxWidth: 400, mx: 'auto' }}>
                        You'll be redirected to HubSpot to authorize this application.
                    </Typography>
                </Box>
            )}
            
            <Box sx={{ mt: 4, pt: 2, borderTop: '1px solid', borderColor: 'divider' }}>
                <Typography variant="body2" color="text.secondary">
                    Need help? Contact support at{' '}
                    <Link href="mailto:support@example.com">support@example.com</Link>
                </Typography>
            </Box>
        </Box>
    );
};

export default HubSpotIntegration;
