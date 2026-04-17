#!/bin/bash
set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

MODEL_SERVER_URL="${MODEL_SERVER_URL:-http://localhost:8000}"
DRIFT_DETECTOR_URL="${DRIFT_DETECTOR_URL:-http://localhost:8001}"
ACTION_ENGINE_URL="${ACTION_ENGINE_URL:-http://localhost:8002}"

echo -e "${BLUE}╔═══════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║      SMS Intent Classification - Drift Monitoring Demo    ║${NC}"
echo -e "${BLUE}╚═══════════════════════════════════════════════════════════╝${NC}"

# Sample SMS messages for each category
declare -a TRANSACTIONAL_SMS=(
    "Your OTP is 847291. Valid for 10 minutes. Do not share with anyone."
    "INR 2500 debited from A/c XX4521. Available balance: INR 45000. Ref: TXN928374651"
    "Payment of Rs.999 received from Rahul via UPI. Ref: TXN182736455"
)

declare -a PROMOTIONAL_SMS=(
    "FLAT 50% OFF on all electronics! Shop now at Croma. Use code: SAVE50"
    "Diwali Sale! Up to 70% off on fashion. Limited time offer. Shop: bit.ly/xyz123"
    "Weekend special: Free delivery on orders above Rs.499. Order now!"
)

declare -a SPAM_SMS=(
    "URGENT: You have won Rs.50000 in lottery! Click bit.ly/claim NOW!"
    "LOAN APPROVED! Get Rs.500000 in 1 hour. No documents. Click: bit.ly/loan"
    "Your KYC is expiring! Update immediately or account will be blocked: bit.ly/kyc"
)

declare -a PERSONAL_SMS=(
    "Hey! How are you doing? Long time no see!"
    "Hi, are you free for dinner tonight?"
    "Thanks for yesterday, had a great time!"
)

declare -a SERVICE_SMS=(
    "Your order #847291 has been shipped. Track: bit.ly/track123"
    "Reminder: Your appointment with Dr. Sharma is scheduled for 15/12/2024 at 10:30"
    "Delivery update: Your package will arrive today between 2-5 PM"
)

# Check services are running
check_services() {
    echo -e "\n${YELLOW}Checking services...${NC}"
    
    if ! curl -s "$MODEL_SERVER_URL/health" > /dev/null 2>&1; then
        echo -e "${RED}✗ Model server not reachable at $MODEL_SERVER_URL${NC}"
        echo "  Run ./scripts/setup.sh first"
        exit 1
    fi
    echo -e "${GREEN}✓ Model server is healthy${NC}"
    
    if ! curl -s "$DRIFT_DETECTOR_URL/health" > /dev/null 2>&1; then
        echo -e "${RED}✗ Drift detector not reachable at $DRIFT_DETECTOR_URL${NC}"
        exit 1
    fi
    echo -e "${GREEN}✓ Drift detector is healthy${NC}"
    
    if ! curl -s "$ACTION_ENGINE_URL/health" > /dev/null 2>&1; then
        echo -e "${RED}✗ Action engine not reachable at $ACTION_ENGINE_URL${NC}"
        exit 1
    fi
    echo -e "${GREEN}✓ Action engine is healthy${NC}"
}

# Send SMS for classification
send_sms() {
    local sms_text="$1"
    local response
    response=$(curl -s -X POST "$MODEL_SERVER_URL/predict" \
        -H "Content-Type: application/json" \
        -d "{\"text\": \"$sms_text\"}")
    echo "$response"
}

# Run traffic phase with specific SMS distribution
run_phase() {
    local phase_name=$1
    local mode=$2
    local duration=$3
    local rps=$4
    
    echo -e "\n${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${CYAN}Phase: $phase_name${NC}"
    echo -e "${CYAN}Mode: $mode | Duration: ${duration}s | RPS: $rps${NC}"
    echo -e "${CYAN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    
    local interval=$(python3 -c "print(1.0 / $rps)")
    local end_time=$((SECONDS + duration))
    local count=0
    
    while [ $SECONDS -lt $end_time ]; do
        local sms_text
        local category
        
        # Select SMS based on mode
        case $mode in
            normal)
                # Balanced distribution
                local r=$((RANDOM % 100))
                if [ $r -lt 35 ]; then
                    category="transactional"
                    sms_text="${TRANSACTIONAL_SMS[$((RANDOM % ${#TRANSACTIONAL_SMS[@]}))]}"
                elif [ $r -lt 60 ]; then
                    category="promotional"
                    sms_text="${PROMOTIONAL_SMS[$((RANDOM % ${#PROMOTIONAL_SMS[@]}))]}"
                elif [ $r -lt 70 ]; then
                    category="spam"
                    sms_text="${SPAM_SMS[$((RANDOM % ${#SPAM_SMS[@]}))]}"
                elif [ $r -lt 85 ]; then
                    category="personal"
                    sms_text="${PERSONAL_SMS[$((RANDOM % ${#PERSONAL_SMS[@]}))]}"
                else
                    category="service"
                    sms_text="${SERVICE_SMS[$((RANDOM % ${#SERVICE_SMS[@]}))]}"
                fi
                ;;
            spam_spike)
                # Heavy spam
                local r=$((RANDOM % 100))
                if [ $r -lt 60 ]; then
                    category="spam"
                    sms_text="${SPAM_SMS[$((RANDOM % ${#SPAM_SMS[@]}))]}"
                elif [ $r -lt 80 ]; then
                    category="promotional"
                    sms_text="${PROMOTIONAL_SMS[$((RANDOM % ${#PROMOTIONAL_SMS[@]}))]}"
                else
                    category="transactional"
                    sms_text="${TRANSACTIONAL_SMS[$((RANDOM % ${#TRANSACTIONAL_SMS[@]}))]}"
                fi
                ;;
            promo_drift)
                # Promotional spike
                local r=$((RANDOM % 100))
                if [ $r -lt 55 ]; then
                    category="promotional"
                    sms_text="${PROMOTIONAL_SMS[$((RANDOM % ${#PROMOTIONAL_SMS[@]}))]}"
                elif [ $r -lt 75 ]; then
                    category="spam"
                    sms_text="${SPAM_SMS[$((RANDOM % ${#SPAM_SMS[@]}))]}"
                else
                    category="transactional"
                    sms_text="${TRANSACTIONAL_SMS[$((RANDOM % ${#TRANSACTIONAL_SMS[@]}))]}"
                fi
                ;;
        esac
        
        local response
        response=$(send_sms "$sms_text")
        count=$((count + 1))
        
        # Log every 10th request
        if [ $((count % 10)) -eq 0 ]; then
            local pred=$(echo "$response" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f\"intent={d['intent']}, conf={d['confidence']:.2f}\")" 2>/dev/null || echo "error")
            local text_preview="${sms_text:0:40}..."
            echo -e "  [${count}] ${category} → ${pred}"
            echo -e "       \"${text_preview}\""
        fi
        
        sleep "$interval"
    done
    
    # Check drift status
    echo -e "\n${YELLOW}Drift check after phase:${NC}"
    curl -s "$DRIFT_DETECTOR_URL/check" | python3 -c "
import sys, json
d = json.load(sys.stdin)
alerts = d.get('alerts', [])
if alerts:
    for a in alerts:
        print(f\"  ⚠️  {a['type']}: {a.get('feature', 'model')} - {a['metric']}={a['value']:.4f} (threshold={a['threshold']})\")
else:
    print('  ✓ No drift detected')
" 2>/dev/null || echo "  Error checking drift"
}

# Run the full demo
run_demo() {
    echo -e "\n${GREEN}Starting SMS intent classification drift demo...${NC}"
    echo -e "Watch the Grafana dashboard at ${YELLOW}http://localhost:3000${NC}"
    echo -e "Navigate to: Dashboards → MLOps Drift Monitoring"
    echo ""
    read -p "Press Enter to start the demo..."
    
    # Phase 1: Normal traffic
    run_phase "Normal Baseline (balanced SMS types)" "normal" 45 2
    
    # Phase 2: Promotional drift (like Diwali sale)
    run_phase "Promotional Drift (sale season simulation)" "promo_drift" 40 2
    
    # Phase 3: Spam spike (attack simulation)
    run_phase "Spam Spike (attack simulation - alerts expected)" "spam_spike" 35 3
    
    # Phase 4: Return to normal
    run_phase "Recovery - Back to Normal" "normal" 30 2
    
    # Final summary
    #
    echo -e "\n"
    echo -e "${BLUE}   ╔═══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}   ║                    Demo Complete!                         ║${NC}"
    echo -e "${BLUE}   ╚═══════════════════════════════════════════════════════════╝${NC}"
    
    echo -e "\n${GREEN}Action Engine History:${NC}"
    curl -s "$ACTION_ENGINE_URL/history/actions?limit=10" | python3 -c "
import sys, json
d = json.load(sys.stdin)
actions = d.get('actions', [])
if actions:
    for a in actions:
        print(f\"  • {a['timestamp']}: {a['action_type']} (triggered by {a['triggered_by']})\")
else:
    print('  No automated actions were taken')
" 2>/dev/null || echo "  Error fetching history"
    
    echo -e "\n${GREEN}View full results in Grafana:${NC}"
    echo -e "  ${YELLOW}http://localhost:3000/d/mlops-drift${NC}"
}

# Quick test mode
quick_test() {
    echo -e "\n${YELLOW}Running quick SMS classification test...${NC}"
    
    declare -A test_messages=(
        ["transactional"]="Your OTP is 582910. Valid for 5 minutes. Do not share."
        ["promotional"]="MEGA SALE! 70% off on all products. Shop now at bit.ly/sale"
        ["spam"]="URGENT: You won Rs.100000! Claim now at bit.ly/winner"
        ["personal"]="Hey, are you coming to the party tonight?"
        ["service"]="Your Amazon order #12345 will be delivered today by 6 PM"
    )
    
    for category in "${!test_messages[@]}"; do
        sms="${test_messages[$category]}"
        echo -e "\n${CYAN}Testing $category:${NC}"
        echo -e "  SMS: \"$sms\""
        response=$(send_sms "$sms")
        echo "$response" | python3 -c "
import sys, json
d = json.load(sys.stdin)
print(f\"  Result: intent={d['intent']}, confidence={d['confidence']:.2f}\")
print(f\"  Features: msg_length={d['features']['msg_length']}, url_count={d['features']['url_count']}\")
" 2>/dev/null || echo "  Error"
        sleep 0.5
    done
    
    echo -e "\n${GREEN}Drift check:${NC}"
    curl -s "$DRIFT_DETECTOR_URL/check" | python3 -m json.tool 2>/dev/null || echo "Error"
}

# Main
main() {
    local mode="${1:-demo}"
    
    check_services
    
    case $mode in
        demo)
            run_demo
            ;;
        quick)
            quick_test
            ;;
        *)
            echo "Usage: $0 [demo|quick]"
            echo "  demo  - Full SMS drift demo (default)"
            echo "  quick - Quick SMS classification test"
            exit 1
            ;;
    esac
}

main "$@"
