#!/usr/bin/env python3
"""
Predictive Analytics - Platinum Tier
=====================================
Analyzes patterns to predict bottlenecks, forecast revenue, and detect anomalies.

Features:
- Lead quality prediction (score incoming leads 0-100)
- Revenue forecasting based on pipeline data
- Anomaly detection in processing times
- Bottleneck prediction (before they occur)
- Trend analysis for weekly/monthly patterns
- Actionable recommendations

Uses:
- Statistical analysis (mean, std, trends)
- Simple ML (linear regression for forecasting)
- Rule-based anomaly detection

Usage:
------
python Skills/predictive_analytics.py

Or import as module:
from Skills.predictive_analytics import PredictiveAnalytics

analytics = PredictiveAnalytics()
report = analytics.generate_report()
print(report)

CLI:
----
python Skills/predictive_analytics.py report
python Skills/predictive_analytics.py forecast
python Skills/predictive_analytics.py anomalies
python Skills/predictive_analytics.py lead-score --content "Client needs website, budget $5000"
"""

import os
import sys
import re
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from collections import defaultdict

# Add project paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))
sys.path.insert(0, str(PROJECT_ROOT / "Skills"))

from audit_logger import AuditLogger

# Directories
NEEDS_ACTIONS = PROJECT_ROOT / "Needs_Actions"
PENDING_APPROVAL = PROJECT_ROOT / "Pending_Approval"
APPROVED = PROJECT_ROOT / "Approved"
REJECTED = PROJECT_ROOT / "Rejected"
DONE = PROJECT_ROOT / "Done"
LOGS_DIR = PROJECT_ROOT / "Logs"
BRIEFINGS = PROJECT_ROOT / "Briefings"
BUSINESS_GOALS = PROJECT_ROOT / "Business_Goals.md"

# Ensure directories exist
for d in [NEEDS_ACTIONS, PENDING_APPROVAL, APPROVED, REJECTED, DONE, LOGS_DIR, BRIEFINGS]:
    d.mkdir(parents=True, exist_ok=True)


class PredictiveAnalytics:
    """Predictive analytics engine for AI Employee Vault."""

    def __init__(self):
        self.audit_logger = AuditLogger("predictive_analytics")
        self.report_cache = {}

    # ============================================================
    # Lead Quality Scoring
    # ============================================================

    def score_lead(self, content: str) -> Dict[str, Any]:
        """
        Score a lead's quality from 0-100.

        Factors:
        - Budget mentioned (+20)
        - Timeline mentioned (+10)
        - Specific requirements (+15)
        - Business keywords (+20)
        - Source credibility (+15)
        - Urgency (+10)
        - Contact info (+10)
        """
        score = 0
        factors = {}
        content_lower = content.lower()

        # Budget detection
        budget_match = re.findall(r'\$([0-9,]+(?:\.[0-9]+)?)', content)
        if budget_match:
            budgets = [float(b.replace(',', '')) for b in budget_match]
            max_budget = max(budgets)
            if max_budget >= 10000:
                score += 20
                factors["budget"] = {"value": max_budget, "score": 20, "note": "High budget"}
            elif max_budget >= 5000:
                score += 15
                factors["budget"] = {"value": max_budget, "score": 15, "note": "Medium budget"}
            elif max_budget >= 1000:
                score += 10
                factors["budget"] = {"value": max_budget, "score": 10, "note": "Low budget"}
            else:
                score += 5
                factors["budget"] = {"value": max_budget, "score": 5, "note": "Very low budget"}
        else:
            factors["budget"] = {"value": 0, "score": 0, "note": "No budget mentioned"}

        # Timeline detection
        timeline_patterns = [
            (r'(?:deadline|due|by)\s+(?:next\s+)?(?:week|month)', 10),
            (r'(?:timeline|duration|timeframe)', 5),
            (r'(?:\d+)\s*(?:weeks?|months?|days?)', 10),
            (r'(?:urgent|asap|immediate|quick)', 10),
        ]
        timeline_score = 0
        for pattern, pts in timeline_patterns:
            if re.search(pattern, content_lower):
                timeline_score = max(timeline_score, pts)
        score += timeline_score
        factors["timeline"] = {"score": timeline_score, "note": "Timeline specified" if timeline_score > 0 else "No timeline"}

        # Specific requirements
        requirement_indicators = [
            r'(?:need|require|looking for|seeking|want)',
            r'(?:project|task|assignment|work)',
            r'(?:website|app|software|design|marketing|consulting)',
        ]
        req_count = sum(1 for p in requirement_indicators if re.search(p, content_lower))
        req_score = min(req_count * 5, 15)
        score += req_score
        factors["requirements"] = {"score": req_score, "note": f"{req_count} requirement indicators"}

        # Business keywords
        business_keywords = [
            'client', 'customer', 'business', 'company', 'enterprise',
            'contract', 'agreement', 'partnership', 'collaboration',
            'revenue', 'profit', 'growth', 'scale', 'roi'
        ]
        biz_count = sum(1 for kw in business_keywords if kw in content_lower)
        biz_score = min(biz_count * 4, 20)
        score += biz_score
        factors["business_keywords"] = {"score": biz_score, "note": f"{biz_count} business keywords"}

        # Source credibility
        source_indicators = {
            'linkedin': 15,
            'gmail': 10,
            'email': 10,
            'referral': 15,
            'client': 12,
        }
        source_score = 0
        for source, pts in source_indicators.items():
            if source in content_lower:
                source_score = max(source_score, pts)
        score += source_score
        factors["source"] = {"score": source_score, "note": "Credible source" if source_score > 10 else "Unknown source"}

        # Urgency
        urgency_keywords = ['urgent', 'asap', 'immediate', 'emergency', 'rush', 'deadline']
        urgency_count = sum(1 for kw in urgency_keywords if kw in content_lower)
        urgency_score = min(urgency_count * 5, 10)
        score += urgency_score
        factors["urgency"] = {"score": urgency_score, "note": f"{urgency_count} urgency indicators"}

        # Contact info
        contact_patterns = [
            r'[\w.+-]+@[\w-]+\.[\w.-]+',  # email
            r'\+?[\d\s-]{10,}',  # phone
            r'(?:contact|reach|call|email)\s+(?:me|us)',
        ]
        contact_count = sum(1 for p in contact_patterns if re.search(p, content_lower))
        contact_score = min(contact_count * 5, 10)
        score += contact_score
        factors["contact_info"] = {"score": contact_score, "note": f"{contact_count} contact indicators"}

        # Cap at 100
        score = min(score, 100)

        # Quality tier
        if score >= 80:
            tier = "A+ (Excellent)"
        elif score >= 60:
            tier = "A (Good)"
        elif score >= 40:
            tier = "B (Average)"
        elif score >= 20:
            tier = "C (Below Average)"
        else:
            tier = "D (Poor)"

        return {
            "total_score": score,
            "tier": tier,
            "factors": factors,
            "recommendation": self._lead_recommendation(score, tier)
        }

    def _lead_recommendation(self, score: int, tier: str) -> str:
        """Generate recommendation based on lead score."""
        if score >= 80:
            return "PRIORITY: Respond immediately. High-value lead with clear requirements."
        elif score >= 60:
            return "RESPOND TODAY: Good lead with solid potential. Schedule follow-up."
        elif score >= 40:
            return "RESPOND THIS WEEK: Average lead. Qualify further before committing."
        elif score >= 20:
            return "LOW PRIORITY: Below average. Consider if capacity allows."
        else:
            return "SKIP: Poor quality lead. Not worth the time investment."

    # ============================================================
    # Revenue Forecasting
    # ============================================================

    def forecast_revenue(self, days_ahead: int = 30) -> Dict[str, Any]:
        """
        Forecast revenue based on pipeline data.

        Analyzes:
        - Historical completed tasks
        - Current pipeline (Needs_Actions, Pending_Approval)
        - Budget mentions in leads
        - Conversion rates
        """
        # Analyze completed tasks for historical revenue
        done_files = list(DONE.glob("*.md"))
        pipeline_files = list(NEEDS_ACTIONS.glob("*.md")) + list(PENDING_APPROVAL.glob("*.md"))

        # Extract revenue from completed tasks
        historical_revenue = 0
        for f in done_files:
            try:
                content = f.read_text(encoding="utf-8")
                amounts = re.findall(r'\$([0-9,]+(?:\.[0-9]+)?)', content)
                for amount in amounts:
                    val = float(amount.replace(',', ''))
                    if val >= 100:  # Filter out small amounts
                        historical_revenue += val
            except:
                pass

        # Extract potential revenue from pipeline
        pipeline_revenue = 0
        pipeline_budgets = []
        for f in pipeline_files:
            try:
                content = f.read_text(encoding="utf-8")
                amounts = re.findall(r'\$([0-9,]+(?:\.[0-9]+)?)', content)
                for amount in amounts:
                    val = float(amount.replace(',', ''))
                    if val >= 100:
                        pipeline_budgets.append(val)
                        pipeline_revenue += val
            except:
                pass

        # Calculate conversion rate (approved / total processed)
        approved_count = len(list(APPROVED.glob("*.md")))
        rejected_count = len(list(REJECTED.glob("*.md")))
        total_processed = approved_count + rejected_count
        conversion_rate = approved_count / max(total_processed, 1)

        # Forecast based on pipeline and conversion rate
        expected_pipeline = pipeline_revenue * conversion_rate

        # Simple trend (assume linear growth)
        daily_rate = historical_revenue / max(len(done_files), 1)
        forecast_30d = daily_rate * days_ahead

        # Combined forecast (weighted average)
        forecast = (expected_pipeline * 0.6) + (forecast_30d * 0.4)

        # Confidence level
        if len(done_files) >= 20:
            confidence = "high"
        elif len(done_files) >= 10:
            confidence = "medium"
        else:
            confidence = "low"

        return {
            "historical_revenue": round(historical_revenue, 2),
            "pipeline_potential": round(pipeline_revenue, 2),
            "expected_revenue": round(expected_pipeline, 2),
            "forecast_30d": round(forecast, 2),
            "conversion_rate": round(conversion_rate * 100, 1),
            "daily_average": round(daily_rate, 2),
            "confidence": confidence,
            "data_points": {
                "completed_tasks": len(done_files),
                "pipeline_items": len(pipeline_files),
                "approved": approved_count,
                "rejected": rejected_count
            }
        }

    # ============================================================
    # Anomaly Detection
    # ============================================================

    def detect_anomalies(self) -> List[Dict[str, Any]]:
        """
        Detect anomalies in processing patterns.

        Checks:
        - Processing time spikes
        - Error rate spikes
        - Unusual queue buildup
        - Revenue anomalies
        """
        anomalies = []

        # Check queue age anomalies
        for dir_path, dir_name in [(NEEDS_ACTIONS, "Needs_Actions"), (PENDING_APPROVAL, "Pending_Approval")]:
            for f in dir_path.glob("*.md"):
                try:
                    age_hours = (datetime.now() - datetime.fromtimestamp(f.stat().st_mtime)).total_seconds() / 3600
                    if age_hours > 72:  # Older than 3 days
                        anomalies.append({
                            "type": "stale_item",
                            "severity": "high" if age_hours > 168 else "medium",
                            "location": dir_name,
                            "item": f.name,
                            "age_hours": round(age_hours, 1),
                            "message": f"Item in {dir_name} is {age_hours:.0f}h old (threshold: 72h)"
                        })
                except:
                    pass

        # Check error rate from audit logs
        date_str = datetime.now().strftime("%Y%m%d")
        audit_file = LOGS_DIR / f"audit_{date_str}.json"
        if audit_file.exists():
            try:
                with open(audit_file, "r") as f:
                    entries = json.load(f)

                total = len(entries)
                failed = sum(1 for e in entries if e.get("result") == "failed")
                error_rate = failed / max(total, 1)

                if error_rate > 0.2:  # More than 20% errors
                    anomalies.append({
                        "type": "high_error_rate",
                        "severity": "high",
                        "error_rate": round(error_rate * 100, 1),
                        "message": f"Error rate is {error_rate*100:.1f}% (threshold: 20%)"
                    })
                elif error_rate > 0.1:
                    anomalies.append({
                        "type": "elevated_error_rate",
                        "severity": "medium",
                        "error_rate": round(error_rate * 100, 1),
                        "message": f"Error rate is {error_rate*100:.1f}% (threshold: 10%)"
                    })
            except:
                pass

        # Check for sudden queue spikes
        queue_count = len(list(NEEDS_ACTIONS.glob("*.md")))
        if queue_count > 50:
            anomalies.append({
                "type": "queue_overflow",
                "severity": "high",
                "queue_size": queue_count,
                "message": f"Queue has {queue_count} items (threshold: 50)"
            })
        elif queue_count > 20:
            anomalies.append({
                "type": "queue_buildup",
                "severity": "medium",
                "queue_size": queue_count,
                "message": f"Queue has {queue_count} items (threshold: 20)"
            })

        # Check for approval bottlenecks
        pending_count = len(list(PENDING_APPROVAL.glob("*.md")))
        if pending_count > 30:
            anomalies.append({
                "type": "approval_bottleneck",
                "severity": "high",
                "pending_count": pending_count,
                "message": f"{pending_count} items awaiting approval (threshold: 30)"
            })

        return anomalies

    # ============================================================
    # Bottleneck Prediction
    # ============================================================

    def predict_bottlenecks(self) -> List[Dict[str, Any]]:
        """
        Predict bottlenecks before they occur.

        Analyzes:
        - Processing rate trends
        - Queue growth rate
        - Approval turnaround time
        - Error patterns
        """
        predictions = []

        # Analyze queue growth rate
        queue_items = list(NEEDS_ACTIONS.glob("*.md"))
        if queue_items:
            ages = []
            for f in queue_items:
                try:
                    age_hours = (datetime.now() - datetime.fromtimestamp(f.stat().st_mtime)).total_seconds() / 3600
                    ages.append(age_hours)
                except:
                    pass

            if ages:
                avg_age = sum(ages) / len(ages)
                if avg_age > 24:
                    predictions.append({
                        "type": "processing_slowdown",
                        "probability": "high" if avg_age > 48 else "medium",
                        "current_avg_age_hours": round(avg_age, 1),
                        "message": f"Processing is slowing down. Average queue age: {avg_age:.1f}h",
                        "recommendation": "Increase processing frequency or add more processing capacity"
                    })

        # Predict approval bottleneck
        pending_items = list(PENDING_APPROVAL.glob("*.md"))
        if len(pending_items) > 10:
            predictions.append({
                "type": "approval_backlog",
                "probability": "high" if len(pending_items) > 20 else "medium",
                "pending_count": len(pending_items),
                "message": f"Approval backlog building ({len(pending_items)} items)",
                "recommendation": "Review and approve/reject pending items to prevent delays"
            })

        # Predict error cascade
        error_logs = list(LOGS_DIR.glob("error_*.log"))
        total_errors = 0
        for log in error_logs:
            try:
                with open(log, "r") as f:
                    total_errors += len(f.readlines())
            except:
                pass

        if total_errors > 50:
            predictions.append({
                "type": "error_cascade",
                "probability": "high" if total_errors > 100 else "medium",
                "total_errors": total_errors,
                "message": f"High error count ({total_errors}) may lead to system degradation",
                "recommendation": "Review error logs and fix root causes"
            })

        return predictions

    # ============================================================
    # Trend Analysis
    # ============================================================

    def analyze_trends(self, days: int = 7) -> Dict[str, Any]:
        """
        Analyze trends over the specified period.

        Returns:
        - Daily processing rate
        - Error trends
        - Queue trends
        - Revenue trends
        """
        trends = {
            "period_days": days,
            "daily_stats": [],
            "overall": {}
        }

        for i in range(days):
            date = datetime.now() - timedelta(days=i)
            date_str = date.strftime("%Y%m%d")

            # Count files by date (approximate)
            done_count = 0
            for f in DONE.glob("*.md"):
                try:
                    mtime = datetime.fromtimestamp(f.stat().st_mtime)
                    if mtime.date() == date.date():
                        done_count += 1
                except:
                    pass

            # Count errors
            error_count = 0
            for log in LOGS_DIR.glob(f"error_*_{date_str}.log"):
                try:
                    with open(log, "r") as fh:
                        error_count += len(fh.readlines())
                except:
                    pass

            trends["daily_stats"].append({
                "date": date.strftime("%Y-%m-%d"),
                "completed": done_count,
                "errors": error_count
            })

        # Overall stats
        total_completed = sum(d["completed"] for d in trends["daily_stats"])
        total_errors = sum(d["errors"] for d in trends["daily_stats"])
        trends["overall"] = {
            "total_completed": total_completed,
            "total_errors": total_errors,
            "avg_daily_completed": round(total_completed / max(days, 1), 1),
            "avg_daily_errors": round(total_errors / max(days, 1), 1),
            "error_rate": round(total_errors / max(total_completed + total_errors, 1) * 100, 1)
        }

        return trends

    # ============================================================
    # Recommendations Engine
    # ============================================================

    def generate_recommendations(self) -> List[Dict[str, str]]:
        """Generate actionable recommendations based on all analysis."""
        recommendations = []

        # Check queue health
        queue_count = len(list(NEEDS_ACTIONS.glob("*.md")))
        if queue_count > 20:
            recommendations.append({
                "priority": "high",
                "category": "queue",
                "action": "Process queue backlog",
                "detail": f"{queue_count} items waiting. Run Cross Domain Integrator to process."
            })

        # Check approval queue
        pending_count = len(list(PENDING_APPROVAL.glob("*.md")))
        if pending_count > 10:
            recommendations.append({
                "priority": "high",
                "category": "approvals",
                "action": "Clear approval queue",
                "detail": f"{pending_count} items awaiting review. Approve or reject to unblock workflow."
            })

        # Check error rate
        anomalies = self.detect_anomalies()
        high_severity = [a for a in anomalies if a.get("severity") == "high"]
        if high_severity:
            recommendations.append({
                "priority": "critical",
                "category": "errors",
                "action": "Address critical errors",
                "detail": f"{len(high_severity)} high-severity anomalies detected. Check /errors dashboard."
            })

        # Revenue opportunity
        forecast = self.forecast_revenue()
        if forecast["pipeline_potential"] > 0:
            recommendations.append({
                "priority": "medium",
                "category": "revenue",
                "action": "Follow up on pipeline leads",
                "detail": f"${forecast['pipeline_potential']:,.2f} in pipeline. Focus on high-score leads."
            })

        # ML model training
        try:
            sys.path.insert(0, str(PROJECT_ROOT / "utils"))
            from ml_classifier import MLClassifier
            classifier = MLClassifier()
            stats = classifier.get_stats()
            if stats["training_samples"] < 20:
                recommendations.append({
                    "priority": "low",
                    "category": "ml",
                    "action": "Train ML classifier",
                    "detail": f"Only {stats['training_samples']} training samples. More data improves accuracy."
                })
        except:
            pass

        # Sort by priority
        priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        recommendations.sort(key=lambda r: priority_order.get(r["priority"], 99))

        return recommendations

    # ============================================================
    # Report Generation
    # ============================================================

    def generate_report(self) -> Dict[str, Any]:
        """Generate comprehensive analytics report."""
        report = {
            "timestamp": datetime.now().isoformat(),
            "lead_scoring": "Use score_lead(content) to score individual leads",
            "revenue_forecast": self.forecast_revenue(),
            "anomalies": self.detect_anomalies(),
            "bottleneck_predictions": self.predict_bottlenecks(),
            "trends": self.analyze_trends(),
            "recommendations": self.generate_recommendations()
        }

        # Save report
        report_file = LOGS_DIR / f"analytics_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, "w") as f:
            json.dump(report, f, indent=2, default=str)

        self.audit_logger.log(
            action_type="generate_analytics_report",
            target=str(report_file),
            result="success",
            details={"anomalies": len(report["anomalies"]), "predictions": len(report["bottleneck_predictions"])}
        )

        return report


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for Predictive Analytics."""
    import argparse

    parser = argparse.ArgumentParser(description="Predictive Analytics - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Report command
    subparsers.add_parser("report", help="Generate full analytics report")

    # Forecast command
    subparsers.add_parser("forecast", help="Show revenue forecast")

    # Anomalies command
    subparsers.add_parser("anomalies", help="Detect anomalies")

    # Lead score command
    score_parser = subparsers.add_parser("lead-score", help="Score a lead")
    score_parser.add_argument("--content", required=True, help="Lead content to score")
    score_parser.add_argument("--file", help="Score lead from file")

    # Trends command
    trends_parser = subparsers.add_parser("trends", help="Show trends")
    trends_parser.add_argument("--days", type=int, default=7, help="Number of days to analyze")

    args = parser.parse_args()

    analytics = PredictiveAnalytics()

    if args.command == "report":
        report = analytics.generate_report()
        print("\n" + "=" * 60)
        print("  PREDICTIVE ANALYTICS REPORT")
        print("=" * 60)

        print(f"\n  Revenue Forecast:")
        fc = report["revenue_forecast"]
        print(f"    Historical: ${fc['historical_revenue']:,.2f}")
        print(f"    Pipeline: ${fc['pipeline_potential']:,.2f}")
        print(f"    Expected: ${fc['expected_revenue']:,.2f}")
        print(f"    30-day Forecast: ${fc['forecast_30d']:,.2f}")
        print(f"    Confidence: {fc['confidence']}")

        print(f"\n  Anomalies: {len(report['anomalies'])}")
        for a in report["anomalies"][:5]:
            print(f"    [{a['severity'].upper()}] {a['message']}")

        print(f"\n  Bottleneck Predictions: {len(report['bottleneck_predictions'])}")
        for p in report["bottleneck_predictions"]:
            print(f"    [{p['probability'].upper()}] {p['message']}")

        print(f"\n  Recommendations:")
        for r in report["recommendations"]:
            print(f"    [{r['priority'].upper()}] {r['action']}: {r['detail']}")

    elif args.command == "forecast":
        fc = analytics.forecast_revenue()
        print("\n=== Revenue Forecast ===")
        print(f"  Historical Revenue: ${fc['historical_revenue']:,.2f}")
        print(f"  Pipeline Potential: ${fc['pipeline_potential']:,.2f}")
        print(f"  Expected Revenue:   ${fc['expected_revenue']:,.2f}")
        print(f"  30-Day Forecast:    ${fc['forecast_30d']:,.2f}")
        print(f"  Conversion Rate:    {fc['conversion_rate']}%")
        print(f"  Daily Average:      ${fc['daily_average']:,.2f}")
        print(f"  Confidence:         {fc['confidence']}")

    elif args.command == "anomalies":
        anomalies = analytics.detect_anomalies()
        print(f"\n=== Anomaly Detection ({len(anomalies)} found) ===")
        if anomalies:
            for a in anomalies:
                icon = "🔴" if a["severity"] == "high" else "🟡"
                print(f"  {icon} [{a['severity'].upper()}] {a['message']}")
        else:
            print("  ✅ No anomalies detected")

    elif args.command == "lead-score":
        content = args.content
        if args.file:
            filepath = Path(args.file)
            if filepath.exists():
                content = filepath.read_text(encoding="utf-8")
            else:
                print(f"File not found: {args.file}")
                return

        result = analytics.score_lead(content)
        print(f"\n=== Lead Score: {result['total_score']}/100 ===")
        print(f"  Tier: {result['tier']}")
        print(f"\n  Factors:")
        for factor, details in result["factors"].items():
            print(f"    {factor}: {details.get('score', 'N/A')} - {details.get('note', '')}")
        print(f"\n  Recommendation: {result['recommendation']}")

    elif args.command == "trends":
        trends = analytics.analyze_trends(args.days)
        print(f"\n=== Trends (Last {args.days} Days) ===")
        print(f"  Total Completed: {trends['overall']['total_completed']}")
        print(f"  Total Errors: {trends['overall']['total_errors']}")
        print(f"  Avg Daily Completed: {trends['overall']['avg_daily_completed']}")
        print(f"  Avg Daily Errors: {trends['overall']['avg_daily_errors']}")
        print(f"  Error Rate: {trends['overall']['error_rate']}%")
        print(f"\n  Daily Breakdown:")
        for day in trends["daily_stats"]:
            print(f"    {day['date']}: {day['completed']} completed, {day['errors']} errors")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
