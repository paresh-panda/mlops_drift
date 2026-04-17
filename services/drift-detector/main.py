"""
Drift Detector Service
- Consumes predictions from Redis Streams
- Computes data drift (PSI, KS-test)
- Computes concept drift (accuracy over sliding window)
- Exposes drift metrics to Prometheus
- Triggers alerts via webhook
"""
import os
import json
import time
import logging
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from collections import deque
from contextlib import asynccontextmanager

import numpy as np
from scipy import stats
import redis
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from prometheus_client import Gauge, Counter, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
import httpx

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
STREAM_NAME = os.getenv("STREAM_NAME", "predictions")
ACTION_ENGINE_URL = os.getenv("ACTION_ENGINE_URL", "http://action-engine:8002")
WINDOW_SIZE = int(os.getenv("WINDOW_SIZE", 100))
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", 10))  # seconds

# Drift thresholds
PSI_THRESHOLD = float(os.getenv("PSI_THRESHOLD", 0.2))
KS_THRESHOLD = float(os.getenv("KS_THRESHOLD", 0.1))
ACCURACY_THRESHOLD = float(os.getenv("ACCURACY_THRESHOLD", 0.7))

# Baseline distributions (from training data)
BASELINE_FEATURES = {
    "msg_length": {"mean": 85.0, "std": 40.0},
    "word_count": {"mean": 15.0, "std": 8.0},
    "numeric_ratio": {"mean": 0.08, "std": 0.05},
    "special_char_ratio": {"mean": 0.03, "std": 0.02},
    "uppercase_ratio": {"mean": 0.15, "std": 0.10},
    "url_count": {"mean": 0.3, "std": 0.5},
    "has_phone": {"mean": 0.25, "std": 0.43}
}
FEATURE_NAMES = list(BASELINE_FEATURES.keys())

# Prometheus metrics
DATA_DRIFT_PSI = Gauge(
    "drift_psi_score",
    "Population Stability Index for each feature",
    ["feature_name"]
)
DATA_DRIFT_KS = Gauge(
    "drift_ks_statistic",
    "KS test statistic for each feature",
    ["feature_name"]
)
DATA_DRIFT_KS_PVALUE = Gauge(
    "drift_ks_pvalue",
    "KS test p-value for each feature",
    ["feature_name"]
)
CONCEPT_DRIFT_ACCURACY = Gauge(
    "drift_model_accuracy",
    "Model accuracy over sliding window"
)
PREDICTION_DISTRIBUTION = Gauge(
    "drift_prediction_ratio",
    "Ratio of positive predictions in window"
)
DRIFT_ALERT_COUNT = Counter(
    "drift_alerts_total",
    "Total drift alerts triggered",
    ["drift_type", "severity"]
)
SAMPLES_PROCESSED = Counter(
    "drift_samples_processed_total",
    "Total samples processed for drift detection"
)

# Global state
redis_client: Optional[redis.Redis] = None
feature_buffer: Dict[str, deque] = {name: deque(maxlen=WINDOW_SIZE) for name in FEATURE_NAMES}
prediction_buffer: deque = deque(maxlen=WINDOW_SIZE)
ground_truth_buffer: deque = deque(maxlen=WINDOW_SIZE)  # Simulated
last_processed_id = "0"
drift_status = {
    "data_drift": False,
    "concept_drift": False,
    "last_check": None,
    "alerts": []
}


def calculate_psi(baseline: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """Calculate Population Stability Index."""
    if len(current) < 10:
        return 0.0
    
    # Create bins from baseline
    min_val = min(baseline.min(), current.min())
    max_val = max(baseline.max(), current.max())
    bin_edges = np.linspace(min_val, max_val, bins + 1)
    
    # Calculate proportions
    baseline_counts, _ = np.histogram(baseline, bins=bin_edges)
    current_counts, _ = np.histogram(current, bins=bin_edges)
    
    # Add small epsilon to avoid division by zero
    epsilon = 1e-10
    baseline_props = (baseline_counts + epsilon) / (len(baseline) + epsilon * bins)
    current_props = (current_counts + epsilon) / (len(current) + epsilon * bins)
    
    # PSI formula
    psi = np.sum((current_props - baseline_props) * np.log(current_props / baseline_props))
    
    return float(psi)


def calculate_ks_test(baseline_mean: float, baseline_std: float, current: np.ndarray) -> tuple[float, float]:
    """Perform Kolmogorov-Smirnov test against baseline distribution."""
    if len(current) < 10:
        return 0.0, 1.0
    
    # Generate baseline samples for comparison
    baseline_samples = np.random.normal(baseline_mean, baseline_std, len(current))
    
    statistic, pvalue = stats.ks_2samp(baseline_samples, current)
    return float(statistic), float(pvalue)


def calculate_accuracy(predictions: List[int], ground_truth: List[int]) -> float:
    """Calculate accuracy from predictions and ground truth."""
    if len(predictions) == 0 or len(ground_truth) == 0:
        return 1.0
    
    min_len = min(len(predictions), len(ground_truth))
    correct = sum(p == g for p, g in zip(predictions[:min_len], ground_truth[:min_len]))
    return correct / min_len


def simulate_ground_truth(prediction: int, confidence: float) -> int:
    """
    Simulate ground truth for demo purposes.
    In production, this would come from delayed labels.
    
    Simulates concept drift by occasionally returning different labels.
    Higher confidence = more likely to be correct.
    """
    # Use confidence to determine if prediction is "correct"
    # Higher confidence = higher chance of matching ground truth
    accuracy_threshold = 0.7 + (confidence * 0.2)  # Range: 0.7 to 0.9
    
    if np.random.random() < accuracy_threshold:
        return prediction
    else:
        # Return a random different class (0-4, excluding prediction)
        other_classes = [i for i in range(5) if i != prediction]
        return np.random.choice(other_classes)


async def send_alert(drift_type: str, severity: str, details: dict):
    """Send alert to action engine."""
    alert = {
        "drift_type": drift_type,
        "severity": severity,
        "timestamp": datetime.utcnow().isoformat(),
        "details": details
    }
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{ACTION_ENGINE_URL}/alert",
                json=alert,
                timeout=5.0
            )
            if response.status_code == 200:
                logger.info(f"Alert sent: {drift_type} ({severity})")
                DRIFT_ALERT_COUNT.labels(drift_type=drift_type, severity=severity).inc()
            else:
                logger.error(f"Failed to send alert: {response.status_code}")
    except Exception as e:
        logger.error(f"Error sending alert: {e}")


def process_prediction(entry: dict):
    """Process a single prediction entry."""
    try:
        # Parse features - model-server sends dict like {"msg_length": 18.0, ...}
        features_raw = entry.get("features", "{}")
        if isinstance(features_raw, str):
            features = json.loads(features_raw)
        else:
            features = features_raw
        
        # Model-server sends "intent" (string) not "prediction" (int)
        intent = entry.get("intent", "transactional")
        
        # Map intent string to int for accuracy calculation
        intent_map = {
            "transactional": 0,
            "promotional": 1,
            "spam": 2,
            "personal": 3,
            "service": 4
        }
        prediction = intent_map.get(intent, 0)
        
        # Model-server sends "confidence" not "probability"
        confidence = float(entry.get("confidence", 0.5))
        
        # Add to feature buffers - features is a dict with named keys
        for name in FEATURE_NAMES:
            if name in features:
                feature_buffer[name].append(float(features[name]))
        
        prediction_buffer.append(prediction)
        
        # Simulate ground truth (in production, this comes from delayed labels)
        ground_truth = simulate_ground_truth(prediction, confidence)
        ground_truth_buffer.append(ground_truth)
        
        SAMPLES_PROCESSED.inc()
        
    except Exception as e:
        logger.error(f"Error processing prediction: {e}")


def check_drift() -> dict:
    """Check for all types of drift."""
    results = {
        "timestamp": datetime.utcnow().isoformat(),
        "data_drift": {},
        "concept_drift": {},
        "alerts": []
    }
    
    # Data drift per feature
    for name in FEATURE_NAMES:
        current_values = np.array(list(feature_buffer[name]))
        
        if len(current_values) < 10:
            continue
        
        baseline_mean = BASELINE_FEATURES[name]["mean"]
        baseline_std = BASELINE_FEATURES[name]["std"]
        
        # Generate baseline samples for PSI calculation
        baseline_samples = np.random.normal(
            baseline_mean,
            baseline_std,
            len(current_values)
        )
        
        # Calculate PSI
        psi = calculate_psi(baseline_samples, current_values)
        DATA_DRIFT_PSI.labels(feature_name=name).set(psi)
        
        # Calculate KS test
        ks_stat, ks_pvalue = calculate_ks_test(
            baseline_mean,
            baseline_std,
            current_values
        )
        DATA_DRIFT_KS.labels(feature_name=name).set(ks_stat)
        DATA_DRIFT_KS_PVALUE.labels(feature_name=name).set(ks_pvalue)
        
        results["data_drift"][name] = {
            "psi": round(psi, 4),
            "ks_statistic": round(ks_stat, 4),
            "ks_pvalue": round(ks_pvalue, 4),
            "current_mean": round(float(current_values.mean()), 2),
            "baseline_mean": baseline_mean,
            "drifted": bool(psi > PSI_THRESHOLD or ks_pvalue < KS_THRESHOLD)
        }
        
        # Check for alerts
        if psi > PSI_THRESHOLD:
            results["alerts"].append({
                "type": "data_drift",
                "feature": name,
                "metric": "psi",
                "value": psi,
                "threshold": PSI_THRESHOLD,
                "severity": "warning" if psi < PSI_THRESHOLD * 2 else "critical"
            })
    
    # Concept drift (accuracy)
    predictions = list(prediction_buffer)
    ground_truth = list(ground_truth_buffer)
    
    if len(predictions) >= 10:
        accuracy = calculate_accuracy(predictions, ground_truth)
        CONCEPT_DRIFT_ACCURACY.set(accuracy)
        
        # Intent distribution (spam ratio as indicator)
        spam_count = predictions.count(2)  # 2 = spam
        spam_ratio = spam_count / len(predictions) if predictions else 0
        PREDICTION_DISTRIBUTION.set(spam_ratio)
        
        results["concept_drift"] = {
            "accuracy": round(accuracy, 4),
            "spam_ratio": round(spam_ratio, 4),
            "sample_size": len(predictions),
            "drifted": bool(accuracy < ACCURACY_THRESHOLD)
        }
        
        if accuracy < ACCURACY_THRESHOLD:
            results["alerts"].append({
                "type": "concept_drift",
                "metric": "accuracy",
                "value": accuracy,
                "threshold": ACCURACY_THRESHOLD,
                "severity": "warning" if accuracy > ACCURACY_THRESHOLD * 0.8 else "critical"
            })
    
    return results


def stream_consumer():
    """Background thread to consume from Redis Stream."""
    global last_processed_id, redis_client
    
    while True:
        try:
            if redis_client is None:
                time.sleep(5)
                continue
            
            # Read new entries from stream
            entries = redis_client.xread(
                {STREAM_NAME: last_processed_id},
                count=100,
                block=1000
            )
            
            if entries:
                for stream_name, messages in entries:
                    for msg_id, data in messages:
                        process_prediction(data)
                        last_processed_id = msg_id
            
        except redis.ConnectionError:
            logger.warning("Redis connection lost, reconnecting...")
            time.sleep(5)
        except Exception as e:
            logger.error(f"Error in stream consumer: {e}")
            time.sleep(1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global redis_client
    
    # Connect to Redis
    try:
        redis_client = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            decode_responses=True,
            socket_connect_timeout=5
        )
        redis_client.ping()
        logger.info(f"Connected to Redis at {REDIS_HOST}:{REDIS_PORT}")
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}")
        redis_client = None
    
    # Start background consumer thread
    consumer_thread = threading.Thread(target=stream_consumer, daemon=True)
    consumer_thread.start()
    logger.info("Started Redis stream consumer")
    
    yield
    
    if redis_client:
        redis_client.close()


app = FastAPI(
    title="Drift Detector Service",
    description="Detects data and concept drift in ML models",
    version="1.0.0",
    lifespan=lifespan
)


class DriftCheckResponse(BaseModel):
    timestamp: str
    data_drift: dict
    concept_drift: dict
    alerts: list


@app.get("/check", response_model=DriftCheckResponse)
async def check_drift_endpoint():
    """Manually trigger drift check and return results."""
    results = check_drift()
    
    # Send alerts if any
    for alert in results["alerts"]:
        await send_alert(
            drift_type=alert["type"],
            severity=alert["severity"],
            details=alert
        )
    
    return results


@app.get("/status")
async def get_status():
    """Get current drift detection status."""
    return {
        "samples_in_buffer": len(prediction_buffer),
        "window_size": WINDOW_SIZE,
        "redis_connected": redis_client is not None and redis_client.ping() if redis_client else False,
        "thresholds": {
            "psi": PSI_THRESHOLD,
            "ks_pvalue": KS_THRESHOLD,
            "accuracy": ACCURACY_THRESHOLD
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/ground-truth")
async def submit_ground_truth(data: dict):
    """
    Submit delayed ground truth labels.
    In production, this would be called by a labeling pipeline.
    """
    # For demo, we simulate this in process_prediction
    return {"status": "received", "note": "Ground truth simulation enabled"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
