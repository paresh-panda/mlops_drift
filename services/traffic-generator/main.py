"""
SMS Traffic Generator
- Generates synthetic SMS messages for different intents
- Supports multiple drift simulation modes:
  - Normal: balanced intent distribution
  - Data drift: spike in promotional/spam messages
  - Concept drift: new spam patterns
  - Seasonal: promotional spikes (sales, festivals)
"""
import os
import time
import random
import logging
import argparse
from datetime import datetime
from enum import Enum
from typing import Optional, List

import numpy as np
import httpx

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
MODEL_SERVER_URL = os.getenv("MODEL_SERVER_URL", "http://localhost:8000")
REQUESTS_PER_SECOND = float(os.getenv("REQUESTS_PER_SECOND", 2))

# SMS Templates by Intent
SMS_TEMPLATES = {
    "transactional": [
        "Your OTP is {otp}. Valid for 10 minutes. Do not share with anyone.",
        "INR {amount} debited from A/c XX{acc}. Available balance: INR {balance}. Ref: {ref}",
        "INR {amount} credited to your account XX{acc}. UPI Ref: {ref}",
        "Your transaction of Rs.{amount} at {merchant} is successful. Ref: {ref}",
        "Alert: Rs.{amount} withdrawn from ATM. A/c XX{acc}. If not you, call 1800-XXX-XXXX",
        "Payment of Rs.{amount} received from {sender} via UPI. Ref: {ref}",
        "Your {bank} credit card payment of Rs.{amount} is due on {date}.",
        "OTP for {bank} Net Banking login is {otp}. Valid for 3 minutes.",
        "Rs.{amount} transferred to {receiver}. A/c XX{acc}. Bal: Rs.{balance}",
        "Your {bank} A/c XX{acc} is credited with Rs.{amount}. Cheque clearance."
    ],
    "promotional": [
        "FLAT 50% OFF on all electronics! Shop now at {store}. Use code: SAVE50",
        "Diwali Sale! Up to 70% off on fashion. Limited time offer. Shop: {url}",
        "Congratulations! You've won {points} reward points. Redeem at {store}",
        "Exclusive offer for you! Get {discount}% cashback on your next purchase at {store}",
        "Flash Sale: Buy 1 Get 1 FREE on all {category}! Valid till midnight. {url}",
        "Your favorite {brand} is now {discount}% off! Don't miss out. Shop: {url}",
        "Weekend special: Free delivery on orders above Rs.{amount}. Order now!",
        "{store} End of Season Sale! Up to {discount}% off. Shop: {url}",
        "Unlock premium membership for just Rs.{amount}/month. Benefits worth Rs.{value}!",
        "Last chance! {discount}% off expires today. Use code: LAST{code}"
    ],
    "spam": [
        "URGENT: You have won Rs.{amount} in lottery! Click {url} to claim NOW!",
        "Congratulations! Your number selected for Rs.{amount} prize. Call {phone} immediately",
        "LOAN APPROVED! Get Rs.{amount} in 1 hour. No documents. Click: {url}",
        "Work from home and earn Rs.{amount}/day. JOIN NOW: {url}",
        "Your KYC is expiring! Update immediately or account will be blocked: {url}",
        "FREE iPhone 15! You are our lucky winner. Claim: {url}",
        "BITCOIN opportunity! Invest Rs.{amount} and get 10X returns. WhatsApp: {phone}",
        "Your {bank} account will be suspended. Update PAN now: {url}",
        "Earn Rs.{amount} daily from home! No investment required. {url}",
        "FINAL WARNING: Your electricity will be disconnected. Pay now: {url}"
    ],
    "personal": [
        "Hey! How are you doing? Long time no see!",
        "Hi, are you free for dinner tonight?",
        "Happy birthday! Wishing you all the best!",
        "Miss you! When are you coming back?",
        "Thanks for yesterday, had a great time!",
        "Can you call me when you're free?",
        "See you at {time}. Don't be late!",
        "Got your message. Will reply soon.",
        "Reached home safely. Good night!",
        "Hey, did you see my WhatsApp message?"
    ],
    "service": [
        "Your order #{order_id} has been shipped. Track: {url}",
        "Reminder: Your appointment with Dr. {name} is scheduled for {date} at {time}",
        "Your {service} subscription will renew on {date}. Manage: {url}",
        "Delivery update: Your package will arrive today between {time}",
        "Feedback request: How was your recent experience at {store}? Rate us: {url}",
        "Your {airline} flight {flight} is on time. Departure: {time}",
        "Service reminder: Your {vehicle} service is due. Book now: {url}",
        "Your OTT subscription expires on {date}. Renew to continue watching.",
        "Package delivered! Your order #{order_id} was delivered to {address}",
        "Appointment confirmed: {service} on {date} at {time}. Location: {address}"
    ]
}

# Spam evolution templates (for concept drift)
NEW_SPAM_PATTERNS = [
    "CRYPTO ALERT: {coin} going 100X! Invest now via {url}",
    "AI INCOME: Let robots earn Rs.{amount}/day for you. Start: {url}",
    "AADHAAR ALERT: Verify your Aadhaar or face legal action: {url}",
    "Instagram followers! Get {amount}K followers FREE: {url}",
    "FASTAG SUSPENDED: Update KYC immediately at {url}",
    "ChatGPT is paying users! Earn Rs.{amount}/hour. Join: {url}",
    "Your {bank} UPI is blocked. Reactivate: {url}",
    "DREAM11: You won Rs.{amount}! Withdraw now: {url}",
    "GOVT SCHEME: Get Rs.{amount} in your account. Apply: {url}",
    "NFT GIVEAWAY: Free NFT worth ${amount}! Claim: {url}"
]


class DriftMode(str, Enum):
    NORMAL = "normal"
    DATA_DRIFT = "data_drift"
    CONCEPT_DRIFT = "concept_drift"
    SEASONAL = "seasonal"
    SPAM_SPIKE = "spam_spike"


def generate_placeholder_values() -> dict:
    """Generate random values for SMS placeholders."""
    return {
        "otp": str(random.randint(100000, 999999)),
        "amount": str(random.choice([99, 199, 499, 999, 1499, 2999, 4999, 9999, 15000, 25000])),
        "acc": str(random.randint(1000, 9999)),
        "balance": str(random.randint(1000, 500000)),
        "ref": f"TXN{random.randint(100000000, 999999999)}",
        "merchant": random.choice(["Amazon", "Flipkart", "Swiggy", "Zomato", "BigBasket", "DMart"]),
        "sender": random.choice(["Rahul", "Priya", "Amit", "Sneha", "Vikram", "Anjali"]),
        "receiver": random.choice(["Mom", "Dad", "Raj", "Neha", "Office", "Landlord"]),
        "bank": random.choice(["HDFC", "ICICI", "SBI", "Axis", "Kotak", "Yes Bank"]),
        "date": f"{random.randint(1,28)}/{random.randint(1,12)}/2024",
        "store": random.choice(["Myntra", "Ajio", "Nykaa", "Croma", "Reliance Digital"]),
        "url": f"bit.ly/{random.randint(1000000, 9999999)}",
        "discount": str(random.choice([10, 15, 20, 25, 30, 40, 50, 60, 70])),
        "points": str(random.randint(100, 5000)),
        "category": random.choice(["shoes", "watches", "bags", "electronics", "clothing"]),
        "brand": random.choice(["Nike", "Adidas", "Samsung", "Apple", "Sony", "Boat"]),
        "value": str(random.randint(2000, 10000)),
        "code": str(random.randint(100, 999)),
        "phone": f"+91{random.randint(7000000000, 9999999999)}",
        "order_id": f"{random.randint(100000, 999999)}",
        "name": random.choice(["Sharma", "Patel", "Singh", "Kumar", "Reddy"]),
        "time": f"{random.randint(9,18)}:{random.choice(['00','30'])}",
        "service": random.choice(["Netflix", "Amazon Prime", "Hotstar", "Spotify"]),
        "airline": random.choice(["IndiGo", "Air India", "SpiceJet", "Vistara"]),
        "flight": f"6E{random.randint(100, 999)}",
        "vehicle": random.choice(["car", "bike", "scooter"]),
        "address": random.choice(["home", "office", "reception"]),
        "coin": random.choice(["DOGE", "SHIB", "PEPE", "BONK", "WIF"])
    }


def fill_template(template: str) -> str:
    """Fill SMS template with random values."""
    values = generate_placeholder_values()
    try:
        return template.format(**values)
    except KeyError:
        return template


def select_intent(drift_mode: DriftMode, drift_intensity: float) -> str:
    """Select intent based on drift mode and intensity."""
    
    # Normal distribution
    normal_weights = {
        "transactional": 0.35,
        "promotional": 0.25,
        "spam": 0.10,
        "personal": 0.15,
        "service": 0.15
    }
    
    if drift_mode == DriftMode.NORMAL:
        weights = normal_weights
    
    elif drift_mode == DriftMode.DATA_DRIFT:
        # Gradually shift towards promotional
        promo_boost = drift_intensity * 0.4
        weights = {
            "transactional": 0.35 - drift_intensity * 0.15,
            "promotional": 0.25 + promo_boost,
            "spam": 0.10 + drift_intensity * 0.1,
            "personal": 0.15 - drift_intensity * 0.1,
            "service": 0.15 - drift_intensity * 0.05
        }
    
    elif drift_mode == DriftMode.SPAM_SPIKE:
        # Heavy spam increase
        weights = {
            "transactional": 0.35 - drift_intensity * 0.2,
            "promotional": 0.25 - drift_intensity * 0.1,
            "spam": 0.10 + drift_intensity * 0.5,
            "personal": 0.15 - drift_intensity * 0.1,
            "service": 0.15 - drift_intensity * 0.1
        }
    
    elif drift_mode == DriftMode.SEASONAL:
        # Promotional spike (like Diwali/Christmas sales)
        seasonal_factor = (1 + np.sin(drift_intensity * 2 * np.pi)) / 2
        weights = {
            "transactional": 0.35,
            "promotional": 0.25 + seasonal_factor * 0.3,
            "spam": 0.10 + seasonal_factor * 0.1,
            "personal": 0.15 - seasonal_factor * 0.15,
            "service": 0.15 - seasonal_factor * 0.05
        }
    
    else:  # CONCEPT_DRIFT
        weights = normal_weights
    
    # Normalize weights
    total = sum(weights.values())
    weights = {k: v/total for k, v in weights.items()}
    
    # Select intent
    intents = list(weights.keys())
    probs = list(weights.values())
    return np.random.choice(intents, p=probs)


def generate_sms(
    drift_mode: DriftMode,
    drift_intensity: float = 0.0
) -> dict:
    """Generate a single SMS message."""
    
    intent = select_intent(drift_mode, drift_intensity)
    
    # For concept drift, use new spam patterns
    if drift_mode == DriftMode.CONCEPT_DRIFT and intent == "spam" and drift_intensity > 0.3:
        if random.random() < drift_intensity:
            template = random.choice(NEW_SPAM_PATTERNS)
        else:
            template = random.choice(SMS_TEMPLATES["spam"])
    else:
        template = random.choice(SMS_TEMPLATES[intent])
    
    text = fill_template(template)
    
    return {
        "text": text,
        "sender": f"XX{random.randint(1000, 9999)}",
        "request_id": f"gen_{int(time.time() * 1000)}_{random.randint(1000, 9999)}",
        "_actual_intent": intent  # For logging only
    }


async def send_request(client: httpx.AsyncClient, sms: dict) -> Optional[dict]:
    """Send SMS classification request to model server."""
    try:
        payload = {
            "text": sms["text"],
            "sender": sms["sender"],
            "request_id": sms["request_id"]
        }
        response = await client.post(
            f"{MODEL_SERVER_URL}/predict",
            json=payload,
            timeout=5.0
        )
        if response.status_code == 200:
            return response.json()
        else:
            logger.error(f"Request failed: {response.status_code}")
            return None
    except Exception as e:
        logger.error(f"Error sending request: {e}")
        return None


async def run_traffic(
    drift_mode: DriftMode,
    duration_seconds: int,
    rps: float,
    drift_start_pct: float = 0.3
):
    """Run traffic generation for specified duration."""
    logger.info(f"Starting SMS traffic: mode={drift_mode.value}, duration={duration_seconds}s, rps={rps}")
    
    start_time = time.time()
    request_count = 0
    success_count = 0
    intent_counts = {}
    
    interval = 1.0 / rps
    
    async with httpx.AsyncClient() as client:
        while True:
            elapsed = time.time() - start_time
            
            if elapsed >= duration_seconds:
                break
            
            # Calculate drift intensity
            progress = elapsed / duration_seconds
            
            if progress < drift_start_pct:
                drift_intensity = 0.0
            else:
                drift_progress = (progress - drift_start_pct) / (1.0 - drift_start_pct)
                drift_intensity = min(1.0, drift_progress)
            
            # Generate and send SMS
            sms = generate_sms(drift_mode, drift_intensity)
            actual_intent = sms.pop("_actual_intent")
            
            result = await send_request(client, sms)
            
            request_count += 1
            if result:
                success_count += 1
                predicted_intent = result.get("intent", "unknown")
                intent_counts[predicted_intent] = intent_counts.get(predicted_intent, 0) + 1
                
                # Log every 10th request
                if request_count % 10 == 0:
                    text_preview = sms["text"][:50] + "..." if len(sms["text"]) > 50 else sms["text"]
                    logger.info(
                        f"[{request_count}] {drift_mode.value} | "
                        f"drift={drift_intensity:.2f} | "
                        f"actual={actual_intent} → pred={predicted_intent} | "
                        f"conf={result.get('confidence', 0):.2f} | "
                        f"\"{text_preview}\""
                    )
            
            await asyncio.sleep(interval)
    
    logger.info(f"Traffic complete: {success_count}/{request_count} succeeded")
    logger.info(f"Intent distribution: {intent_counts}")
    return {"total": request_count, "success": success_count, "intents": intent_counts}


async def demo_scenario():
    """
    Run a demo scenario showing drift detection in action:
    1. Normal traffic (60s) - balanced SMS types
    2. Data drift (45s) - promotional/spam increase  
    3. Concept drift (30s) - new spam patterns
    4. Recovery (30s) - back to normal
    """
    logger.info("=" * 70)
    logger.info("   SMS Intent Classification - Drift Monitoring Demo")
    logger.info("=" * 70)
    
    scenarios = [
        (DriftMode.NORMAL, 60, "Normal traffic - balanced SMS distribution"),
        (DriftMode.DATA_DRIFT, 45, "Data drift - promotional/spam increase"),
        (DriftMode.CONCEPT_DRIFT, 30, "Concept drift - new spam patterns emerge"),
        (DriftMode.NORMAL, 30, "Recovery - returning to normal distribution"),
    ]
    
    for mode, duration, description in scenarios:
        logger.info(f"\n{'='*70}")
        logger.info(f"Phase: {description}")
        logger.info(f"Mode: {mode.value}, Duration: {duration}s")
        logger.info(f"{'='*70}")
        
        await run_traffic(
            drift_mode=mode,
            duration_seconds=duration,
            rps=REQUESTS_PER_SECOND,
            drift_start_pct=0.0 if mode == DriftMode.NORMAL else 0.1
        )
        
        await asyncio.sleep(2)
    
    logger.info("\n" + "=" * 70)
    logger.info("Demo complete! Check Grafana dashboard at http://localhost:3000")
    logger.info("=" * 70)


def main():
    parser = argparse.ArgumentParser(description="SMS Traffic Generator for MLOps Demo")
    parser.add_argument(
        "--mode",
        type=str,
        choices=[m.value for m in DriftMode] + ["demo"],
        default="demo",
        help="Drift simulation mode or 'demo' for full scenario"
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=60,
        help="Duration in seconds (ignored for demo mode)"
    )
    parser.add_argument(
        "--rps",
        type=float,
        default=2.0,
        help="Requests per second"
    )
    parser.add_argument(
        "--url",
        type=str,
        default=MODEL_SERVER_URL,
        help="Model server URL"
    )
    
    args = parser.parse_args()
    
    global MODEL_SERVER_URL, REQUESTS_PER_SECOND
    MODEL_SERVER_URL = args.url
    REQUESTS_PER_SECOND = args.rps
    
    if args.mode == "demo":
        asyncio.run(demo_scenario())
    else:
        asyncio.run(run_traffic(
            drift_mode=DriftMode(args.mode),
            duration_seconds=args.duration,
            rps=args.rps
        ))


if __name__ == "__main__":
    import asyncio
    main()
