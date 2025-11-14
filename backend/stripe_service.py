"""
Stripe Payment Service for DermaVision AI
Handles credit purchases and package upgrades using Stripe Checkout
"""

from emergentintegrations.payments.stripe.checkout import StripeCheckout, CheckoutSessionResponse, CheckoutStatusResponse, CheckoutSessionRequest
from typing import Dict, Optional
import logging
import os

logger = logging.getLogger(__name__)

# Package definitions with prices in TRY (Turkish Lira)
PACKAGES = {
    "standard": {
        "name": "Standard Paket",
        "credits": 30,
        "price": 450.0,  # TRY
        "currency": "try"
    },
    "premium": {
        "name": "Premium Paket",
        "credits": 100,
        "price": 1000.0,  # TRY
        "currency": "try"
    }
}

class StripeService:
    def __init__(self, api_key: str, webhook_url: str):
        """Initialize Stripe service with API key and webhook URL"""
        self.stripe_checkout = StripeCheckout(api_key=api_key, webhook_url=webhook_url)
        logger.info("Stripe service initialized")
    
    async def create_checkout_session(
        self,
        package_id: str,
        user_id: str,
        user_email: str,
        success_url: str,
        cancel_url: str
    ) -> CheckoutSessionResponse:
        """
        Create a Stripe checkout session for package purchase
        
        Args:
            package_id: Package identifier (standard/premium)
            user_id: User's unique ID
            user_email: User's email address
            success_url: URL to redirect after successful payment
            cancel_url: URL to redirect if payment is cancelled
            
        Returns:
            CheckoutSessionResponse with session URL and ID
        """
        try:
            # Validate package
            if package_id not in PACKAGES:
                raise ValueError(f"Invalid package ID: {package_id}")
            
            package = PACKAGES[package_id]
            
            # Create metadata to track this purchase
            metadata = {
                "package_id": package_id,
                "user_id": user_id,
                "user_email": user_email,
                "credits": str(package["credits"]),
                "package_name": package["name"]
            }
            
            # Create checkout session request
            checkout_request = CheckoutSessionRequest(
                amount=package["price"],
                currency=package["currency"],
                success_url=success_url,
                cancel_url=cancel_url,
                metadata=metadata
            )
            
            # Create session via Stripe
            session = await self.stripe_checkout.create_checkout_session(checkout_request)
            
            logger.info(f"Created Stripe checkout session {session.session_id} for user {user_id}, package {package_id}")
            
            return session
            
        except Exception as e:
            logger.error(f"Error creating checkout session: {str(e)}")
            raise
    
    async def get_checkout_status(self, session_id: str) -> CheckoutStatusResponse:
        """
        Get the status of a checkout session
        
        Args:
            session_id: Stripe checkout session ID
            
        Returns:
            CheckoutStatusResponse with payment status and details
        """
        try:
            status = await self.stripe_checkout.get_checkout_status(session_id)
            logger.info(f"Retrieved checkout status for session {session_id}: {status.payment_status}")
            return status
        except Exception as e:
            logger.error(f"Error getting checkout status: {str(e)}")
            raise
    
    async def handle_webhook(self, webhook_body: bytes, stripe_signature: str) -> Dict:
        """
        Handle Stripe webhook events
        
        Args:
            webhook_body: Raw webhook request body
            stripe_signature: Stripe-Signature header value
            
        Returns:
            Dict with event details
        """
        try:
            webhook_response = await self.stripe_checkout.handle_webhook(
                webhook_body, 
                stripe_signature
            )
            
            logger.info(f"Processed webhook event {webhook_response.event_type} for session {webhook_response.session_id}")
            
            return {
                "event_type": webhook_response.event_type,
                "event_id": webhook_response.event_id,
                "session_id": webhook_response.session_id,
                "payment_status": webhook_response.payment_status,
                "metadata": webhook_response.metadata
            }
            
        except Exception as e:
            logger.error(f"Error handling webhook: {str(e)}")
            raise
    
    @staticmethod
    def get_package_info(package_id: str) -> Optional[Dict]:
        """Get package information by ID"""
        return PACKAGES.get(package_id)
    
    @staticmethod
    def list_packages() -> Dict:
        """List all available packages"""
        return PACKAGES
