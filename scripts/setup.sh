#!/bin/bash
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

echo -e "${BLUE}╔═══════════════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║       MLOps Drift Monitoring Demo - Setup Script          ║${NC}"
echo -e "${BLUE}╚═══════════════════════════════════════════════════════════╝${NC}"

# Check prerequisites
check_prerequisites() {
    echo -e "\n${YELLOW}Checking prerequisites...${NC}"
    
    local missing=()
    
    command -v docker >/dev/null 2>&1 || missing+=("docker")
    command -v kind >/dev/null 2>&1 || missing+=("kind")
    command -v kubectl >/dev/null 2>&1 || missing+=("kubectl")
    
    if [ ${#missing[@]} -ne 0 ]; then
        echo -e "${RED}Missing required tools: ${missing[*]}${NC}"
        echo "Please install them before running this script."
        exit 1
    fi
    
    echo -e "${GREEN}✓ All prerequisites met${NC}"
}

# Create Kind cluster
create_cluster() {
    echo -e "\n${YELLOW}Creating Kind cluster...${NC}"
    
    if kind get clusters 2>/dev/null | grep -q "mlops-drift-demo"; then
        echo -e "${YELLOW}Cluster 'mlops-drift-demo' already exists. Deleting...${NC}"
        kind delete cluster --name mlops-drift-demo
    fi
    
    kind create cluster --config "$PROJECT_DIR/kind-config.yaml"
    
    echo -e "${GREEN}✓ Kind cluster created${NC}"
}

# Build Docker images
build_images() {
    echo -e "\n${YELLOW}Building Docker images...${NC}"
    
    local services=("model-server" "drift-detector" "action-engine" "traffic-generator")
    
    for service in "${services[@]}"; do
        echo -e "Building ${BLUE}$service${NC}..."
        docker build -t "$service:latest" "$PROJECT_DIR/services/$service"
    done
    
    echo -e "${GREEN}✓ All images built${NC}"
}

# Load images into Kind
load_images() {
    echo -e "\n${YELLOW}Loading images into Kind cluster...${NC}"
    
    local services=("model-server" "drift-detector" "action-engine" "traffic-generator")
    
    for service in "${services[@]}"; do
        echo -e "Loading ${BLUE}$service${NC}..."
        kind load docker-image "$service:latest" --name mlops-drift-demo
    done
    
    echo -e "${GREEN}✓ All images loaded${NC}"
}

# Deploy infrastructure
deploy_infrastructure() {
    echo -e "\n${YELLOW}Deploying infrastructure...${NC}"
    
    # Create namespace and Redis
    kubectl apply -f "$PROJECT_DIR/k8s/base/redis.yaml"
    
    # Wait for Redis
    echo "Waiting for Redis to be ready..."
    kubectl wait --for=condition=available --timeout=120s deployment/redis -n mlops-demo
    
    echo -e "${GREEN}✓ Infrastructure deployed${NC}"
}

# Deploy monitoring stack
deploy_monitoring() {
    echo -e "\n${YELLOW}Deploying monitoring stack...${NC}"
    
    kubectl apply -f "$PROJECT_DIR/k8s/monitoring/prometheus.yaml"
    kubectl apply -f "$PROJECT_DIR/k8s/monitoring/grafana.yaml"
    
    # Wait for deployments
    echo "Waiting for Prometheus to be ready..."
    kubectl wait --for=condition=available --timeout=120s deployment/prometheus -n mlops-demo
    
    echo "Waiting for Grafana to be ready..."
    kubectl wait --for=condition=available --timeout=120s deployment/grafana -n mlops-demo
    
    echo -e "${GREEN}✓ Monitoring stack deployed${NC}"
}

# Deploy applications
deploy_applications() {
    echo -e "\n${YELLOW}Deploying applications...${NC}"
    
    kubectl apply -f "$PROJECT_DIR/k8s/apps/model-server.yaml"
    kubectl apply -f "$PROJECT_DIR/k8s/apps/drift-detector.yaml"
    kubectl apply -f "$PROJECT_DIR/k8s/apps/action-engine.yaml"
    
    # Wait for deployments
    echo "Waiting for model-server to be ready..."
    kubectl wait --for=condition=available --timeout=120s deployment/model-server -n mlops-demo
    
    echo "Waiting for drift-detector to be ready..."
    kubectl wait --for=condition=available --timeout=120s deployment/drift-detector -n mlops-demo
    
    echo "Waiting for action-engine to be ready..."
    kubectl wait --for=condition=available --timeout=120s deployment/action-engine -n mlops-demo
    
    echo -e "${GREEN}✓ Applications deployed${NC}"
}

# Print access info
print_access_info() {
    echo -e "\n${BLUE}╔═══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║                   Deployment Complete!                     ║${NC}"
    echo -e "${BLUE}╚═══════════════════════════════════════════════════════════╝${NC}"
    
    echo -e "\n${GREEN}Access URLs:${NC}"
    echo -e "  • Grafana Dashboard:  ${YELLOW}http://localhost:3000${NC} (admin/admin)"
    echo -e "  • Prometheus:         ${YELLOW}http://localhost:9090${NC}"
    echo -e "  • Model Server API:   ${YELLOW}http://localhost:8000${NC}"
    echo -e "  • Drift Detector API: ${YELLOW}http://localhost:8001${NC}"
    echo -e "  • Action Engine API:  ${YELLOW}http://localhost:8002${NC}"
    
    echo -e "\n${GREEN}Quick Commands:${NC}"
    echo -e "  • View pods:          ${BLUE}kubectl get pods -n mlops-demo${NC}"
    echo -e "  • View logs:          ${BLUE}kubectl logs -f deployment/model-server -n mlops-demo${NC}"
    echo -e "  • Run traffic demo:   ${BLUE}./scripts/run-demo.sh${NC}"
    echo -e "  • Manual prediction:  ${BLUE}curl -X POST http://localhost:8000/predict -H 'Content-Type: application/json' -d '{\"features\": [150, 14, 3, 25]}'${NC}"
    echo -e "  • Check drift:        ${BLUE}curl http://localhost:8001/check${NC}"
    
    echo -e "\n${GREEN}Grafana Dashboard:${NC}"
    echo -e "  Open ${YELLOW}http://localhost:3000${NC} and navigate to:"
    echo -e "  Dashboards → MLOps Drift Monitoring"
}

# Main
main() {
    check_prerequisites
    create_cluster
    build_images
    load_images
    deploy_infrastructure
    deploy_monitoring
    deploy_applications
    print_access_info
}

main "$@"
