#!/usr/bin/env python3
"""
ML Classifier - Platinum Tier
==============================
Machine learning-based classification for AI Employee Vault items.

Replaces keyword matching with TF-IDF + Naive Bayes classifier that:
- Learns from user corrections over time
- Provides confidence scores
- Falls back to keyword matching when model is untrained
- Persists training data and model

Features:
- TF-IDF vectorization of text content
- Multinomial Naive Bayes classification
- Incremental learning from user feedback
- Confidence scoring with probability
- Model persistence (joblib)
- Fallback to keyword matching for cold start

Usage:
------
# As a module:
from utils.ml_classifier import MLClassifier

classifier = MLClassifier()
domain, source, confidence = classifier.classify(content, filename)

# Train from existing data:
classifier.train_from_directory("Needs_Actions")
classifier.train_from_directory("Done")

# Learn from user correction:
classifier.learn(content, filename, "business", "linkedin")

# Retrain model:
classifier.retrain()

# Check model status:
print(classifier.get_stats())

Dependencies:
-------------
pip install scikit-learn joblib
"""

import os
import re
import json
import sys
from pathlib import Path
from datetime import datetime
from typing import Tuple, Dict, Any, List, Optional

# Try to import ML libraries
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.naive_bayes import MultinomialNB
    from sklearn.pipeline import Pipeline
    from sklearn.model_selection import cross_val_score
    import joblib
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
MODEL_DIR = PROJECT_ROOT / "ml_model"
MODEL_FILE = MODEL_DIR / "classifier_model.pkl"
TRAINING_DATA_FILE = MODEL_DIR / "training_data.json"
METADATA_FILE = MODEL_DIR / "metadata.json"

# Ensure directories exist
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# Fallback keyword patterns (for cold start)
PERSONAL_KEYWORDS = [
    'gmail', 'email', 'message', 'personal', 'family', 'friend',
    'whatsapp', 'chat', 'text', 'private', 'birthday', 'anniversary'
]

BUSINESS_KEYWORDS = [
    'linkedin', 'sales', 'client', 'project', 'business', 'lead',
    'partnership', 'twitter', 'tweet', 'facebook', 'social', 'marketing',
    'proposal', 'contract', 'invoice', 'meeting', 'presentation'
]

DOMAIN_PATTERNS = {
    'gmail': r'gmail|email|@.*\.com',
    'whatsapp': r'whatsapp|wa\.me|chat',
    'linkedin': r'linkedin|linked-in|sales|client|lead',
    'twitter': r'twitter|tweet|x\.com',
    'facebook': r'facebook|fb\.com|meta'
}


class MLClassifier:
    """Machine learning classifier for AI Employee Vault items."""

    def __init__(self):
        self.model = None
        self.training_data = []
        self.metadata = {
            "created": datetime.now().isoformat(),
            "last_trained": None,
            "training_samples": 0,
            "classes": [],
            "accuracy": None
        }
        self._load_model()
        self._load_training_data()

    def _load_model(self):
        """Load persisted model if available."""
        if MODEL_FILE.exists() and ML_AVAILABLE:
            try:
                self.model = joblib.load(MODEL_FILE)
                print(f"[ML] Model loaded from {MODEL_FILE}")
            except Exception as e:
                print(f"[ML] Failed to load model: {e}")
                self.model = None

    def _save_model(self):
        """Persist model to disk."""
        if self.model and ML_AVAILABLE:
            joblib.dump(self.model, MODEL_FILE)
            print(f"[ML] Model saved to {MODEL_FILE}")

    def _load_training_data(self):
        """Load persisted training data."""
        if TRAINING_DATA_FILE.exists():
            try:
                with open(TRAINING_DATA_FILE, "r") as f:
                    self.training_data = json.load(f)
                print(f"[ML] Loaded {len(self.training_data)} training samples")
            except Exception as e:
                print(f"[ML] Failed to load training data: {e}")
                self.training_data = []

    def _save_training_data(self):
        """Persist training data to disk."""
        with open(TRAINING_DATA_FILE, "w") as f:
            json.dump(self.training_data, f, indent=2)

    def _save_metadata(self):
        """Persist metadata to disk."""
        with open(METADATA_FILE, "w") as f:
            json.dump(self.metadata, f, indent=2)

    def _keyword_fallback(self, content: str, filename: str) -> Tuple[str, str, str]:
        """Fallback keyword-based classification for cold start."""
        content_lower = content.lower()
        filename_lower = filename.lower()
        combined = f"{content_lower} {filename_lower}"

        # Detect source
        detected_source = "unknown"
        for source, pattern in DOMAIN_PATTERNS.items():
            if re.search(pattern, combined, re.IGNORECASE):
                detected_source = source
                break

        # Count keyword matches
        personal_score = sum(1 for kw in PERSONAL_KEYWORDS if kw in combined)
        business_score = sum(1 for kw in BUSINESS_KEYWORDS if kw in combined)

        # Determine domain type
        if personal_score > business_score:
            domain_type = "personal"
        elif business_score > personal_score:
            domain_type = "business"
        else:
            domain_type = "personal"  # Default to personal for safety

        # Determine confidence (always low for fallback)
        max_score = max(personal_score, business_score)
        if max_score >= 3:
            confidence = "medium"
        else:
            confidence = "low"

        return domain_type, detected_source, confidence

    def train_from_directory(self, directory_path: str, label_mapping: Dict[str, str] = None):
        """
        Build training data from existing files in a directory.

        Args:
            directory_path: Path to directory with labeled files
            label_mapping: Optional mapping of filename patterns to labels
                          e.g., {"gmail_": "personal_gmail", "linkedin_": "business_linkedin"}
        """
        dir_path = Path(directory_path)
        if not dir_path.exists():
            print(f"[ML] Directory not found: {directory_path}")
            return 0

        count = 0
        for filepath in dir_path.glob("*.md"):
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()

                # Try to extract label from frontmatter
                fm = self._parse_frontmatter(content)
                domain = fm.get("domain", "")
                source = fm.get("source", "")

                # If no frontmatter, infer from filename
                if not domain:
                    domain, source, _ = self._keyword_fallback(content, filepath.name)

                label = f"{domain}_{source}"

                # Check if we already have this sample
                exists = any(
                    d["filename"] == filepath.name and d["label"] == label
                    for d in self.training_data
                )
                if not exists:
                    self.training_data.append({
                        "text": content[:2000],  # Truncate for performance
                        "label": label,
                        "domain": domain,
                        "source": source,
                        "filename": filepath.name,
                        "added": datetime.now().isoformat()
                    })
                    count += 1
            except Exception as e:
                print(f"[ML] Error processing {filepath.name}: {e}")

        if count > 0:
            self._save_training_data()
            print(f"[ML] Added {count} samples from {directory_path}")
            self.retrain()

        return count

    def learn(self, content: str, filename: str, domain: str, source: str):
        """
        Learn from a user correction or confirmed classification.

        Args:
            content: File content
            filename: Original filename
            domain: Correct domain type ("personal" or "business")
            source: Correct source ("gmail", "linkedin", etc.)
        """
        label = f"{domain}_{source}"

        # Remove any existing entry for this filename
        self.training_data = [
            d for d in self.training_data
            if d["filename"] != filename
        ]

        # Add corrected entry
        self.training_data.append({
            "text": content[:2000],
            "label": label,
            "domain": domain,
            "source": source,
            "filename": filename,
            "added": datetime.now().isoformat(),
            "corrected": True
        })

        self._save_training_data()
        print(f"[ML] Learned: {filename} -> {label}")

        # Retrain if we have enough new data
        corrected_count = sum(1 for d in self.training_data if d.get("corrected"))
        if corrected_count >= 3 or len(self.training_data) % 10 == 0:
            self.retrain()

    def retrain(self):
        """Retrain the model on all available training data."""
        if not ML_AVAILABLE:
            print("[ML] scikit-learn not available. Install with: pip install scikit-learn")
            return False

        if len(self.training_data) < 5:
            print(f"[ML] Need at least 5 training samples (have {len(self.training_data)})")
            # Still save metadata
            self.metadata["training_samples"] = len(self.training_data)
            self._save_metadata()
            return False

        print(f"[ML] Training model on {len(self.training_data)} samples...")

        texts = [d["text"] for d in self.training_data]
        labels = [d["label"] for d in self.training_data]

        # Create pipeline
        self.model = Pipeline([
            ("tfidf", TfidfVectorizer(
                max_features=5000,
                ngram_range=(1, 2),
                stop_words="english",
                min_df=1
            )),
            ("clf", MultinomialNB(alpha=0.1))
        ])

        # Train
        self.model.fit(texts, labels)

        # Evaluate (only if enough samples per class)
        if len(self.training_data) >= 10:
            # Check minimum samples per class
            from collections import Counter
            label_counts = Counter(labels)
            min_samples_per_class = min(label_counts.values())
            cv_folds = min(5, min_samples_per_class, len(set(labels)))
            
            if cv_folds >= 2:
                scores = cross_val_score(self.model, texts, labels, cv=cv_folds)
                accuracy = scores.mean()
                self.metadata["accuracy"] = round(accuracy, 3)
                print(f"[ML] Cross-validation accuracy: {accuracy:.3f} ({cv_folds}-fold)")
            else:
                # Use training accuracy as fallback
                train_accuracy = self.model.score(texts, labels)
                self.metadata["accuracy"] = round(train_accuracy, 3)
                print(f"[ML] Training accuracy: {train_accuracy:.3f} (CV not possible with small data)")

        # Update metadata
        self.metadata["last_trained"] = datetime.now().isoformat()
        self.metadata["training_samples"] = len(self.training_data)
        self.metadata["classes"] = list(set(labels))

        # Save everything
        self._save_model()
        self._save_metadata()

        print(f"[ML] Model trained! Classes: {self.metadata['classes']}")
        return True

    def classify(self, content: str, filename: str) -> Tuple[str, str, str]:
        """
        Classify content using ML model with keyword fallback.

        Returns:
            Tuple of (domain_type, source, confidence)
            domain_type: "personal" or "business"
            source: detected source (gmail, linkedin, etc.)
            confidence: "high", "medium", or "low"
        """
        # If ML model is available and trained
        if self.model and len(self.training_data) >= 5:
            try:
                # Predict
                prediction = self.model.predict([content])[0]
                probabilities = self.model.predict_proba([content])[0]
                max_prob = max(probabilities)

                # Parse prediction (format: "domain_source")
                parts = prediction.split("_", 1)
                domain_type = parts[0] if parts[0] in ("personal", "business") else "personal"
                source = parts[1] if len(parts) > 1 else "unknown"

                # Map probability to confidence level
                if max_prob >= 0.8:
                    confidence = "high"
                elif max_prob >= 0.5:
                    confidence = "medium"
                else:
                    confidence = "low"

                print(f"[ML] Classified: {filename} -> {domain_type}/{source} ({confidence}, prob={max_prob:.3f})")
                return domain_type, source, confidence

            except Exception as e:
                print(f"[ML] Classification error: {e}, falling back to keywords")

        # Fallback to keyword matching
        print(f"[ML] Using keyword fallback for: {filename}")
        return self._keyword_fallback(content, filename)

    def get_stats(self) -> Dict[str, Any]:
        """Get classifier statistics."""
        return {
            "ml_available": ML_AVAILABLE,
            "model_loaded": self.model is not None,
            "training_samples": len(self.training_data),
            "classes": self.metadata.get("classes", []),
            "last_trained": self.metadata.get("last_trained"),
            "accuracy": self.metadata.get("accuracy"),
            "corrected_samples": sum(1 for d in self.training_data if d.get("corrected"))
        }

    def get_training_data(self) -> List[Dict[str, Any]]:
        """Get all training data."""
        return self.training_data

    def remove_training_sample(self, filename: str):
        """Remove a training sample by filename."""
        before = len(self.training_data)
        self.training_data = [
            d for d in self.training_data
            if d["filename"] != filename
        ]
        removed = before - len(self.training_data)
        if removed > 0:
            self._save_training_data()
            print(f"[ML] Removed {removed} sample(s) for {filename}")

    @staticmethod
    def _parse_frontmatter(content: str) -> Dict[str, Any]:
        """Parse YAML-like frontmatter."""
        match = re.search(r"^---\n(.*?)\n---", content, re.DOTALL)
        if not match:
            return {}

        data = {}
        for line in match.group(1).split("\n"):
            if ":" in line:
                key, value = line.split(":", 1)
                data[key.strip()] = value.strip()
        return data


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for ML Classifier management."""
    import argparse

    parser = argparse.ArgumentParser(description="ML Classifier - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Train command
    train_parser = subparsers.add_parser("train", help="Train model from directories")
    train_parser.add_argument("--dirs", nargs="+", default=["Needs_Actions", "Done"],
                              help="Directories to train from")

    # Classify command
    classify_parser = subparsers.add_parser("classify", help="Classify a file")
    classify_parser.add_argument("file", help="File to classify")

    # Stats command
    subparsers.add_parser("stats", help="Show classifier statistics")

    # Learn command
    learn_parser = subparsers.add_parser("learn", help="Learn from a correction")
    learn_parser.add_argument("file", help="File that was corrected")
    learn_parser.add_argument("--domain", required=True, choices=["personal", "business"])
    learn_parser.add_argument("--source", required=True)

    # Retrain command
    subparsers.add_parser("retrain", help="Force retrain model")

    args = parser.parse_args()

    classifier = MLClassifier()

    if args.command == "train":
        total = 0
        for dir_name in args.dirs:
            dir_path = PROJECT_ROOT / dir_name
            total += classifier.train_from_directory(str(dir_path))
        print(f"\n[ML] Training complete. Total samples: {len(classifier.training_data)}")

    elif args.command == "classify":
        filepath = Path(args.file)
        if filepath.exists():
            content = filepath.read_text(encoding="utf-8")
            domain, source, confidence = classifier.classify(content, filepath.name)
            print(f"\n  Domain: {domain}")
            print(f"  Source: {source}")
            print(f"  Confidence: {confidence}")
        else:
            print(f"File not found: {args.file}")

    elif args.command == "stats":
        stats = classifier.get_stats()
        print("\n=== ML Classifier Statistics ===")
        print(f"  ML Available: {stats['ml_available']}")
        print(f"  Model Loaded: {stats['model_loaded']}")
        print(f"  Training Samples: {stats['training_samples']}")
        print(f"  Classes: {', '.join(stats['classes']) if stats['classes'] else 'None'}")
        print(f"  Accuracy: {stats['accuracy'] if stats['accuracy'] else 'N/A'}")
        print(f"  Corrected Samples: {stats['corrected_samples']}")
        print(f"  Last Trained: {stats['last_trained'] or 'Never'}")

    elif args.command == "learn":
        filepath = Path(args.file)
        if filepath.exists():
            content = filepath.read_text(encoding="utf-8")
            classifier.learn(content, filepath.name, args.domain, args.source)
        else:
            print(f"File not found: {args.file}")

    elif args.command == "retrain":
        classifier.retrain()

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
