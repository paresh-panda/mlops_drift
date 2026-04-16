"""
SMS Intent Classification Model Trainer

Trains a TF-IDF + Logistic Regression pipeline for SMS intent classification.

Model Architecture:
    Text → TF-IDF Vectorizer → Logistic Regression → Intent

Why TF-IDF + Logistic Regression?
================================
1. INTERPRETABILITY
   - Feature weights are directly interpretable
   - Can explain why a message was classified as spam
   - Important for debugging and compliance

2. LIGHTWEIGHT
   - Model size: ~5-10MB (vs 400MB+ for transformers)
   - Fast inference: <5ms per prediction
   - Minimal memory footprint

3. GOOD BASELINE PERFORMANCE
   - 85-92% accuracy on SMS classification
   - Handles class imbalance well with class_weight='balanced'
   - Regularization prevents overfitting

4. EASY TO RETRAIN
   - Training time: seconds (vs hours for deep learning)
   - Can retrain on new data incrementally
   - Perfect for drift remediation workflows

5. PRODUCTION READY
   - Serializes cleanly with joblib
   - No GPU required
   - Works offline

Future Model Improvements (see MODEL_EVOLUTION.md):
- Upgrade path to sentence transformers
- Ensemble with rule-based system
- Active learning integration
"""
import os
import json
import joblib
import argparse
import logging
from datetime import datetime
from typing import Tuple, Dict, List, Optional

import numpy as np
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import (
    classification_report, 
    confusion_matrix, 
    accuracy_score,
    f1_score
)

# Import data generator
from data_generator import generate_dataset

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Intent mapping
INTENT_LABELS = {
    0: "transactional",
    1: "promotional", 
    2: "spam",
    3: "personal",
    4: "service"
}
LABEL_TO_INT = {v: k for k, v in INTENT_LABELS.items()}


def create_pipeline(
    max_features: int = 5000,
    ngram_range: Tuple[int, int] = (1, 2),
    min_df: int = 2,
    max_df: float = 0.95,
    C: float = 1.0,
    class_weight: str = "balanced"
) -> Pipeline:
    """
    Create the TF-IDF + Logistic Regression pipeline.
    
    Pipeline Steps:
    1. TfidfVectorizer: Converts text to TF-IDF features
       - Removes stop words
       - Uses unigrams and bigrams for context
       - Limits vocabulary size for efficiency
    
    2. LogisticRegression: Multi-class classifier
       - Uses L2 regularization
       - Balanced class weights for imbalanced data
       - Outputs calibrated probabilities
    """
    pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(
            max_features=max_features,
            ngram_range=ngram_range,
            min_df=min_df,
            max_df=max_df,
            strip_accents='unicode',
            lowercase=True,
            stop_words='english',
            sublinear_tf=True,
            dtype=np.float32
        )),
        ('classifier', LogisticRegression(
            C=C,
            class_weight=class_weight,
            solver='lbfgs',
            max_iter=1000,
            multi_class='multinomial',
            random_state=42,
            n_jobs=-1
        ))
    ])
    
    return pipeline


def train_model(
    X_train: List[str],
    y_train: List[int],
    X_val: Optional[List[str]] = None,
    y_val: Optional[List[int]] = None,
    **pipeline_kwargs
) -> Tuple[Pipeline, Dict]:
    """Train the model and return metrics."""
    logger.info(f"Training on {len(X_train)} samples...")
    
    pipeline = create_pipeline(**pipeline_kwargs)
    pipeline.fit(X_train, y_train)
    
    metrics = {
        "train_samples": len(X_train),
        "trained_at": datetime.utcnow().isoformat(),
        "pipeline_params": pipeline_kwargs
    }
    
    train_pred = pipeline.predict(X_train)
    metrics["train_accuracy"] = float(accuracy_score(y_train, train_pred))
    metrics["train_f1_macro"] = float(f1_score(y_train, train_pred, average='macro'))
    
    if X_val is not None and y_val is not None:
        val_pred = pipeline.predict(X_val)
        metrics["val_accuracy"] = float(accuracy_score(y_val, val_pred))
        metrics["val_f1_macro"] = float(f1_score(y_val, val_pred, average='macro'))
        report = classification_report(y_val, val_pred, output_dict=True)
        metrics["classification_report"] = report
    
    cv_scores = cross_val_score(pipeline, X_train, y_train, cv=5, scoring='accuracy')
    metrics["cv_accuracy_mean"] = float(cv_scores.mean())
    metrics["cv_accuracy_std"] = float(cv_scores.std())
    
    # Top features per class
    feature_names = pipeline.named_steps['tfidf'].get_feature_names_out()
    coef = pipeline.named_steps['classifier'].coef_
    
    top_features = {}
    for intent_id, intent_name in INTENT_LABELS.items():
        if intent_id < len(coef):
            top_idx = np.argsort(coef[intent_id])[-10:][::-1]
            top_features[intent_name] = [
                {"feature": feature_names[i], "weight": float(coef[intent_id][i])}
                for i in top_idx
            ]
    metrics["top_features_per_class"] = top_features
    
    logger.info(f"Training accuracy: {metrics['train_accuracy']:.4f}")
    logger.info(f"CV accuracy: {metrics['cv_accuracy_mean']:.4f} ± {metrics['cv_accuracy_std']:.4f}")
    
    return pipeline, metrics


def save_model(
    pipeline: Pipeline,
    metrics: Dict,
    output_dir: str = ".",
    model_name: str = "model"
):
    """Save trained model and metrics."""
    os.makedirs(output_dir, exist_ok=True)
    
    model_path = os.path.join(output_dir, f"{model_name}.pkl")
    joblib.dump(pipeline, model_path)
    logger.info(f"Model saved: {model_path}")
    
    metrics_path = os.path.join(output_dir, f"{model_name}_metrics.json")
    with open(metrics_path, 'w') as f:
        json.dump(metrics, f, indent=2, default=str)
    logger.info(f"Metrics saved: {metrics_path}")
    
    labels_path = os.path.join(output_dir, "intent_labels.json")
    with open(labels_path, 'w') as f:
        json.dump(INTENT_LABELS, f, indent=2)
    
    return model_path, metrics_path


def load_model(model_path: str) -> Pipeline:
    """Load a trained model."""
    return joblib.load(model_path)


def load_data_from_csv(csv_path: str) -> Tuple[List[str], List[int]]:
    """Load data from CSV file."""
    import csv
    texts = []
    labels = []
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            texts.append(row['text'])
            labels.append(LABEL_TO_INT[row['intent']])
    return texts, labels


def main():
    parser = argparse.ArgumentParser(description="Train SMS Intent Classifier")
    parser.add_argument("--samples", type=int, default=5000, 
                        help="Training samples (0 to use existing data)")
    parser.add_argument("--test-size", type=float, default=0.2, help="Test split ratio")
    parser.add_argument("--data-dir", type=str, default="data", help="Data directory")
    parser.add_argument("--output-dir", type=str, default="model", help="Output directory")
    parser.add_argument("--max-features", type=int, default=5000, help="Max vocabulary size")
    
    args = parser.parse_args()
    
    # Load or generate data
    csv_path = os.path.join(args.data_dir, "sms_dataset.csv")
    
    if args.samples > 0:
        logger.info(f"Generating {args.samples} samples...")
        dataset = generate_dataset(num_samples=args.samples)
        texts = [text for text, _ in dataset]
        labels = [LABEL_TO_INT[intent] for _, intent in dataset]
    elif os.path.exists(csv_path):
        logger.info(f"Loading data from {csv_path}...")
        texts, labels = load_data_from_csv(csv_path)
    else:
        raise FileNotFoundError(f"No data file found at {csv_path} and --samples=0")
    
    logger.info(f"Total samples: {len(texts)}")
    
    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, 
        test_size=args.test_size,
        stratify=labels,
        random_state=42
    )
    
    logger.info(f"Train: {len(X_train)}, Test: {len(X_test)}")
    
    pipeline, metrics = train_model(
        X_train, y_train,
        X_val=X_test, y_val=y_test,
        max_features=args.max_features
    )
    
    # Create output directory
    os.makedirs(args.output_dir, exist_ok=True)
    save_model(pipeline, metrics, args.output_dir)
    
    # Quick test
    print("\n" + "=" * 60)
    print("QUICK TEST")
    print("=" * 60)
    test_messages = [
        "Your OTP is 847291. Valid for 10 minutes.",
        "FLAT 50% OFF! Shop now at Myntra. Use code: SAVE50",
        "You won Rs.5000000! Click to claim your prize NOW!",
        "Hey, are you free for dinner tonight?",
        "Your order #123456 has been shipped. Track: bit.ly/track"
    ]
    
    for msg in test_messages:
        pred = pipeline.predict([msg])[0]
        proba = pipeline.predict_proba([msg])[0]
        conf = proba[pred]
        print(f"\n  \"{msg[:55]}{'...' if len(msg)>55 else ''}\"")
        print(f"  → {INTENT_LABELS[pred]} ({conf:.0%})")
    
    print(f"\n✓ Model saved to {args.output_dir}/model.pkl")


if __name__ == "__main__":
    main()
