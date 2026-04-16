#!/bin/bash
set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${YELLOW}Cleaning up MLOps Drift Demo...${NC}"

# Delete Kind cluster
if kind get clusters 2>/dev/null | grep -q "mlops-drift-demo"; then
    echo -e "Deleting Kind cluster..."
    kind delete cluster --name mlops-drift-demo
    echo -e "${GREEN}✓ Cluster deleted${NC}"
else
    echo -e "Cluster 'mlops-drift-demo' not found"
fi

# Remove Docker images (optional)
read -p "Remove Docker images? [y/N] " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    for img in model-server drift-detector action-engine traffic-generator; do
        docker rmi "$img:latest" 2>/dev/null || true
    done
    echo -e "${GREEN}✓ Images removed${NC}"
fi

echo -e "\n${GREEN}Cleanup complete!${NC}"
