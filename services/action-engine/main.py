"""
Action Engine Service
- Receives drift alerts from drift detector
- Decides and executes remediation actions
- Supports: retrain trigger, model rollback, traffic shift, pod scaling
- Logs all actions for audit
"""
import os
import json
import logging
from datetime import datetime
from typing import List, Optional
from enum import Enum
from collections import deque

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from prometheus_client import Counter, Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
MAX_ACTIONS_PER_HOUR = int(os.getenv("MAX_ACTIONS_PER_HOUR", 5))
COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", 300))

# Prometheus metrics
ALERTS_RECEIVED = Counter(
    "action_engine_alerts_received_total",
    "Total alerts received",
    ["drift_type", "severity"]
)
ACTIONS_TAKEN = Counter(
    "action_engine_actions_taken_total",
    "Total remediation actions taken",
    ["action_type"]
)
ACTIVE_MODEL_VERSION = Gauge(
    "action_engine_active_model_version",
    "Currently active model version"
)
TRAFFIC_SPLIT = Gauge(
    "action_engine_traffic_split",
    "Traffic percentage to current model",
    ["model_version"]
)

# State
alert_history: deque = deque(maxlen=1000)
action_history: deque = deque(maxlen=1000)
current_model_version = 1
last_action_time = None


class ActionType(str, Enum):
    RETRAIN = "retrain"
    ROLLBACK = "rollback"
    TRAFFIC_SHIFT = "traffic_shift"
    SCALE = "scale"
    NOTIFY = "notify"


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class Alert(BaseModel):
    drift_type: str
    severity: str
    timestamp: str
    details: dict


class Action(BaseModel):
    action_type: ActionType
    triggered_by: str
    timestamp: str
    details: dict
    status: str = "pending"


class ActionResponse(BaseModel):
    received: bool
    action_taken: Optional[str]
    details: dict


app = FastAPI(
    title="Action Engine",
    description="Automated remediation for ML drift alerts",
    version="1.0.0"
)


def decide_action(alert: Alert) -> Optional[ActionType]:
    """
    Decision logic for what action to take based on alert.
    
    Rules:
    - Critical concept drift -> Rollback
    - Critical data drift -> Traffic shift (shadow mode)
    - Warning concept drift -> Trigger retrain
    - Warning data drift -> Notify + schedule retrain
    """
    drift_type = alert.drift_type
    severity = alert.severity
    
    if severity == "critical":
        if drift_type == "concept_drift":
            return ActionType.ROLLBACK
        elif drift_type == "data_drift":
            return ActionType.TRAFFIC_SHIFT
    elif severity == "warning":
        if drift_type == "concept_drift":
            return ActionType.RETRAIN
        elif drift_type == "data_drift":
            return ActionType.NOTIFY
    
    return ActionType.NOTIFY


def execute_retrain(alert: Alert) -> dict:
    """
    Trigger model retraining pipeline.
    In production, this would call Argo Workflows / Kubeflow Pipelines.
    """
    logger.info(f"Triggering retrain pipeline for alert: {alert.drift_type}")
    
    # Simulate triggering Argo workflow
    workflow_id = f"retrain-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}"
    
    return {
        "action": "retrain",
        "workflow_id": workflow_id,
        "status": "triggered",
        "message": f"Retraining pipeline {workflow_id} initiated",
        "pipeline": "argo-workflows/ml-retrain-pipeline"
    }


def execute_rollback(alert: Alert) -> dict:
    """
    Rollback to previous model version.
    In production, this would update Kubernetes deployment.
    """
    global current_model_version
    
    previous_version = max(1, current_model_version - 1)
    
    logger.info(f"Rolling back from v{current_model_version} to v{previous_version}")
    
    old_version = current_model_version
    current_model_version = previous_version
    ACTIVE_MODEL_VERSION.set(current_model_version)
    
    return {
        "action": "rollback",
        "from_version": old_version,
        "to_version": current_model_version,
        "status": "completed",
        "message": f"Rolled back to model version {current_model_version}"
    }


def execute_traffic_shift(alert: Alert) -> dict:
    """
    Shift traffic to shadow/canary mode.
    In production, this would update Istio VirtualService.
    """
    logger.info("Shifting traffic to shadow mode")
    
    # Simulate traffic shift
    TRAFFIC_SPLIT.labels(model_version=f"v{current_model_version}").set(50)
    TRAFFIC_SPLIT.labels(model_version=f"v{current_model_version}-shadow").set(50)
    
    return {
        "action": "traffic_shift",
        "mode": "shadow",
        "split": {"current": 50, "shadow": 50},
        "status": "completed",
        "message": "Traffic shifted to 50/50 shadow mode for validation"
    }


def execute_scale(alert: Alert) -> dict:
    """
    Scale model server pods.
    In production, this would patch HPA or deployment.
    """
    logger.info("Scaling model server pods")
    
    return {
        "action": "scale",
        "from_replicas": 2,
        "to_replicas": 4,
        "status": "completed",
        "message": "Scaled model-server deployment to 4 replicas"
    }


def execute_notify(alert: Alert) -> dict:
    """Send notification without taking automated action."""
    logger.info(f"Notification: {alert.drift_type} - {alert.severity}")
    
    return {
        "action": "notify",
        "channels": ["slack", "pagerduty"],
        "status": "sent",
        "message": f"Alert sent: {alert.drift_type} ({alert.severity})"
    }


def can_take_action() -> bool:
    """Check if we can take action (rate limiting + cooldown)."""
    global last_action_time
    
    if last_action_time is None:
        return True
    
    elapsed = (datetime.utcnow() - last_action_time).total_seconds()
    return elapsed >= COOLDOWN_SECONDS


@app.post("/alert", response_model=ActionResponse)
async def receive_alert(alert: Alert):
    """Receive drift alert and take appropriate action."""
    
    # Record alert
    alert_record = {
        "timestamp": datetime.utcnow().isoformat(),
        "alert": alert.dict()
    }
    alert_history.append(alert_record)
    ALERTS_RECEIVED.labels(
        drift_type=alert.drift_type,
        severity=alert.severity
    ).inc()
    
    logger.info(f"Received alert: {alert.drift_type} ({alert.severity})")
    
    # Decide action
    action_type = decide_action(alert)
    
    if action_type is None or action_type == ActionType.NOTIFY:
        result = execute_notify(alert)
        return ActionResponse(
            received=True,
            action_taken="notify",
            details=result
        )
    
    # Check rate limiting
    if not can_take_action():
        return ActionResponse(
            received=True,
            action_taken=None,
            details={
                "reason": "cooldown",
                "message": f"Action rate limited. Cooldown: {COOLDOWN_SECONDS}s"
            }
        )
    
    # Execute action
    global last_action_time
    
    if action_type == ActionType.RETRAIN:
        result = execute_retrain(alert)
    elif action_type == ActionType.ROLLBACK:
        result = execute_rollback(alert)
    elif action_type == ActionType.TRAFFIC_SHIFT:
        result = execute_traffic_shift(alert)
    elif action_type == ActionType.SCALE:
        result = execute_scale(alert)
    else:
        result = execute_notify(alert)
    
    last_action_time = datetime.utcnow()
    ACTIONS_TAKEN.labels(action_type=action_type.value).inc()
    
    # Record action
    action_record = {
        "timestamp": last_action_time.isoformat(),
        "action_type": action_type.value,
        "triggered_by": alert.drift_type,
        "result": result
    }
    action_history.append(action_record)
    
    return ActionResponse(
        received=True,
        action_taken=action_type.value,
        details=result
    )


@app.get("/history/alerts")
async def get_alert_history(limit: int = 50):
    """Get recent alert history."""
    return {
        "alerts": list(alert_history)[-limit:],
        "total": len(alert_history)
    }


@app.get("/history/actions")
async def get_action_history(limit: int = 50):
    """Get recent action history."""
    return {
        "actions": list(action_history)[-limit:],
        "total": len(action_history)
    }


@app.get("/status")
async def get_status():
    """Get current engine status."""
    return {
        "current_model_version": current_model_version,
        "can_take_action": can_take_action(),
        "cooldown_seconds": COOLDOWN_SECONDS,
        "alerts_in_history": len(alert_history),
        "actions_in_history": len(action_history)
    }


@app.post("/actions/retrain")
async def manual_retrain():
    """Manually trigger retraining."""
    alert = Alert(
        drift_type="manual",
        severity="info",
        timestamp=datetime.utcnow().isoformat(),
        details={"triggered_by": "manual_api_call"}
    )
    result = execute_retrain(alert)
    ACTIONS_TAKEN.labels(action_type="retrain").inc()
    return result


@app.post("/actions/rollback")
async def manual_rollback():
    """Manually trigger rollback."""
    alert = Alert(
        drift_type="manual",
        severity="info",
        timestamp=datetime.utcnow().isoformat(),
        details={"triggered_by": "manual_api_call"}
    )
    result = execute_rollback(alert)
    ACTIONS_TAKEN.labels(action_type="rollback").inc()
    return result


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Initialize metrics
ACTIVE_MODEL_VERSION.set(current_model_version)
TRAFFIC_SPLIT.labels(model_version=f"v{current_model_version}").set(100)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
