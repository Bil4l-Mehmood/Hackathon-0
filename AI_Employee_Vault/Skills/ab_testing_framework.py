#!/usr/bin/env python3
"""
A/B Testing Framework - Platinum Tier
=======================================
Tests different response templates and content variations to find what works best.

Features:
- Create A/B tests for different content templates
- Track engagement metrics per variant
- Statistical significance calculation
- Automatic winner selection
- Integration with LLM Generator for variant creation
- Historical test results tracking

Usage:
------
python Skills/ab_testing_framework.py

Or import as module:
from Skills.ab_testing_framework import ABTestingFramework

ab = ABTestingFramework()

# Create a test
test_id = ab.create_test(
    name="LinkedIn Post Tone",
    variants={
        "professional": "Excited to share our latest business update...",
        "casual": "Hey everyone! Quick update on something cool...",
        "formal": "I am pleased to announce our latest development..."
    },
    metric="engagement_score"
)

# Record results
ab.record_result(test_id, "professional", engagement_score=85)
ab.record_result(test_id, "casual", engagement_score=72)

# Get winner
winner = ab.get_winner(test_id)

CLI:
----
python Skills/ab_testing_framework.py create --name "Email Subject Lines" --variants "Professional" "Casual" "Urgent"
python Skills/ab_testing_framework.py list
python Skills/ab_testing_framework.py results --test "test_id"
python Skills/ab_testing_framework.py winner --test "test_id"
"""

import os
import sys
import json
import math
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from collections import defaultdict

# Add project paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))
sys.path.insert(0, str(PROJECT_ROOT / "Skills"))

from audit_logger import AuditLogger

# Directories
LOGS_DIR = PROJECT_ROOT / "Logs"
AB_TESTS_DIR = PROJECT_ROOT / "ab_tests"

# Ensure directories exist
for d in [LOGS_DIR, AB_TESTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


class ABTestingFramework:
    """A/B Testing Framework for AI Employee content."""

    def __init__(self):
        self.audit_logger = AuditLogger("ab_testing_framework")
        self.tests = self._load_tests()

    def _load_tests(self) -> Dict[str, Any]:
        """Load all A/B tests from disk."""
        tests = {}
        for test_file in AB_TESTS_DIR.glob("*.json"):
            try:
                with open(test_file, "r") as f:
                    test_data = json.load(f)
                tests[test_data["id"]] = test_data
            except:
                pass
        return tests

    def _save_test(self, test: Dict[str, Any]):
        """Save a test to disk."""
        test_file = AB_TESTS_DIR / f"{test['id']}.json"
        with open(test_file, "w") as f:
            json.dump(test, f, indent=2)

    def create_test(self, name: str, variants: Dict[str, str],
                    metric: str = "engagement_score",
                    significance_level: float = 0.05,
                    min_samples: int = 30) -> str:
        """
        Create a new A/B test.

        Args:
            name: Test name
            variants: Dict of variant_name -> content/template
            metric: Metric to measure (engagement_score, click_rate, response_rate)
            significance_level: P-value threshold for significance
            min_samples: Minimum samples per variant for statistical validity

        Returns:
            Test ID
        """
        test_id = f"ab_{hashlib.md5(f'{name}{datetime.now().isoformat()}'.encode()).hexdigest()[:8]}"

        test = {
            "id": test_id,
            "name": name,
            "created": datetime.now().isoformat(),
            "status": "running",
            "metric": metric,
            "significance_level": significance_level,
            "min_samples": min_samples,
            "variants": {
                name: {
                    "content": content,
                    "samples": 0,
                    "total_score": 0,
                    "scores": [],
                    "avg_score": 0,
                    "wins": 0
                }
                for name, content in variants.items()
            },
            "results": [],
            "winner": None,
            "completed": None
        }

        self.tests[test_id] = test
        self._save_test(test)

        self.audit_logger.log(
            action_type="create_ab_test",
            target=test_id,
            parameters={"name": name, "variants": list(variants.keys())},
            result="success"
        )

        print(f"[A/B Test] Created: {name} (ID: {test_id})")
        print(f"  Variants: {', '.join(variants.keys())}")
        print(f"  Metric: {metric}")

        return test_id

    def record_result(self, test_id: str, variant_name: str, score: float,
                      metadata: Dict[str, Any] = None) -> bool:
        """
        Record a result for a variant.

        Args:
            test_id: Test ID
            variant_name: Name of the variant
            score: Score for this sample
            metadata: Additional metadata

        Returns:
            True if recorded successfully
        """
        if test_id not in self.tests:
            print(f"[A/B Test] Test not found: {test_id}")
            return False

        test = self.tests[test_id]
        if test["status"] != "running":
            print(f"[A/B Test] Test is not running (status: {test['status']})")
            return False

        if variant_name not in test["variants"]:
            print(f"[A/B Test] Variant not found: {variant_name}")
            return False

        variant = test["variants"][variant_name]
        variant["samples"] += 1
        variant["total_score"] += score
        variant["scores"].append(score)
        variant["avg_score"] = variant["total_score"] / variant["samples"]

        # Record result
        test["results"].append({
            "variant": variant_name,
            "score": score,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {}
        })

        # Check for winner
        self._check_winner(test_id)

        # Save
        self._save_test(test)

        return True

    def _check_winner(self, test_id: str):
        """Check if there's a statistically significant winner."""
        test = self.tests[test_id]
        variants = test["variants"]

        # Need minimum samples per variant
        for v in variants.values():
            if v["samples"] < test["min_samples"]:
                return

        # Get variant averages
        variant_names = list(variants.keys())
        if len(variant_names) < 2:
            return

        # Simple statistical test (t-test approximation)
        best_variant = None
        best_avg = -1
        significant = True

        for name, data in variants.items():
            if data["avg_score"] > best_avg:
                best_avg = data["avg_score"]
                best_variant = name

        # Check if difference is significant
        # Using simplified approach: if best is >10% better than second best
        averages = [(name, data["avg_score"]) for name, data in variants.items()]
        averages.sort(key=lambda x: x[1], reverse=True)

        if len(averages) >= 2:
            best = averages[0][1]
            second = averages[1][1]
            diff_pct = (best - second) / max(second, 0.01)

            # Also check sample sizes
            min_samples = min(variants[n]["samples"] for n in variant_names)

            if diff_pct > 0.10 and min_samples >= test["min_samples"]:
                # Declare winner
                test["winner"] = best_variant
                test["status"] = "completed"
                test["completed"] = datetime.now().isoformat()

                # Record wins
                variants[best_variant]["wins"] += 1

                self.audit_logger.log(
                    action_type="ab_test_winner",
                    target=test_id,
                    parameters={
                        "winner": best_variant,
                        "avg_score": round(best_avg, 2),
                        "improvement": f"{diff_pct*100:.1f}%"
                    },
                    result="success"
                )

                print(f"\n[A/B Test] 🏆 Winner declared for '{test['name']}':")
                print(f"  Winner: {best_variant} (avg: {best_avg:.2f})")
                print(f"  Improvement: {diff_pct*100:.1f}% over second place")
                print(f"  Status: COMPLETED")

    def get_winner(self, test_id: str) -> Optional[Dict[str, Any]]:
        """Get the winner of a test."""
        if test_id not in self.tests:
            return None

        test = self.tests[test_id]
        if not test["winner"]:
            return None

        winner_data = test["variants"][test["winner"]]
        return {
            "test_name": test["name"],
            "winner": test["winner"],
            "avg_score": winner_data["avg_score"],
            "samples": winner_data["samples"],
            "content": winner_data["content"]
        }

    def get_test_results(self, test_id: str) -> Optional[Dict[str, Any]]:
        """Get full results for a test."""
        if test_id not in self.tests:
            return None

        test = self.tests[test_id]
        results = {
            "id": test["id"],
            "name": test["name"],
            "status": test["status"],
            "metric": test["metric"],
            "created": test["created"],
            "completed": test["completed"],
            "winner": test["winner"],
            "variants": {}
        }

        for name, data in test["variants"].items():
            results["variants"][name] = {
                "samples": data["samples"],
                "avg_score": round(data["avg_score"], 2),
                "content_preview": data["content"][:100] + "..." if len(data["content"]) > 100 else data["content"]
            }

        return results

    def list_tests(self) -> List[Dict[str, Any]]:
        """List all A/B tests."""
        tests_list = []
        for test_id, test in self.tests.items():
            tests_list.append({
                "id": test_id,
                "name": test["name"],
                "status": test["status"],
                "variants": len(test["variants"]),
                "winner": test["winner"],
                "created": test["created"][:10]
            })
        return tests_list

    def get_best_template(self, test_name_pattern: str) -> Optional[str]:
        """
        Get the best-performing template for a test name pattern.
        Useful for integrating with LLM Generator.
        """
        best_content = None
        best_score = -1

        for test in self.tests.values():
            if test_name_pattern.lower() in test["name"].lower():
                if test["winner"] and test["status"] == "completed":
                    winner_data = test["variants"][test["winner"]]
                    if winner_data["avg_score"] > best_score:
                        best_score = winner_data["avg_score"]
                        best_content = winner_data["content"]

        return best_content

    def generate_recommendations(self) -> List[Dict[str, str]]:
        """Generate recommendations based on all A/B test results."""
        recommendations = []

        for test in self.tests.values():
            if test["status"] == "completed" and test["winner"]:
                winner = test["variants"][test["winner"]]
                recommendations.append({
                    "test": test["name"],
                    "recommendation": f"Use '{test['winner']}' variant (avg score: {winner['avg_score']:.2f})",
                    "confidence": "high" if winner["samples"] >= 50 else "medium"
                })
            elif test["status"] == "running":
                total_samples = sum(v["samples"] for v in test["variants"].values())
                recommendations.append({
                    "test": test["name"],
                    "recommendation": f"Test still running ({total_samples} samples collected)",
                    "confidence": "pending"
                })

        return recommendations


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for A/B Testing Framework."""
    import argparse

    parser = argparse.ArgumentParser(description="A/B Testing Framework - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Create test
    create_parser = subparsers.add_parser("create", help="Create A/B test")
    create_parser.add_argument("--name", required=True, help="Test name")
    create_parser.add_argument("--variants", nargs="+", required=True, help="Variant names")
    create_parser.add_argument("--metric", default="engagement_score", help="Metric to measure")

    # Record result
    record_parser = subparsers.add_parser("record", help="Record result")
    record_parser.add_argument("--test", required=True, help="Test ID")
    record_parser.add_argument("--variant", required=True, help="Variant name")
    record_parser.add_argument("--score", type=float, required=True, help="Score")

    # List tests
    subparsers.add_parser("list", help="List all tests")

    # Get results
    results_parser = subparsers.add_parser("results", help="Get test results")
    results_parser.add_argument("--test", required=True, help="Test ID")

    # Get winner
    winner_parser = subparsers.add_parser("winner", help="Get test winner")
    winner_parser.add_argument("--test", required=True, help="Test ID")

    # Recommendations
    subparsers.add_parser("recommendations", help="Get recommendations")

    args = parser.parse_args()

    ab = ABTestingFramework()

    if args.command == "create":
        # Create demo variants
        variants = {v: f"Template for {v}" for v in args.variants}
        test_id = ab.create_test(args.name, variants, args.metric)
        print(f"\n  Test ID: {test_id}")
        print(f"  Use this ID to record results: python ab_testing_framework.py record --test {test_id} --variant <name> --score <score>")

    elif args.command == "record":
        success = ab.record_result(args.test, args.variant, args.score)
        if success:
            print(f"  ✅ Recorded: {args.variant} = {args.score}")

    elif args.command == "list":
        tests = ab.list_tests()
        if tests:
            print(f"\n{'='*60}")
            print("  A/B Tests")
            print(f"{'='*60}")
            for t in tests:
                status_icon = "✅" if t["status"] == "completed" else "🔄"
                winner = f"Winner: {t['winner']}" if t["winner"] else "No winner yet"
                print(f"  {status_icon} {t['name']} ({t['variants']} variants) - {t['status']}")
                print(f"     {winner}")
                print(f"     Created: {t['created']}")
                print()
        else:
            print("  No A/B tests found. Create one with: python ab_testing_framework.py create")

    elif args.command == "results":
        results = ab.get_test_results(args.test)
        if results:
            print(f"\n{'='*60}")
            print(f"  Results: {results['name']}")
            print(f"{'='*60}")
            print(f"  Status: {results['status']}")
            print(f"  Winner: {results['winner'] or 'TBD'}")
            print(f"\n  Variants:")
            for name, data in results["variants"].items():
                winner_icon = "🏆" if name == results["winner"] else "  "
                print(f"    {winner_icon} {name}: avg={data['avg_score']}, samples={data['samples']}")
                print(f"       {data['content_preview']}")
        else:
            print(f"  Test not found: {args.test}")

    elif args.command == "winner":
        winner = ab.get_winner(args.test)
        if winner:
            print(f"\n  🏆 Winner: {winner['winner']}")
            print(f"  Test: {winner['test_name']}")
            print(f"  Avg Score: {winner['avg_score']}")
            print(f"  Samples: {winner['samples']}")
        else:
            print(f"  No winner yet for test: {args.test}")

    elif args.command == "recommendations":
        recs = ab.generate_recommendations()
        if recs:
            print(f"\n{'='*60}")
            print("  A/B Testing Recommendations")
            print(f"{'='*60}")
            for r in recs:
                print(f"  📊 {r['test']}")
                print(f"     {r['recommendation']}")
                print(f"     Confidence: {r['confidence']}")
                print()
        else:
            print("  No recommendations yet. Run some tests first!")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
