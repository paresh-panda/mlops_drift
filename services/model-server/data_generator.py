"""
Synthetic SMS Dataset Generator

Generates realistic SMS messages for 5 intent categories:
- Transactional: OTPs, bank alerts, payment confirmations
- Promotional: Marketing offers, discounts, sales
- Spam: Scams, phishing, lottery frauds
- Personal: P2P messages, casual conversations
- Service: Delivery updates, appointments, reminders

Each template has placeholders that get filled with random values
to create varied but realistic messages.
"""
import random
import json
import csv
import os
from datetime import datetime, timedelta
from typing import List, Dict, Tuple
import argparse

# Seed for reproducibility
random.seed(42)

# ============================================================================
# TEMPLATE DEFINITIONS
# ============================================================================

TRANSACTIONAL_TEMPLATES = [
    # OTP Messages
    "Your OTP is {otp}. Valid for {minutes} minutes. Do not share with anyone.",
    "OTP for {bank} Net Banking login is {otp}. Valid for {minutes} mins.",
    "{otp} is your one-time password for {service}. Do not share this OTP.",
    "Use {otp} as your verification code for {merchant}. Expires in {minutes} min.",
    "Your {bank} OTP is {otp}. Never share OTP with anyone. Call {helpline} for help.",
    "{otp} is OTP for transaction of Rs.{amount} at {merchant}. Valid for {minutes} mins.",
    "Dear Customer, {otp} is your OTP for {service} verification. -Team {bank}",
    
    # Debit/Credit Alerts
    "INR {amount} debited from A/c XX{acc}. Avl Bal: INR {balance}. Ref: {ref}",
    "Rs.{amount} debited from your {bank} A/c XX{acc} on {date}. Info: {merchant}",
    "Alert: Rs.{amount} withdrawn from ATM ID {atm_id}. A/c XX{acc}. Bal: Rs.{balance}",
    "INR {amount} credited to your A/c XX{acc}. UPI Ref: {ref}. Avl Bal: INR {balance}",
    "Rs.{amount} credited to your {bank} account ending {acc}. Ref: {ref}",
    "Your A/c XX{acc} is credited with Rs.{amount} by NEFT. Ref No: {ref}",
    
    # UPI Transactions
    "Payment of Rs.{amount} received from {sender} via UPI. Ref: {ref}",
    "Rs.{amount} sent to {receiver} from your {bank} A/c. UPI Ref: {ref}",
    "UPI payment of Rs.{amount} to {merchant} successful. Ref: {ref}",
    "You have received Rs.{amount} from {sender}@{upi_app}. Ref: {ref}",
    
    # Card Alerts
    "Your {bank} Credit Card XX{card} has been used for Rs.{amount} at {merchant} on {date}.",
    "Transaction of Rs.{amount} on your {bank} Debit Card ending {card} at {merchant}.",
    "Alert: Card XX{card} used for online txn of Rs.{amount}. Not you? Call {helpline}",
    "Your {bank} card payment of Rs.{amount} is due on {due_date}. Min due: Rs.{min_due}",
    
    # Account Alerts
    "Your {bank} A/c XX{acc} balance is Rs.{balance} as on {date}.",
    "EMI of Rs.{amount} debited from A/c XX{acc} for Loan {loan_id}. Bal: Rs.{balance}",
    "Cheque No. {cheque} of Rs.{amount} deposited in your A/c XX{acc} is cleared.",
    "Standing instruction of Rs.{amount} executed from A/c XX{acc}. Ref: {ref}",
]

PROMOTIONAL_TEMPLATES = [
    # Discounts & Sales
    "FLAT {discount}% OFF on all {category}! Shop now at {store}. Use code: {code}",
    "{festival} Sale! Up to {discount}% off on {category}. Limited time. Shop: {url}",
    "Exclusive {discount}% discount for you at {store}! Valid till {date}. {url}",
    "Weekend Special: {discount}% off on orders above Rs.{min_order}. Code: {code}",
    "End of Season Sale! Get up to {discount}% off at {store}. Hurry! {url}",
    "Flash Sale: Buy 1 Get 1 FREE on all {category}! Today only. {url}",
    
    # Cashback & Rewards
    "Congratulations! You've earned {points} reward points. Redeem at {store}.",
    "Get {discount}% cashback on your next {category} purchase. Max Rs.{max_cashback}",
    "Earn {points} bonus points on spending Rs.{amount} at {merchant}. T&C apply.",
    "Your cashback of Rs.{amount} has been credited to your {wallet} wallet.",
    
    # Membership & Subscriptions
    "Unlock {store} Premium at just Rs.{amount}/month. Benefits worth Rs.{value}!",
    "Renew your {service} membership and get {discount}% off. Offer ends {date}.",
    "Upgrade to {store} Plus and enjoy free delivery on all orders!",
    
    # Product Promotions
    "New arrival! {product} now available at {store}. Starting Rs.{amount}. {url}",
    "Your favorite {brand} is now {discount}% off! Don't miss out. Shop: {url}",
    "{brand} {product} back in stock! Order now before it sells out. {url}",
    "Trending: {product} at just Rs.{amount}. {sold} sold in last 24 hours! {url}",
    
    # Food & Dining
    "{restaurant}: Order now and get {discount}% off. Use code {code}. {url}",
    "Hungry? Get Rs.{amount} off on your first order at {food_app}. Code: {code}",
    "Free delivery on orders above Rs.{min_order} from {restaurant}. Order now!",
    
    # Travel & Entertainment
    "Book {destination} flights at just Rs.{amount}! Limited seats. {url}",
    "Movie tickets at Rs.{amount}! Book now for {movie}. Use code: {code}",
    "{hotel}: Stay 2 nights, pay for 1. Book now: {url}",
]

SPAM_TEMPLATES = [
    # Lottery & Prize Scams
    "URGENT: You have won Rs.{big_amount} in {lottery}! Call {phone} to claim NOW!",
    "Congratulations! Your number selected for Rs.{big_amount} prize. Claim: {url}",
    "WINNER! You won iPhone {iphone} + Rs.{big_amount} cash. Click: {url}",
    "Your mobile won {lottery} bumper prize Rs.{big_amount}! Call {phone} immediately.",
    "LUCKY DRAW: You are selected to win Rs.{big_amount}. Verify: {url}",
    
    # Loan & Financial Scams
    "LOAN APPROVED! Get Rs.{big_amount} in 1 hour. No documents needed. {url}",
    "Pre-approved loan of Rs.{big_amount} waiting! Low interest {rate}%. Apply: {url}",
    "Instant personal loan Rs.{big_amount}. No income proof. Disbursal in {minutes} mins. {url}",
    "Credit card limit increased to Rs.{big_amount}! Activate now: {url}",
    
    # Job & Income Scams  
    "Work from home and earn Rs.{amount}/day. No investment. JOIN NOW: {url}",
    "Earn Rs.{big_amount}/month from home. Part-time job. WhatsApp: {phone}",
    "DATA ENTRY JOB: Earn Rs.{amount} per hour. Limited seats. Apply: {url}",
    "Hiring! Earn Rs.{big_amount}/week. Simple online tasks. Register: {url}",
    
    # KYC & Account Scams
    "URGENT: Your KYC is expiring! Update immediately or account blocked: {url}",
    "Your {bank} account will be suspended. Update PAN now: {url}",
    "Alert: Complete KYC verification to avoid account freeze. Link: {url}",
    "RBI Alert: Update Aadhaar linking for your bank A/c. Click: {url}",
    
    # Utility & Service Scams
    "FINAL WARNING: Your electricity will be disconnected today. Pay now: {url}",
    "Your {telecom} number will be blocked in 24hrs. Recharge: {url}",
    "Gas connection terminated! Pay Rs.{amount} to restore: {url}",
    
    # Investment & Crypto Scams
    "BITCOIN opportunity! Invest Rs.{amount} and get 10X returns. WhatsApp: {phone}",
    "CRYPTO ALERT: {coin} going 100X! Invest now via {url}",
    "Stock tip: Buy {stock} tomorrow. Guaranteed {rate}% profit. Join: {url}",
    "Forex trading: Earn ${amount}/day. Free training. Register: {url}",
    
    # Phishing Attempts
    "Your {bank} card is blocked. Click to unblock: {url}",
    "Verify your {service} account to avoid deletion: {url}",
    "{bank}: Unusual activity detected. Verify identity: {url}",
    "Your {wallet} KYC incomplete. Complete now or lose balance: {url}",
]

PERSONAL_TEMPLATES = [
    # Greetings
    "Hey! How are you doing? Long time no see!",
    "Hi, hope you're doing well. Let's catch up soon!",
    "Hello! Just wanted to check in. How's everything?",
    "Hey there! What's up?",
    "Hi! How have you been?",
    
    # Plans & Meetups
    "Are you free for {meal} {day}?",
    "Let's meet at {place} at {time}. Confirm?",
    "Plan for {day}? {activity} at {place}?",
    "Coming to the {event}? Let me know.",
    "Shall we go for {activity} this {day}?",
    
    # Casual Conversations
    "Did you watch {show} last night? So good!",
    "Have you tried {restaurant}? The {food} is amazing!",
    "Saw your post on {social}. Looks great!",
    "Remember {memory}? Was thinking about it today.",
    "Guess what happened today!",
    
    # Requests & Responses
    "Can you call me when you're free?",
    "Please send me {person}'s number.",
    "Will reply in detail later. Busy now.",
    "Got your message. Will do.",
    "Sure, no problem!",
    "Ok, see you then!",
    "Thanks! Really appreciate it.",
    "Sorry, can't make it. Next time?",
    
    # Wishes & Emotions
    "Happy birthday! Wishing you all the best! 🎂",
    "Congratulations on {achievement}! So proud of you!",
    "Miss you! When are you coming back?",
    "Thinking of you. Take care!",
    "Good luck for {event}! You'll do great!",
    "Get well soon! Let me know if you need anything.",
    
    # Updates & Information
    "Reached home safely. Good night!",
    "Running {minutes} mins late. Almost there.",
    "I'm at {place}. Where are you?",
    "Left office. Will reach in {minutes} mins.",
    "Meeting got extended. Will call you later.",
    "Just landed. Will text when I reach home.",
]

SERVICE_TEMPLATES = [
    # E-commerce & Delivery
    "Your order #{order_id} has been shipped. Track: {url}",
    "Out for delivery: Order #{order_id} arriving today by {time}.",
    "Delivered! Your order #{order_id} was delivered to {address}.",
    "Your order #{order_id} has been placed. Est. delivery: {date}.",
    "Delivery attempted for order #{order_id}. Reschedule: {url}",
    "Refund of Rs.{amount} for order #{order_id} processed successfully.",
    
    # Appointments & Bookings
    "Reminder: Your appointment with Dr. {doctor} on {date} at {time}.",
    "Booking confirmed: {service} on {date} at {time}. Ref: {ref}",
    "Your appointment for {date} has been rescheduled to {new_date}.",
    "Appointment reminder: {service} tomorrow at {time}. Location: {address}",
    
    # Travel & Transport
    "Your {airline} flight {flight} is on time. Departure: {time} from {terminal}.",
    "Cab booked! {driver} ({car}) arriving in {minutes} mins. OTP: {otp}",
    "Your {train} PNR {pnr} is confirmed. Coach {coach}, Seat {seat}.",
    "Bus ticket confirmed: {route} on {date} at {time}. Seat: {seat}",
    "Flight {flight} delayed by {minutes} mins. New departure: {time}.",
    
    # Subscriptions & Services
    "Your {service} subscription renews on {date}. Amount: Rs.{amount}",
    "Your {service} plan expires in {days} days. Renew to continue.",
    "Bill generated: Rs.{amount} for {service}. Due date: {date}. Pay: {url}",
    "{service} monthly statement for {month} is ready. View: {url}",
    
    # Feedback & Surveys
    "How was your experience at {store}? Rate us: {url}",
    "Thank you for shopping! Share feedback: {url}",
    "Your {service} service is complete. Rate {person}: {url}",
    
    # Vehicle & Maintenance
    "Reminder: Your {vehicle} service is due. Book now: {url}",
    "Your {vehicle} insurance expires on {date}. Renew: {url}",
    "Pollution certificate for {vehicle} expires soon. Renew at {center}.",
    "Your {vehicle} FASTag balance is low: Rs.{balance}. Recharge: {url}",
    
    # Banking Services
    "Your {bank} statement for {month} is ready. View: {url}",
    "Credit score updated: {score}. Check details: {url}",
    "Locker rent of Rs.{amount} due on {date}. Pay at your branch.",
]

# ============================================================================
# PLACEHOLDER VALUE GENERATORS
# ============================================================================

def generate_values() -> Dict:
    """Generate random placeholder values for templates."""
    
    banks = ["HDFC", "ICICI", "SBI", "Axis", "Kotak", "Yes Bank", "PNB", "BOB", "Canara", "IndusInd"]
    merchants = ["Amazon", "Flipkart", "Swiggy", "Zomato", "BigBasket", "DMart", "Myntra", "Ajio", "Croma", "Reliance"]
    stores = ["Myntra", "Ajio", "Nykaa", "Croma", "Reliance Digital", "Amazon", "Flipkart", "Tata Cliq", "Meesho"]
    categories = ["electronics", "fashion", "mobiles", "groceries", "furniture", "beauty", "books", "toys", "sports"]
    brands = ["Nike", "Adidas", "Samsung", "Apple", "Sony", "Boat", "OnePlus", "Xiaomi", "LG", "HP"]
    names = ["Rahul", "Priya", "Amit", "Sneha", "Vikram", "Anjali", "Rohan", "Neha", "Karan", "Pooja"]
    festivals = ["Diwali", "Christmas", "New Year", "Holi", "Eid", "Navratri", "Durga Puja", "Onam"]
    services = ["Netflix", "Amazon Prime", "Hotstar", "Spotify", "Airtel", "Jio", "Paytm", "PhonePe"]
    airlines = ["IndiGo", "Air India", "SpiceJet", "Vistara", "GoFirst", "AirAsia"]
    restaurants = ["Dominos", "Pizza Hut", "McDonalds", "KFC", "Subway", "Burger King", "Starbucks"]
    food_apps = ["Swiggy", "Zomato", "EatSure", "Dunzo"]
    wallets = ["Paytm", "PhonePe", "GPay", "Amazon Pay", "Mobikwik"]
    upi_apps = ["paytm", "ybl", "oksbi", "okaxis", "okicici", "ibl"]
    telecoms = ["Airtel", "Jio", "Vi", "BSNL"]
    coins = ["DOGE", "SHIB", "PEPE", "BTC", "ETH", "SOL", "XRP"]
    lotteries = ["KBC", "Big Bazaar Lucky Draw", "Reliance Jio", "Amazon"]
    stocks = ["RELIANCE", "TCS", "INFY", "HDFC", "TATASTEEL", "ITC"]
    places = ["Starbucks", "CCD", "mall", "park", "office", "home", "station"]
    activities = ["coffee", "movie", "dinner", "lunch", "shopping", "gym", "walk"]
    meals = ["breakfast", "lunch", "dinner", "coffee", "drinks"]
    days = ["today", "tomorrow", "Saturday", "Sunday", "this weekend"]
    shows = ["that new series", "the match", "the movie", "the episode"]
    socials = ["Instagram", "Facebook", "LinkedIn", "Twitter"]
    vehicles = ["car", "bike", "scooter"]
    doctors = ["Sharma", "Patel", "Singh", "Kumar", "Reddy", "Gupta", "Verma"]
    
    now = datetime.now()
    future_date = now + timedelta(days=random.randint(1, 30))
    past_date = now - timedelta(days=random.randint(1, 7))
    
    return {
        # Numbers
        "otp": str(random.randint(100000, 999999)),
        "amount": random.choice([99, 149, 199, 299, 499, 599, 799, 999, 1299, 1499, 1999, 2499, 2999, 4999, 7999, 9999, 14999, 19999, 24999]),
        "big_amount": random.choice([50000, 100000, 500000, 1000000, 2500000, 5000000, 10000000]),
        "balance": random.randint(1000, 500000),
        "acc": str(random.randint(1000, 9999)),
        "card": str(random.randint(1000, 9999)),
        "ref": f"TXN{random.randint(100000000, 999999999)}",
        "order_id": str(random.randint(100000, 999999)),
        "minutes": random.choice([5, 10, 15, 20, 30]),
        "discount": random.choice([10, 15, 20, 25, 30, 40, 50, 60, 70, 80]),
        "points": random.randint(100, 5000),
        "max_cashback": random.choice([100, 150, 200, 300, 500]),
        "min_order": random.choice([199, 299, 399, 499, 599, 999]),
        "value": random.randint(2000, 15000),
        "sold": random.randint(100, 5000),
        "rate": random.randint(20, 100),
        "days": random.randint(3, 30),
        "score": random.randint(650, 850),
        "seat": f"{random.choice(['A', 'B', 'C', 'D', 'E', 'F'])}{random.randint(1, 60)}",
        "coach": f"{random.choice(['S', 'B', 'A', 'H'])}{random.randint(1, 12)}",
        "iphone": random.choice([14, 15, 16]),
        "min_due": random.randint(500, 5000),
        "pnr": str(random.randint(1000000000, 9999999999)),
        
        # Strings
        "bank": random.choice(banks),
        "merchant": random.choice(merchants),
        "store": random.choice(stores),
        "category": random.choice(categories),
        "brand": random.choice(brands),
        "product": random.choice(["Headphones", "Watch", "Shoes", "T-shirt", "Laptop", "Phone", "Speaker"]),
        "sender": random.choice(names),
        "receiver": random.choice(names),
        "person": random.choice(names),
        "festival": random.choice(festivals),
        "service": random.choice(services),
        "airline": random.choice(airlines),
        "restaurant": random.choice(restaurants),
        "food_app": random.choice(food_apps),
        "wallet": random.choice(wallets),
        "upi_app": random.choice(upi_apps),
        "telecom": random.choice(telecoms),
        "coin": random.choice(coins),
        "lottery": random.choice(lotteries),
        "stock": random.choice(stocks),
        "place": random.choice(places),
        "activity": random.choice(activities),
        "meal": random.choice(meals),
        "day": random.choice(days),
        "show": random.choice(shows),
        "social": random.choice(socials),
        "vehicle": random.choice(vehicles),
        "doctor": random.choice(doctors),
        "driver": random.choice(names),
        "car": random.choice(["Swift Dzire", "WagonR", "Ertiga", "Innova", "Etios"]),
        "train": random.choice(["Rajdhani", "Shatabdi", "Duronto", "Express"]),
        "route": f"{random.choice(['Delhi', 'Mumbai', 'Bangalore', 'Chennai'])}-{random.choice(['Pune', 'Hyderabad', 'Kolkata', 'Jaipur'])}",
        "destination": random.choice(["Goa", "Dubai", "Singapore", "Thailand", "Maldives"]),
        "hotel": random.choice(["Taj", "Marriott", "Hyatt", "OYO", "Radisson"]),
        "movie": random.choice(["latest blockbuster", "new release", "weekend special"]),
        "event": random.choice(["party", "wedding", "concert", "match", "exam"]),
        "achievement": random.choice(["your new job", "the promotion", "your success"]),
        "memory": random.choice(["that trip", "college days", "last year's party"]),
        "address": random.choice(["home", "office", "reception", "security"]),
        "center": random.choice(["nearest RTO", "authorized center"]),
        "month": random.choice(["January", "February", "March", "April", "May", "June"]),
        "terminal": f"T{random.randint(1, 3)}",
        "flight": f"6E{random.randint(100, 999)}",
        "loan_id": f"LN{random.randint(10000, 99999)}",
        "atm_id": f"ATM{random.randint(10000, 99999)}",
        "cheque": str(random.randint(100000, 999999)),
        
        # Dates & Times
        "date": future_date.strftime("%d/%m/%Y"),
        "due_date": future_date.strftime("%d %b"),
        "new_date": (future_date + timedelta(days=2)).strftime("%d/%m/%Y"),
        "time": f"{random.randint(8, 20)}:{random.choice(['00', '15', '30', '45'])}",
        
        # URLs & Phones
        "url": f"bit.ly/{random.choice(['a', 'b', 'c', 'd', 'x', 'y', 'z'])}{random.randint(10000, 99999)}",
        "phone": f"+91{random.randint(7000000000, 9999999999)}",
        "helpline": f"1800-{random.randint(100, 999)}-{random.randint(1000, 9999)}",
        
        # Codes
        "code": random.choice(["SAVE", "FLAT", "NEW", "FIRST", "MEGA", "SUPER", "BEST"]) + str(random.randint(10, 99)),
    }


def fill_template(template: str) -> str:
    """Fill a template with random values."""
    values = generate_values()
    try:
        return template.format(**values)
    except KeyError as e:
        # Handle missing keys gracefully
        return template


# ============================================================================
# DATASET GENERATION
# ============================================================================

def generate_dataset(
    num_samples: int = 5000,
    distribution: Dict[str, float] = None
) -> List[Tuple[str, str]]:
    """
    Generate a balanced dataset of SMS messages.
    
    Args:
        num_samples: Total number of samples to generate
        distribution: Dict of intent -> proportion (default: balanced)
    
    Returns:
        List of (text, intent) tuples
    """
    if distribution is None:
        distribution = {
            "transactional": 0.25,
            "promotional": 0.25,
            "spam": 0.20,
            "personal": 0.15,
            "service": 0.15
        }
    
    templates = {
        "transactional": TRANSACTIONAL_TEMPLATES,
        "promotional": PROMOTIONAL_TEMPLATES,
        "spam": SPAM_TEMPLATES,
        "personal": PERSONAL_TEMPLATES,
        "service": SERVICE_TEMPLATES
    }
    
    dataset = []
    
    for intent, proportion in distribution.items():
        intent_samples = int(num_samples * proportion)
        intent_templates = templates[intent]
        
        for _ in range(intent_samples):
            template = random.choice(intent_templates)
            text = fill_template(template)
            dataset.append((text, intent))
    
    # Shuffle the dataset
    random.shuffle(dataset)
    
    return dataset


def save_dataset(
    dataset: List[Tuple[str, str]],
    output_dir: str,
    format: str = "both"
):
    """Save dataset in CSV and/or JSON format."""
    os.makedirs(output_dir, exist_ok=True)
    
    if format in ["csv", "both"]:
        csv_path = os.path.join(output_dir, "sms_dataset.csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["text", "intent"])
            writer.writerows(dataset)
        print(f"Saved CSV: {csv_path}")
    
    if format in ["json", "both"]:
        json_path = os.path.join(output_dir, "sms_dataset.json")
        data = [{"text": text, "intent": intent} for text, intent in dataset]
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"Saved JSON: {json_path}")


def print_statistics(dataset: List[Tuple[str, str]]):
    """Print dataset statistics."""
    from collections import Counter
    
    intents = [intent for _, intent in dataset]
    counts = Counter(intents)
    
    print("\n" + "=" * 50)
    print("DATASET STATISTICS")
    print("=" * 50)
    print(f"Total samples: {len(dataset)}")
    print("\nDistribution by intent:")
    for intent, count in sorted(counts.items()):
        pct = count / len(dataset) * 100
        print(f"  {intent:15} : {count:5} ({pct:5.1f}%)")
    
    # Sample messages
    print("\n" + "=" * 50)
    print("SAMPLE MESSAGES")
    print("=" * 50)
    for intent in counts.keys():
        samples = [text for text, i in dataset if i == intent][:2]
        print(f"\n[{intent.upper()}]")
        for s in samples:
            print(f"  • {s[:80]}{'...' if len(s) > 80 else ''}")


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic SMS dataset")
    parser.add_argument("--samples", type=int, default=5000, help="Number of samples")
    parser.add_argument("--output", type=str, default="data", help="Output directory")
    parser.add_argument("--format", choices=["csv", "json", "both"], default="both")
    parser.add_argument("--stats", action="store_true", help="Print statistics")
    
    args = parser.parse_args()
    
    print(f"Generating {args.samples} SMS samples...")
    dataset = generate_dataset(num_samples=args.samples)
    
    save_dataset(dataset, args.output, args.format)
    
    if args.stats:
        print_statistics(dataset)
    
    print(f"\nDone! Generated {len(dataset)} samples.")


if __name__ == "__main__":
    main()
