"""
Synthetic SMS Dataset Generator
Generates realistic SMS messages for 5 intent categories:
- transactional: OTPs, bank alerts, payment confirmations
- promotional: Marketing offers, discounts, sales
- spam: Scams, phishing, lottery frauds
- personal: P2P messages, casual conversations
- service: Delivery updates, appointments, reminders
"""
import random
import json
import csv
import argparse
from pathlib import Path
from typing import List, Tuple
from datetime import datetime, timedelta

# Seed for reproducibility
random.seed(42)

# ============================================================================
# TEMPLATE COMPONENTS
# ============================================================================

# Indian names for personalization
FIRST_NAMES = [
    "Rahul", "Priya", "Amit", "Sneha", "Vikram", "Anjali", "Raj", "Neha",
    "Arjun", "Pooja", "Karan", "Divya", "Rohit", "Kavita", "Sanjay", "Meera",
    "Arun", "Nisha", "Vijay", "Ritu", "Suresh", "Anita", "Manoj", "Sunita"
]

BANKS = ["HDFC", "ICICI", "SBI", "Axis", "Kotak", "Yes Bank", "PNB", "BOB", "Canara", "Union"]
STORES = ["Amazon", "Flipkart", "Myntra", "Ajio", "Nykaa", "Croma", "Reliance Digital", "BigBasket", "DMart", "Tata Cliq"]
MERCHANTS = ["Swiggy", "Zomato", "Uber", "Ola", "PhonePe", "Google Pay", "Paytm", "MakeMyTrip", "BookMyShow", "PVR"]
AIRLINES = ["IndiGo", "Air India", "SpiceJet", "Vistara", "GoAir", "AirAsia"]
CATEGORIES = ["electronics", "fashion", "groceries", "beauty", "home", "sports", "books", "toys"]
BRANDS = ["Nike", "Adidas", "Samsung", "Apple", "Sony", "Boat", "OnePlus", "Xiaomi", "LG", "Philips"]
SERVICES = ["Netflix", "Amazon Prime", "Hotstar", "Spotify", "YouTube Premium", "Zee5", "SonyLiv"]
CRYPTO = ["Bitcoin", "Ethereum", "Dogecoin", "Shiba Inu", "Solana", "BNB", "XRP"]
CITIES = ["Mumbai", "Delhi", "Bangalore", "Chennai", "Hyderabad", "Pune", "Kolkata", "Ahmedabad"]

def random_otp():
    return str(random.randint(100000, 999999))

def random_amount():
    amounts = [49, 99, 149, 199, 299, 399, 499, 599, 799, 999, 1299, 1499, 1999, 2499, 2999, 4999, 7999, 9999, 14999, 24999, 49999]
    return random.choice(amounts)

def random_balance():
    return random.randint(1000, 500000)

def random_acc():
    return str(random.randint(1000, 9999))

def random_ref():
    return f"TXN{random.randint(100000000, 999999999)}"

def random_order_id():
    prefixes = ["ORD", "OD", "AMZ", "FLP", "MYN"]
    return f"{random.choice(prefixes)}{random.randint(100000, 999999)}"

def random_tracking():
    prefixes = ["AWB", "TRK", "SHIP"]
    return f"{random.choice(prefixes)}{random.randint(10000000, 99999999)}"

def random_date():
    d = datetime.now() + timedelta(days=random.randint(1, 30))
    formats = ["%d/%m/%Y", "%d %b %Y", "%d-%m-%Y", "%d %B"]
    return d.strftime(random.choice(formats))

def random_time():
    h = random.randint(6, 21)
    m = random.choice(["00", "15", "30", "45"])
    return f"{h}:{m}"

def random_discount():
    return random.choice([10, 15, 20, 25, 30, 40, 50, 60, 70, 80])

def random_url():
    domains = ["bit.ly", "tinyurl.com", "goo.gl", "t.co", "rb.gy"]
    return f"{random.choice(domains)}/{random.randint(100000, 999999)}"

def random_phone():
    return f"+91{random.randint(7000000000, 9999999999)}"

# ============================================================================
# TRANSACTIONAL TEMPLATES (OTPs, Bank Alerts, Payments)
# ============================================================================

TRANSACTIONAL_TEMPLATES = [
    # OTP Messages
    "Your OTP is {otp}. Valid for 10 minutes. Do not share with anyone.",
    "OTP for {bank} Net Banking login is {otp}. Valid for 3 minutes. Do not share.",
    "{otp} is your OTP for {merchant} transaction. Expires in 5 mins.",
    "Your verification code is {otp}. Use it to complete your {merchant} order.",
    "OTP: {otp}. For adding beneficiary to your {bank} account. Do not share.",
    "{otp} is your one-time password for {bank} credit card transaction of Rs.{amount}.",
    "Use {otp} to verify your mobile number on {merchant}. Valid for 10 min.",
    "Your {bank} OTP is {otp} for transaction of Rs.{amount} at {merchant}.",
    
    # Debit Alerts
    "INR {amount} debited from A/c XX{acc}. Available balance: INR {balance}. Ref: {ref}",
    "Rs.{amount} debited from {bank} A/c XX{acc} on {date}. Avl Bal: Rs.{balance}",
    "Alert: Rs.{amount} withdrawn from ATM. A/c XX{acc}. If not you, call 1800-XXX-XXXX",
    "{bank} Alert: Rs.{amount} debited from your account ending {acc}. UPI Ref: {ref}",
    "Your {bank} Debit Card XX{acc} has been used for Rs.{amount} at {merchant}.",
    "Transaction Alert: Rs.{amount} spent on {bank} Credit Card at {merchant}. Avl limit: Rs.{balance}",
    
    # Credit Alerts
    "INR {amount} credited to your account XX{acc}. UPI Ref: {ref}",
    "Payment of Rs.{amount} received from {name} via UPI. {bank} A/c XX{acc}.",
    "Rs.{amount} credited to your {bank} A/c XX{acc}. Cheque clearance. Bal: Rs.{balance}",
    "Salary credit: Rs.{amount} deposited to your {bank} account. Ref: {ref}",
    "Refund of Rs.{amount} from {merchant} credited to A/c XX{acc}. Ref: {ref}",
    "{bank}: Rs.{amount} credited to A/c XX{acc} via NEFT. Sender: {name}. Bal: Rs.{balance}",
    
    # Transfer Confirmations
    "Rs.{amount} transferred to {name}. A/c XX{acc}. New Bal: Rs.{balance}. Ref: {ref}",
    "You have sent Rs.{amount} to {name} via {bank} UPI. Ref: {ref}",
    "{bank}: Fund transfer of Rs.{amount} to {name} successful. Ref: {ref}",
    "IMPS transfer of Rs.{amount} to A/c ending {acc} successful. Ref: {ref}",
    
    # Bill Payments & EMI
    "Your {bank} credit card payment of Rs.{amount} is due on {date}.",
    "EMI of Rs.{amount} for {merchant} debited from {bank} A/c XX{acc}.",
    "Bill payment of Rs.{amount} to {merchant} successful. Ref: {ref}",
    "{bank}: Auto-debit of Rs.{amount} for {merchant} scheduled for {date}.",
    "Electricity bill of Rs.{amount} paid successfully via {bank}. Ref: {ref}",
    
    # Account Alerts
    "Your {bank} A/c XX{acc} statement for {date} is ready. Download from net banking.",
    "{bank}: Minimum balance alert. A/c XX{acc} balance is Rs.{balance}.",
    "Your {bank} Debit Card ending {acc} has been blocked as per your request.",
    "New login detected on your {bank} Net Banking from {city}. Not you? Call us.",
]

# ============================================================================
# PROMOTIONAL TEMPLATES (Offers, Discounts, Sales)
# ============================================================================

PROMOTIONAL_TEMPLATES = [
    # Discount Offers
    "FLAT {discount}% OFF on all {category}! Shop now at {store}. Use code: SAVE{discount}",
    "{store}: Get {discount}% OFF on your favorite {brand}! Limited time offer. Shop: {url}",
    "Exclusive for you! {discount}% cashback on your next purchase at {store}. Code: CASH{discount}",
    "Weekend special at {store}: Buy 1 Get 1 FREE on all {category}!",
    "{brand} Sale: Up to {discount}% off on all products. Only at {store}. {url}",
    
    # Festival Sales
    "Diwali Sale! Up to {discount}% off on {category}. Limited time offer. Shop: {url}",
    "Holi Special: Extra {discount}% off on {store}. Use code: HOLI{discount}",
    "Independence Day Sale! {discount}% off sitewide at {store}. {url}",
    "New Year Bonanza: Flat {discount}% off on everything at {store}!",
    "{store} Republic Day Sale: Up to {discount}% off + extra 10% bank discount!",
    
    # Flash Sales
    "Flash Sale LIVE! {discount}% off on {brand} for next 2 hours only. {store}",
    "Midnight Sale: Extra {discount}% off from 12AM-2AM. Only on {store}. {url}",
    "Lightning Deal: {brand} {category} at {discount}% off. Hurry, limited stock! {url}",
    "Last {discount} left! Grab {brand} at lowest price ever. {store}. {url}",
    
    # Rewards & Points
    "Congratulations! You've earned {amount} reward points at {store}. Redeem now!",
    "{name}, you have {amount} SuperCoins expiring soon. Use at {store}. {url}",
    "Unlock {discount}% bonus rewards on your next {store} purchase. Code: BONUS",
    "You're a {store} VIP! Enjoy exclusive {discount}% off on all orders.",
    
    # Free Delivery & Cashback
    "Free delivery on orders above Rs.{amount}. Shop now at {store}!",
    "Get Rs.{amount} cashback on your first {store} order. Use code: FIRST",
    "{merchant}: Flat Rs.{amount} off on orders above Rs.{balance}. Order now!",
    "No delivery charges on {store} orders this weekend. Shop: {url}",
    
    # Subscription & Premium
    "Unlock {store} Premium for just Rs.{amount}/month. Benefits worth Rs.{balance}!",
    "Your {service} subscription renewal: Get {discount}% off. Renew: {url}",
    "Join {store} membership: Free delivery + {discount}% extra off. Just Rs.{amount}/yr",
    
    # App Download
    "Download {store} app & get Rs.{amount} off on first order. {url}",
    "App exclusive: Extra {discount}% off only on {store} app. Download now!",
    "{store} app users get early access to {brand} sale. Download: {url}",
    
    # Generic Promo
    "Don't miss out! {brand} is now {discount}% off at {store}. Shop: {url}",
    "Trending now: {brand} {category} at never-before prices. {store}. {url}",
    "{store} End of Season Sale: Up to {discount}% off. Shop: {url}",
    "Last chance! {discount}% off expires today. Use code: LAST. {store}",
    "Big Saving Days at {store}! Up to {discount}% off on {brand}. {url}",
]

# ============================================================================
# SPAM TEMPLATES (Scams, Phishing, Lottery Frauds)
# ============================================================================

SPAM_TEMPLATES = [
    # Lottery/Prize Scams
    "URGENT: You have won Rs.{amount} in lottery! Click {url} to claim NOW!",
    "Congratulations! Your number selected for Rs.{amount} prize. Call {phone} immediately",
    "WINNER! You won iPhone 15 + Rs.{amount}. Claim before {date}: {url}",
    "Your mobile number won Rs.{amount} in lucky draw! WhatsApp {phone} to claim.",
    "BREAKING: You are our 10000th visitor! Win Rs.{amount}. Click: {url}",
    "FREE iPhone 15 Pro! You are our lucky winner today. Claim: {url}",
    "Lottery Result: Your ticket won Rs.{amount}. Verify: {url}. Expires today!",
    
    # Loan Scams
    "LOAN APPROVED! Get Rs.{amount} in 1 hour. No documents required. Click: {url}",
    "Instant loan Rs.{amount}! No CIBIL check. Low interest. Apply: {url}",
    "Personal Loan upto Rs.{amount} at 0% interest. Pre-approved for you. {url}",
    "Need cash? Get Rs.{amount} loan in 5 mins. No paperwork. WhatsApp: {phone}",
    "URGENT: Your loan of Rs.{amount} approved. Verify Aadhaar: {url}",
    
    # Job/Income Scams
    "Work from home and earn Rs.{amount}/day. JOIN NOW: {url}",
    "Earn Rs.{amount} daily from your phone! Simple typing job. Contact: {phone}",
    "HIRING NOW: Rs.{amount}/month from home. No experience needed. {url}",
    "Data entry job: Earn Rs.{amount} per hour. Start today: {url}",
    "Part time job: Rs.{amount} weekly guaranteed. WhatsApp resume: {phone}",
    
    # KYC/Account Scams
    "Your KYC is expiring! Update immediately or account will be blocked: {url}",
    "ALERT: Your {bank} account will be suspended. Update PAN now: {url}",
    "Urgent: Complete KYC for {bank} A/c XX{acc} or face deactivation. {url}",
    "Your Aadhaar not linked with {bank}. Link now to avoid blocking: {url}",
    "FINAL WARNING: {bank} account blocked. Verify identity: {url}",
    
    # Crypto/Investment Scams
    "BITCOIN opportunity! Invest Rs.{amount} and get 10X returns. WhatsApp: {phone}",
    "{crypto} going 100X! Limited slots. Invest now: {url}",
    "Earn Rs.{amount} daily from crypto trading. Join our group: {url}",
    "GUARANTEED returns! Invest Rs.{amount} in {crypto}. Contact: {phone}",
    "Stock tip: Buy XYZ today, 500% profit guaranteed. WhatsApp: {phone}",
    
    # Utility Scams
    "FINAL WARNING: Your electricity will be disconnected today. Pay now: {url}",
    "Your {bank} UPI is blocked due to security. Reactivate: {url}",
    "FASTAG suspended: Update KYC immediately at {url} to avoid toll issues.",
    "Your SIM will be blocked in 24hrs. Verify Aadhaar: {url}",
    "Gas connection cancelled. Re-register urgently: {url}",
    
    # Government Scheme Scams
    "GOVT SCHEME: Get Rs.{amount} in your account. Apply: {url}",
    "PM Yojana: Rs.{amount} free for all. Register with Aadhaar: {url}",
    "Income Tax Refund of Rs.{amount} pending. Claim: {url}",
    "EPFO Alert: Rs.{amount} pending in your account. Withdraw: {url}",
    
    # Modern Scams (AI, Social Media)
    "ChatGPT is paying users! Earn Rs.{amount}/hour. Join: {url}",
    "Instagram followers! Get {amount}K followers FREE: {url}",
    "AI INCOME: Let robots earn Rs.{amount}/day for you. Start: {url}",
    "YouTube monetization! Earn Rs.{amount}/video. Join: {url}",
    "DREAM11: You won Rs.{amount}! Withdraw now: {url}",
    "NFT GIVEAWAY: Free NFT worth Rs.{amount}! Claim: {url}",
]

# ============================================================================
# PERSONAL TEMPLATES (P2P, Casual)
# ============================================================================

PERSONAL_TEMPLATES = [
    # Greetings
    "Hey! How are you doing? Long time no see!",
    "Hi {name}! Hope you're doing well.",
    "Hello! What's up? Been thinking about you.",
    "Hey {name}, are you free today?",
    "Hi! How was your day?",
    "Hey there! Miss you!",
    
    # Plans & Invitations
    "Are you free for dinner tonight?",
    "Let's meet for coffee this weekend?",
    "Party at my place on {date}. You're coming right?",
    "Movie plan for tomorrow? Let me know.",
    "Lunch at {time}? Same place as last time.",
    "Can you come over today evening?",
    "Weekend trip to {city}? Let's plan!",
    "{name}'s birthday party on {date}. Don't forget!",
    
    # Acknowledgments
    "Thanks for yesterday, had a great time!",
    "Thank you so much for your help!",
    "Got it, thanks!",
    "Okay, no problem.",
    "Sure, will do.",
    "Thanks {name}! Really appreciate it.",
    "Got your message. Will reply soon.",
    
    # Requests
    "Can you call me when you're free?",
    "Please share the photos from yesterday.",
    "Send me the address.",
    "Can you pick me up from {city} station?",
    "Need a favor, call me.",
    "Please bring the documents tomorrow.",
    "Can you help me with something?",
    
    # Status Updates
    "Reached home safely. Good night!",
    "Running late, will be there in 20 mins.",
    "On my way!",
    "Just left office.",
    "Stuck in traffic. Starting late.",
    "Reached {city}. Will call you later.",
    "At the airport. Flight is on time.",
    
    # Casual Conversation
    "Did you watch the match yesterday?",
    "What are you doing?",
    "Bored at home. What's up with you?",
    "Just saw your Instagram post. Nice pic!",
    "Remember {name} from college? Met him today!",
    "Guess what happened today!",
    "Need to tell you something. Call when free.",
    
    # Family Messages
    "Mom is asking when you're coming home.",
    "Dad called, call him back.",
    "How is everyone at home?",
    "Take care of yourself.",
    "Did you eat?",
    "Drink water, stay hydrated!",
    
    # Short Responses
    "Ok",
    "Okay!",
    "Yes",
    "No",
    "Sure",
    "Done",
    "Coming",
    "Wait",
    "Later",
    "Busy now",
    "Hmm",
    "Haha",
    "Lol",
    "K",
    "👍",
]

# ============================================================================
# SERVICE TEMPLATES (Delivery, Appointments, Reminders)
# ============================================================================

SERVICE_TEMPLATES = [
    # Delivery Updates
    "Your order #{order_id} has been shipped. Track: {url}",
    "Out for delivery: Your {store} order will arrive today by {time}.",
    "Package delivered! Your order #{order_id} was delivered to {city}.",
    "Delivery update: Your package is at the nearest hub. Expected delivery: {date}",
    "Your {store} order #{order_id} is packed and will ship tomorrow.",
    "{merchant} order #{order_id}: Delivery rescheduled to {date} due to address issue.",
    "Your return pickup for order #{order_id} is scheduled for {date}.",
    "Tracking #{tracking}: Your shipment has reached {city}.",
    
    # Appointment Reminders
    "Reminder: Your appointment with Dr. {name} is scheduled for {date} at {time}.",
    "Appointment confirmed: {merchant} on {date} at {time}. Location: {city}",
    "Your {merchant} appointment is tomorrow at {time}. Reply YES to confirm.",
    "Dental checkup reminder: {date} at {time}. Clinic: {city}. Don't forget!",
    "Service appointment: Your car is scheduled for service on {date} at {time}.",
    
    # Subscription & Renewals
    "Your {service} subscription will renew on {date}. Manage: {url}",
    "Reminder: {service} subscription expiring on {date}. Renew to continue.",
    "{service} payment of Rs.{amount} due on {date}. Auto-debit enabled.",
    "Your {store} membership expires on {date}. Renew for Rs.{amount}/year.",
    
    # Travel & Transport
    "Your {airline} flight {ref} is on time. Departure: {time} from {city}.",
    "Flight update: {airline} {ref} delayed by 30 mins. New departure: {time}",
    "Your Uber is arriving in 3 mins. {name} - Vehicle: ABC-{acc}",
    "Ola ride booked. Driver {name} will arrive in 5 mins. OTP: {otp}",
    "Train PNR {ref}: Confirmed. Coach S5, Seat 42. Departure: {date} {time}",
    "{airline} Web check-in open for flight {ref}. Check-in: {url}",
    
    # Bill Reminders
    "Electricity bill of Rs.{amount} due on {date}. Pay now: {url}",
    "Mobile bill reminder: Rs.{amount} due by {date}. Recharge: {url}",
    "Broadband bill of Rs.{amount} generated. Due: {date}. Pay: {url}",
    "Credit card bill: Rs.{amount} due on {date}. Min due: Rs.{balance}",
    "Insurance premium of Rs.{amount} due on {date}. Policy: {ref}",
    
    # Feedback & Surveys
    "How was your recent experience at {store}? Rate us: {url}",
    "Feedback request: How was your {merchant} order? Take 30 sec survey: {url}",
    "Your opinion matters! Rate your {airline} flight experience: {url}",
    "How was Dr. {name}'s consultation? Share feedback: {url}",
    
    # Notifications
    "Your {bank} e-statement for {date} is ready. Download: {url}",
    "{store}: Your wishlist item is back in stock! Shop: {url}",
    "Price drop alert! {brand} {category} now at Rs.{amount}. {url}",
    "New episode of your favorite show is now streaming on {service}!",
    "{merchant} app update available. Update for better experience.",
    
    # Government Services
    "Your Aadhaar update request has been submitted. Track: {url}",
    "Passport application status: Under review. Application: {ref}",
    "Driving license renewal: Appointment on {date} at {time}. RTO: {city}",
    "Voter ID application received. Reference: {ref}. Track: {url}",
]

# ============================================================================
# GENERATOR FUNCTIONS
# ============================================================================

def fill_template(template: str) -> str:
    """Fill template placeholders with random values."""
    replacements = {
        "{otp}": random_otp(),
        "{amount}": str(random_amount()),
        "{balance}": str(random_balance()),
        "{acc}": random_acc(),
        "{ref}": random_ref(),
        "{order_id}": random_order_id(),
        "{tracking}": random_tracking(),
        "{date}": random_date(),
        "{time}": random_time(),
        "{discount}": str(random_discount()),
        "{url}": random_url(),
        "{phone}": random_phone(),
        "{name}": random.choice(FIRST_NAMES),
        "{bank}": random.choice(BANKS),
        "{store}": random.choice(STORES),
        "{merchant}": random.choice(MERCHANTS),
        "{airline}": random.choice(AIRLINES),
        "{category}": random.choice(CATEGORIES),
        "{brand}": random.choice(BRANDS),
        "{service}": random.choice(SERVICES),
        "{crypto}": random.choice(CRYPTO),
        "{city}": random.choice(CITIES),
    }
    
    result = template
    for placeholder, value in replacements.items():
        result = result.replace(placeholder, value)
    
    return result


def generate_samples(templates: List[str], count: int) -> List[str]:
    """Generate specified number of samples from templates."""
    samples = []
    for _ in range(count):
        template = random.choice(templates)
        samples.append(fill_template(template))
    return samples


def generate_dataset(
    total_samples: int = 5000,
    distribution: dict = None
) -> List[Tuple[str, str]]:
    """
    Generate balanced dataset with specified distribution.
    
    Default distribution:
    - transactional: 25%
    - promotional: 25%
    - spam: 20%
    - personal: 15%
    - service: 15%
    """
    if distribution is None:
        distribution = {
            "transactional": 0.25,
            "promotional": 0.25,
            "spam": 0.20,
            "personal": 0.15,
            "service": 0.15
        }
    
    templates_map = {
        "transactional": TRANSACTIONAL_TEMPLATES,
        "promotional": PROMOTIONAL_TEMPLATES,
        "spam": SPAM_TEMPLATES,
        "personal": PERSONAL_TEMPLATES,
        "service": SERVICE_TEMPLATES,
    }
    
    dataset = []
    
    for intent, ratio in distribution.items():
        count = int(total_samples * ratio)
        templates = templates_map[intent]
        samples = generate_samples(templates, count)
        
        for text in samples:
            dataset.append((text, intent))
    
    # Shuffle dataset
    random.shuffle(dataset)
    
    return dataset


def save_dataset(
    dataset: List[Tuple[str, str]],
    output_dir: str = "data",
    train_ratio: float = 0.8
):
    """Save dataset to CSV files (train/test split)."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # Split into train/test
    split_idx = int(len(dataset) * train_ratio)
    train_data = dataset[:split_idx]
    test_data = dataset[split_idx:]
    
    # Save train set
    train_file = output_path / "train.csv"
    with open(train_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["text", "intent"])
        writer.writerows(train_data)
    
    # Save test set
    test_file = output_path / "test.csv"
    with open(test_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["text", "intent"])
        writer.writerows(test_data)
    
    # Save full dataset
    full_file = output_path / "sms_intent_dataset.csv"
    with open(full_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["text", "intent"])
        writer.writerows(dataset)
    
    # Print statistics
    print(f"Dataset generated successfully!")
    print(f"  Total samples: {len(dataset)}")
    print(f"  Training set: {len(train_data)} ({train_file})")
    print(f"  Test set: {len(test_data)} ({test_file})")
    print(f"  Full dataset: {full_file}")
    
    # Print class distribution
    print(f"\nClass distribution:")
    intent_counts = {}
    for _, intent in dataset:
        intent_counts[intent] = intent_counts.get(intent, 0) + 1
    for intent, count in sorted(intent_counts.items()):
        print(f"  {intent}: {count} ({count/len(dataset)*100:.1f}%)")
    
    return train_file, test_file


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic SMS dataset")
    parser.add_argument("--samples", type=int, default=5000, help="Total number of samples")
    parser.add_argument("--output", type=str, default="data", help="Output directory")
    parser.add_argument("--train-ratio", type=float, default=0.8, help="Train/test split ratio")
    
    args = parser.parse_args()
    
    print(f"Generating {args.samples} SMS samples...")
    dataset = generate_dataset(total_samples=args.samples)
    save_dataset(dataset, output_dir=args.output, train_ratio=args.train_ratio)


if __name__ == "__main__":
    main()
