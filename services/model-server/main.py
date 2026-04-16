"""
SMS Intent Classification Model Server

Uses a trained TF-IDF + Logistic Regression model for SMS intent classification.
Features:
- Loads pre-trained sklearn pipeline from model.pkl
- Real-time inference with confidence scores
- Feature extraction for drift monitoring
- Prediction logging to Redis Streams
- /retrain endpoint for model updates
- Prometheus metrics exposure

Model Architecture: TF-IDF Vectorizer + Logistic Regression
See MODEL.md for detailed documentation.
"""
import os
import re
import json
import time
import joblib
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any
from contextlib import asynccontextmanager
from collections import deque

import numpy as np
import redis
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================================
# CONFIGURATION
# ============================================================================

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
MODEL_NAME = os.getenv("MODEL_NAME", "sms-intent-classifier-v1")
MODEL_PATH = os.getenv("MODEL_PATH", "model/model.pkl")
STREAM_NAME = os.getenv("STREAM_NAME", "predictions")
DATA_DIR = os.getenv("DATA_DIR", "data")

# Intent labels (must match training)
INTENT_LABELS = ["transactional", "promotional", "spam", "personal", "service"]
INTENT_ID_MAP = {label: i for i, label in enumerate(INTENT_LABELS)}

# Baseline feature distributions (from training data analysis)
BASELINE_FEATURES = {
    "msg_length": {"mean": 85.0, "std": 40.0},
    "word_count": {"mean": 15.0, "std": 8.0},
    "numeric_ratio": {"mean": 0.08, "std": 0.05},
    "special_char_ratio": {"mean": 0.03, "std": 0.02},
    "uppercase_ratio": {"mean": 0.15, "std": 0.10},
    "url_count": {"mean": 0.3, "std": 0.5},
    "has_phone": {"mean": 0.25, "std": 0.43}
}

# ============================================================================
# PROMETHEUS METRICS
# ============================================================================

PREDICTION_COUNT = Counter(
    "model_predictions_total",
    "Total predictions made",
    ["model_name", "intent"]
)
PREDICTION_LATENCY = Histogram(
    "model_prediction_latency_seconds",
    "Prediction latency in seconds",
    ["model_name"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0]
)
FEATURE_MEAN = Gauge(
    "model_feature_mean",
    "Rolling mean of input features",
    ["model_name", "feature_name"]
)
PREDICTION_CONFIDENCE = Histogram(
    "model_prediction_confidence",
    "Prediction confidence scores",
    ["model_name"],
    buckets=[0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0]
)
INTENT_DISTRIBUTION = Counter(
    "model_intent_distribution_total",
    "Distribution of predicted intents",
    ["model_name", "intent"]
)
MODEL_VERSION = Gauge(
    "model_version_info",
    "Current model version",
    ["model_name", "model_type"]
)
RETRAIN_COUNT = Counter(
    "model_retrain_total",
    "Number of retrain operations",
    ["model_name", "status"]
)

# ============================================================================
# REQUEST/RESPONSE MODELS
# ============================================================================

class SMSRequest(BaseModel):
    text: str
    sender: Optional[str] = None
    request_id: Optional[str] = None


class PredictionResponse(BaseModel):
    intent: str
    intent_id: int
    confidence: float
    probabilities: Dict[str, float]
    features: Dict[str, float]
    model_name: str
    model_version: str
    request_id: str
    timestamp: str


class BatchSMSRequest(BaseModel):
    messages: List[SMSRequest]


class BatchPredictionResponse(BaseModel):
    predictions: List[PredictionResponse]


class RetrainRequest(BaseModel):
    samples: Optional[List[Dict[str, str]]] = None
    use_existing_data: bool = True
    min_samples: int = 100


class RetrainResponse(BaseModel):
    status: str
    message: str
    accuracy: Optional[float] = None
    samples_used: Optional[int] = None
    model_version: str


class ModelInfoResponse(BaseModel):
    model_name: str
    model_type: str
    model_version: str
    intents: List[str]
    features: List[str]
    accuracy: Optional[float]
    vocab_size: Optional[int]


# ============================================================================
# GLOBAL STATE
# ============================================================================

class ModelState:
    """Thread-safe model state management."""
    
    def __init__(self):
        self.pipeline = None
        self.metadata = {}
        self.version = "1.0.0"
        self.lock = threading.Lock()
        self.is_training = False
        self.prediction_buffer = deque(maxlen=1000)
    
    def load_model(self, model_path: str) -> bool:
        """Load model from joblib file."""
        try:
            with self.lock:
                self.pipeline = joblib.load(model_path)
                
                metadata_path = Path(model_path).with_suffix('.json')
                if metadata_path.exists():
                    with open(metadata_path, 'r') as f:
                        self.metadata = json.load(f)
                
                self.version = self.metadata.get("version", "1.0.0")
                
                MODEL_VERSION.labels(
                    model_name=MODEL_NAME,
                    model_type="tfidf_logreg"
                ).set(1)
                
                logger.info(f"Model loaded: {model_path} (version {self.version})")
                return True
                
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
            return False
    
    def predict(self, text: str) -> tuple:
        """Make prediction with current model."""
        with self.lock:
            if self.pipeline is None:
                raise RuntimeError("Model not loaded")
            
            intent_id = self.pipeline.predict([text])[0]
            intent = INTENT_LABELS[intent_id]  # Convert int to label string
            probabilities = self.pipeline.predict_proba([text])[0]
            
            return intent, probabilities
    
    def add_sample(self, text: str, intent: str):
        """Add sample to buffer for retraining."""
        self.prediction_buffer.append({"text": text, "intent": intent})


model_state = ModelState()
redis_client: Optional[redis.Redis] = None


# ============================================================================
# FEATURE EXTRACTION
# ============================================================================

def extract_features(text: str) -> Dict[str, float]:
    """Extract numerical features from SMS text for drift detection."""
    text_lower = text.lower()
    words = text.split()
    
    msg_length = len(text)
    word_count = len(words)
    
    numeric_chars = sum(c.isdigit() for c in text)
    special_chars = sum(not c.isalnum() and not c.isspace() for c in text)
    uppercase_chars = sum(c.isupper() for c in text)
    
    numeric_ratio = numeric_chars / max(msg_length, 1)
    special_char_ratio = special_chars / max(msg_length, 1)
    uppercase_ratio = uppercase_chars / max(msg_length, 1)
    
    url_pattern = r'https?://|www\.|\.com|\.in|\.org|bit\.ly'
    url_count = len(re.findall(url_pattern, text_lower))
    
    phone_pattern = r'\b\d{10}\b|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b'
    has_phone = 1.0 if re.search(phone_pattern, text) else 0.0
    
    return {
        "msg_length": float(msg_length),
        "word_count": float(word_count),
        "numeric_ratio": round(numeric_ratio, 4),
        "special_char_ratio": round(special_char_ratio, 4),
        "uppercase_ratio": round(uppercase_ratio, 4),
        "url_count": float(url_count),
        "has_phone": has_phone
    }


# ============================================================================
# LOGGING & METRICS
# ============================================================================

def log_prediction(
    request_id: str,
    text: str,
    features: Dict[str, float],
    intent: str,
    confidence: float
):
    """Log prediction to Redis Stream for drift detection."""
    if redis_client is None:
        return
    
    try:
        entry = {
            "request_id": request_id,
            "model_name": MODEL_NAME,
            "model_version": model_state.version,
            "timestamp": datetime.utcnow().isoformat(),
            "text_length": str(len(text)),
            "features": json.dumps(features),
            "intent": intent,
            "confidence": str(confidence)
        }
        redis_client.xadd(STREAM_NAME, entry, maxlen=10000)
    except Exception as e:
        logger.error(f"Failed to log prediction: {e}")


def update_metrics(features: Dict[str, float], intent: str, confidence: float, latency: float):
    """Update Prometheus metrics."""
    PREDICTION_COUNT.labels(model_name=MODEL_NAME, intent=intent).inc()
    PREDICTION_LATENCY.labels(model_name=MODEL_NAME).observe(latency)
    PREDICTION_CONFIDENCE.labels(model_name=MODEL_NAME).observe(confidence)
    INTENT_DISTRIBUTION.labels(model_name=MODEL_NAME, intent=intent).inc()
    
    for name, value in features.items():
        FEATURE_MEAN.labels(model_name=MODEL_NAME, feature_name=name).set(value)


# ============================================================================
# RETRAINING LOGIC
# ============================================================================

def retrain_model(
    additional_samples: Optional[List[Dict[str, str]]] = None,
    use_existing_data: bool = True
) -> Dict[str, Any]:
    """Retrain the model with new data."""
    from train import create_pipeline, load_dataset, train_model, evaluate_model, save_model
    from sklearn.model_selection import train_test_split
    
    logger.info("Starting model retraining...")
    
    try:
        model_state.is_training = True
        
        all_texts = []
        all_labels = []
        
        train_file = Path(DATA_DIR) / "train.csv"
        if use_existing_data and train_file.exists():
            texts, labels = load_dataset(str(train_file))
            all_texts.extend(texts)
            all_labels.extend(labels)
            logger.info(f"Loaded {len(texts)} existing samples")
        
        buffer_samples = list(model_state.prediction_buffer)
        for sample in buffer_samples:
            all_texts.append(sample["text"])
            all_labels.append(sample["intent"])
        
        if buffer_samples:
            logger.info(f"Added {len(buffer_samples)} samples from buffer")
        
        if additional_samples:
            for sample in additional_samples:
                all_texts.append(sample["text"])
                all_labels.append(sample["intent"])
            logger.info(f"Added {len(additional_samples)} additional samples")
        
        total_samples = len(all_texts)
        logger.info(f"Total training samples: {total_samples}")
        
        if total_samples < 100:
            return {
                "status": "error",
                "message": f"Insufficient samples ({total_samples}). Need at least 100.",
                "samples_used": total_samples
            }
        
        pipeline = create_pipeline(max_features=5000, ngram_range=(1, 2))
        
        train_texts, test_texts, train_labels, test_labels = train_test_split(
            all_texts, all_labels, test_size=0.2, random_state=42, stratify=all_labels
        )
        
        pipeline = train_model(train_texts, train_labels, pipeline)
        metrics = evaluate_model(pipeline, test_texts, test_labels)
        
        current_version = model_state.version.split(".")
        new_version = f"{current_version[0]}.{int(current_version[1]) + 1}.0"
        
        metadata = {
            "version": new_version,
            "model_type": "TfidfVectorizer + LogisticRegression",
            "intent_labels": INTENT_LABELS,
            "train_samples": len(train_texts),
            "test_samples": len(test_texts),
            "accuracy": metrics["accuracy"],
            "retrained_at": datetime.utcnow().isoformat()
        }
        
        save_model(pipeline, MODEL_PATH, metadata)
        model_state.load_model(MODEL_PATH)
        model_state.prediction_buffer.clear()
        
        RETRAIN_COUNT.labels(model_name=MODEL_NAME, status="success").inc()
        
        return {
            "status": "success",
            "message": "Model retrained successfully",
            "accuracy": metrics["accuracy"],
            "samples_used": total_samples,
            "model_version": new_version
        }
        
    except Exception as e:
        logger.error(f"Retraining failed: {e}")
        RETRAIN_COUNT.labels(model_name=MODEL_NAME, status="failed").inc()
        return {
            "status": "error",
            "message": str(e),
            "model_version": model_state.version
        }
    
    finally:
        model_state.is_training = False


# ============================================================================
# FASTAPI APPLICATION
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    global redis_client
    
    if not model_state.load_model(MODEL_PATH):
        logger.warning("Failed to load model, will use fallback")
    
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
    
    yield
    
    if redis_client:
        redis_client.close()


app = FastAPI(
    title="SMS Intent Classification Server",
    description="""
    ML model server for SMS intent classification using TF-IDF + Logistic Regression.
    
    ## Intents
    - **transactional**: OTPs, bank alerts, payment confirmations
    - **promotional**: Marketing offers, discounts, sales
    - **spam**: Scams, phishing, lottery frauds
    - **personal**: P2P messages, casual conversations
    - **service**: Delivery updates, appointments, reminders
    
    ## Features
    - Real-time inference with confidence scores
    - Feature extraction for drift monitoring
    - Model retraining endpoint
    - Prometheus metrics
    """,
    version="2.0.0",
    lifespan=lifespan
)


@app.post("/predict", response_model=PredictionResponse)
async def classify_sms(request: SMSRequest):
    """Classify a single SMS message."""
    if not request.text or len(request.text.strip()) == 0:
        raise HTTPException(status_code=400, detail="SMS text cannot be empty")
    
    if model_state.pipeline is None:
        raise HTTPException(status_code=503, detail="Model not loaded")
    
    start_time = time.time()
    
    features = extract_features(request.text)
    intent, probabilities = model_state.predict(request.text)
    confidence = float(max(probabilities))
    
    prob_dict = {
        label: round(float(prob), 4)
        for label, prob in zip(INTENT_LABELS, probabilities)
    }
    
    latency = time.time() - start_time
    
    request_id = request.request_id or f"sms_{int(time.time() * 1000)}"
    timestamp = datetime.utcnow().isoformat()
    
    log_prediction(request_id, request.text, features, intent, confidence)
    update_metrics(features, intent, confidence, latency)
    
    return PredictionResponse(
        intent=intent,
        intent_id=INTENT_ID_MAP[intent],
        confidence=round(confidence, 4),
        probabilities=prob_dict,
        features=features,
        model_name=MODEL_NAME,
        model_version=model_state.version,
        request_id=request_id,
        timestamp=timestamp
    )


@app.post("/predict/batch", response_model=BatchPredictionResponse)
async def classify_sms_batch(request: BatchSMSRequest):
    """Classify multiple SMS messages in batch."""
    if model_state.pipeline is None:
        raise HTTPException(status_code=503, detail="Model not loaded")
    
    responses = []
    
    for i, msg in enumerate(request.messages):
        if not msg.text or len(msg.text.strip()) == 0:
            raise HTTPException(status_code=400, detail=f"Message {i}: SMS text cannot be empty")
        
        start_time = time.time()
        
        features = extract_features(msg.text)
        intent, probabilities = model_state.predict(msg.text)
        confidence = float(max(probabilities))
        
        prob_dict = {
            label: round(float(prob), 4)
            for label, prob in zip(INTENT_LABELS, probabilities)
        }
        
        latency = time.time() - start_time
        
        request_id = msg.request_id or f"sms_batch_{int(time.time() * 1000)}_{i}"
        timestamp = datetime.utcnow().isoformat()
        
        log_prediction(request_id, msg.text, features, intent, confidence)
        update_metrics(features, intent, confidence, latency)
        
        responses.append(PredictionResponse(
            intent=intent,
            intent_id=INTENT_ID_MAP[intent],
            confidence=round(confidence, 4),
            probabilities=prob_dict,
            features=features,
            model_name=MODEL_NAME,
            model_version=model_state.version,
            request_id=request_id,
            timestamp=timestamp
        ))
    
    return BatchPredictionResponse(predictions=responses)


@app.post("/feedback")
async def submit_feedback(text: str, correct_intent: str):
    """Submit feedback for a prediction to be used in retraining."""
    if correct_intent not in INTENT_LABELS:
        raise HTTPException(status_code=400, detail=f"Invalid intent. Must be one of: {INTENT_LABELS}")
    
    model_state.add_sample(text, correct_intent)
    
    return {
        "status": "received",
        "message": "Feedback added to training buffer",
        "buffer_size": len(model_state.prediction_buffer)
    }


@app.post("/retrain", response_model=RetrainResponse)
async def retrain_endpoint(request: RetrainRequest):
    """Trigger model retraining with new data."""
    if model_state.is_training:
        raise HTTPException(status_code=409, detail="Retraining already in progress")
    
    result = retrain_model(
        additional_samples=request.samples,
        use_existing_data=request.use_existing_data
    )
    
    return RetrainResponse(
        status=result["status"],
        message=result["message"],
        accuracy=result.get("accuracy"),
        samples_used=result.get("samples_used"),
        model_version=result.get("model_version", model_state.version)
    )


@app.get("/model/info", response_model=ModelInfoResponse)
async def model_info():
    """Return model metadata and configuration."""
    vocab_size = None
    if model_state.pipeline is not None:
        try:
            vectorizer = model_state.pipeline.named_steps['tfidf']
            vocab_size = len(vectorizer.vocabulary_)
        except:
            pass
    
    return ModelInfoResponse(
        model_name=MODEL_NAME,
        model_type="TF-IDF + Logistic Regression",
        model_version=model_state.version,
        intents=INTENT_LABELS,
        features=list(BASELINE_FEATURES.keys()),
        accuracy=model_state.metadata.get("accuracy"),
        vocab_size=vocab_size
    )


@app.get("/intents")
async def list_intents():
    """List all supported intent categories with descriptions."""
    return {
        "intents": INTENT_LABELS,
        "descriptions": {
            "transactional": "OTP codes, bank alerts, payment confirmations",
            "promotional": "Marketing offers, discounts, sales campaigns",
            "spam": "Scams, phishing attempts, lottery frauds",
            "personal": "Person-to-person messages, casual conversations",
            "service": "Delivery updates, appointments, reminders"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    redis_status = "connected"
    try:
        if redis_client:
            redis_client.ping()
        else:
            redis_status = "disconnected"
    except:
        redis_status = "error"
    
    return {
        "status": "healthy" if model_state.pipeline else "degraded",
        "model_loaded": model_state.pipeline is not None,
        "model_name": MODEL_NAME,
        "model_version": model_state.version,
        "redis": redis_status,
        "is_training": model_state.is_training
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
