# MLOps Drift Monitoring Demo

A complete MLOps system demonstrating automated drift detection and remediation on Kubernetes, using **SMS intent classification** as the example model.

## SMS Intent Classification

The demo uses an SMS intent classifier that categorizes messages into 5 intents:

| Intent | Description | Example |
|--------|-------------|---------|
| **Transactional** | OTPs, bank alerts, payment confirmations | "Your OTP is 847291. Valid for 10 min." |
| **Promotional** | Marketing offers, discounts, sales | "FLAT 50% OFF! Use code SAVE50" |
| **Spam** | Scams, phishing, unwanted messages | "You won Rs.50000! Click to claim" |
| **Personal** | Person-to-person messages | "Hey! How are you doing?" |
| **Service** | Delivery updates, appointments | "Your order has been shipped" |

### Drift Scenarios Demonstrated

| Scenario | Description | What Changes |
|----------|-------------|--------------|
| **Normal** | Balanced distribution | ~35% transactional, 25% promo, 10% spam |
| **Promotional Spike** | Sale season (Diwali, Christmas) | Promo jumps to 55%, triggers data drift |
| **Spam Attack** | Sudden spam increase | Spam increases to 60%, triggers alerts |
| **Concept Drift** | New spam patterns | Crypto/AI scams model hasn't seen |

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           INFERENCE LAYER                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │    SMS      │  │   Feature   │  │   Intent    │  │   Ground    │    │
│  │  Ingestion  │  │  Extractor  │  │  Classifier │  │   Truth     │    │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘    │
└─────────┼────────────────┼────────────────┼────────────────┼───────────┘
          │                │                │                │
          ▼                ▼                ▼                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│              FEATURE STORE / PREDICTION LOG (Redis Streams)             │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                        DRIFT DETECTION LAYER                            │
│  ┌─────────────────┐  ┌──────────────────┐  ┌─────────────────────┐    │
│  │   Data Drift    │  │  Concept Drift   │  │    Performance      │    │
│  │   PSI, KS-test  │  │  ADWIN, DDM      │  │    Monitoring       │    │
│  └────────┬────────┘  └────────┬─────────┘  └──────────┬──────────┘    │
└───────────┼────────────────────┼───────────────────────┼───────────────┘
            │                    │                       │
            ▼                    ▼                       ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      OBSERVABILITY + ALERTING                           │
│  ┌──────────────────────┐  ┌─────────────┐  ┌─────────────────────┐    │
│  │ Prometheus + Grafana │─▶│ Alertmanager│─▶│   Action Engine     │    │
│  └──────────────────────┘  └─────────────┘  └──────────┬──────────┘    │
└────────────────────────────────────────────────────────┼───────────────┘
                                                         │
                                                         ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      AUTOMATED REMEDIATION                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │   Retrain   │  │   Rollback  │  │   Traffic   │  │    Scale    │    │
│  │   Trigger   │  │   Model     │  │    Shift    │  │    Pods     │    │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘    │
└─────────────────────────────────────────────────────────────────────────┘
```

## Components

| Component | Description | Port |
|-----------|-------------|------|
| **Model Server** | SMS intent classification (FastAPI) | 8000 |
| **Drift Detector** | PSI, KS-test, accuracy monitoring | 8001 |
| **Action Engine** | Automated remediation (retrain, rollback, scale) | 8002 |
| **Redis** | Prediction log (Redis Streams) | 6379 |
| **Prometheus** | Metrics collection | 9090 |
| **Grafana** | Drift monitoring dashboard | 3000 |

## Features Monitored for Drift

| Feature | Description | Baseline |
|---------|-------------|----------|
| `msg_length` | Character count | μ=85, σ=40 |
| `word_count` | Word count | μ=15, σ=8 |
| `numeric_ratio` | % of numeric chars | μ=0.08, σ=0.05 |
| `special_char_ratio` | % of special chars | μ=0.03, σ=0.02 |
| `uppercase_ratio` | % of uppercase | μ=0.15, σ=0.10 |
| `url_count` | Number of URLs | μ=0.3, σ=0.5 |
| `has_phone` | Contains phone number | μ=0.25 |

## Drift Detection Algorithms

### Data Drift
- **PSI (Population Stability Index)**: Measures distribution shift between baseline and current data
- **KS-test (Kolmogorov-Smirnov)**: Non-parametric test for distribution equality

### Concept Drift
- **Sliding Window Accuracy**: Monitors model accuracy over rolling window
- **Ground Truth Comparison**: Compares predictions with delayed labels

### Thresholds
| Metric | Warning | Critical |
|--------|---------|----------|
| PSI Score | > 0.1 | > 0.2 |
| KS p-value | < 0.1 | < 0.05 |
| Accuracy | < 0.8 | < 0.7 |

## Quick Start

### Prerequisites
- Docker
- Kind (Kubernetes in Docker)
- kubectl

### Installation

```bash
# Clone and navigate to project
cd mlops-drift-demo

# Make scripts executable
chmod +x scripts/*.sh

# Deploy everything
./scripts/setup.sh
```

### Run the Demo

```bash
# Full demo with drift phases
./scripts/run-demo.sh

# Quick test (5 requests per mode)
./scripts/run-demo.sh quick
```

### Access URLs

| Service | URL | Credentials |
|---------|-----|-------------|
| Grafana | http://localhost:3000 | admin / admin |
| Prometheus | http://localhost:9090 | - |
| Model Server | http://localhost:8000/docs | - |
| Drift Detector | http://localhost:8001/docs | - |
| Action Engine | http://localhost:8002/docs | - |

## API Examples

### Classify an SMS
```bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"text": "Your OTP is 847291. Valid for 10 minutes. Do not share with anyone."}'
```

Response:
```json
{
  "intent": "transactional",
  "intent_id": 0,
  "confidence": 0.87,
  "features": {
    "msg_length": 67,
    "word_count": 12,
    "numeric_ratio": 0.09,
    "url_count": 0
  }
}
```

### Test Different SMS Types
```bash
# Promotional
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"text": "FLAT 50% OFF on all electronics! Shop now at Croma. Use code: SAVE50"}'

# Spam
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"text": "URGENT: You won Rs.50000! Click bit.ly/claim NOW to collect your prize!"}'
```

### Check Drift Status
```bash
curl http://localhost:8001/check | jq
```

### View Action History
```bash
curl http://localhost:8002/history/actions | jq
```

### Manual Retrain Trigger
```bash
curl -X POST http://localhost:8002/actions/retrain
```

### Manual Rollback
```bash
curl -X POST http://localhost:8002/actions/rollback
```

## Drift Simulation Modes

The traffic generator supports multiple drift scenarios:

| Mode | Description | Distribution Shift |
|------|-------------|-------------------|
| `normal` | Baseline distribution | μ=100, σ=50 (amount) |
| `data_drift` | Gradual feature shift | μ=200, σ=80 (amount) |
| `sudden_drift` | Abrupt distribution change | μ=350, σ=100 (amount) |
| `seasonal` | Sinusoidal variation | ±1σ oscillation |

## Metrics

### Model Server Metrics
- `model_predictions_total` - Prediction count by class
- `model_prediction_latency_seconds` - Latency histogram
- `model_feature_mean` - Rolling feature means
- `model_prediction_confidence` - Confidence score distribution

### Drift Detector Metrics
- `drift_psi_score` - PSI per feature
- `drift_ks_statistic` - KS test statistic per feature
- `drift_model_accuracy` - Sliding window accuracy
- `drift_alerts_total` - Alert count by type/severity

### Action Engine Metrics
- `action_engine_alerts_received_total` - Alerts received
- `action_engine_actions_taken_total` - Actions executed
- `action_engine_active_model_version` - Current model version

## Grafana Dashboard

The pre-configured dashboard includes:
1. **Data Drift - PSI Score**: Per-feature PSI over time
2. **Concept Drift - Model Accuracy**: Rolling accuracy
3. **Feature Means**: Real-time feature distributions
4. **Prediction Rate**: Predictions per second
5. **Prediction Latency**: P50/P95/P99 latencies
6. **Remediation Actions**: Actions taken count

## Cleanup

```bash
./scripts/cleanup.sh
```

## Project Structure

```
mlops-drift-demo/
├── kind-config.yaml           # Kind cluster configuration
├── k8s/
│   ├── base/
│   │   └── redis.yaml         # Redis deployment
│   ├── apps/
│   │   ├── model-server.yaml
│   │   ├── drift-detector.yaml
│   │   └── action-engine.yaml
│   └── monitoring/
│       ├── prometheus.yaml
│       └── grafana.yaml
├── services/
│   ├── model-server/          # Dummy ML model
│   ├── drift-detector/        # Drift detection service
│   ├── action-engine/         # Remediation service
│   └── traffic-generator/     # Load generator
└── scripts/
    ├── setup.sh               # Full deployment
    ├── run-demo.sh            # Run drift demo
    └── cleanup.sh             # Tear down
```

## Extending the Demo

### Add Custom Drift Detection
Edit `services/drift-detector/main.py`:
```python
def calculate_custom_drift(baseline, current):
    # Your custom algorithm
    pass
```

### Add New Remediation Actions
Edit `services/action-engine/main.py`:
```python
def execute_custom_action(alert):
    # Your custom action
    pass
```

### Connect to Real Model Registry
Replace simulation code in `action-engine` with actual MLflow/Kubeflow API calls.

## License

MIT
