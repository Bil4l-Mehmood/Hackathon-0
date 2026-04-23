#!/usr/bin/env python3
"""
AI Employee Vault - Web Dashboard (Platinum Tier)
==================================================
Flask-based web dashboard for monitoring and managing the AI Employee system.

Features:
- Real-time dashboard with watcher status, stats, and charts
- Approval workflow UI (approve/reject items)
- Audit log viewer with filtering
- Error log viewer
- Performance metrics
- Needs_Actions queue management

Usage:
------
python dashboard/app.py

Open browser to: http://localhost:5000
"""

import os
import sys
import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List

from flask import Flask, render_template, jsonify, request, redirect, url_for, flash

# Setup paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))

from audit_logger import AuditLogger

# Flask app
app = Flask(__name__)
app.secret_key = os.urandom(24)

# Directories
NEEDS_ACTIONS = PROJECT_ROOT / "Needs_Actions"
PENDING_APPROVAL = PROJECT_ROOT / "Pending_Approval"
APPROVED = PROJECT_ROOT / "Approved"
REJECTED = PROJECT_ROOT / "Rejected"
DONE = PROJECT_ROOT / "Done"
PLANS = PROJECT_ROOT / "Plans"
LOGS = PROJECT_ROOT / "Logs"
ERRORS = PROJECT_ROOT / "Errors"
BRIEFINGS = PROJECT_ROOT / "Briefings"

# Ensure directories exist
for d in [NEEDS_ACTIONS, PENDING_APPROVAL, APPROVED, REJECTED, DONE, PLANS, LOGS, ERRORS, BRIEFINGS]:
    d.mkdir(parents=True, exist_ok=True)


def read_file_safe(filepath: Path) -> str:
    """Read file content safely."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def parse_frontmatter(content: str) -> Dict[str, Any]:
    """Parse YAML-like frontmatter from markdown."""
    import re
    match = re.search(r"^---\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return {}
    
    data = {}
    for line in match.group(1).split("\n"):
        if ":" in line:
            key, value = line.split(":", 1)
            data[key.strip()] = value.strip()
    return data


def get_file_age(filepath: Path) -> str:
    """Get human-readable file age."""
    try:
        mtime = datetime.fromtimestamp(filepath.stat().st_mtime)
        age = datetime.now() - mtime
        if age.days > 0:
            return f"{age.days}d ago"
        elif age.seconds > 3600:
            return f"{age.seconds // 3600}h ago"
        elif age.seconds > 60:
            return f"{age.seconds // 60}m ago"
        else:
            return "Just now"
    except Exception:
        return "Unknown"


def get_file_age_seconds(filepath: Path) -> float:
    """Get file age in seconds."""
    try:
        mtime = datetime.fromtimestamp(filepath.stat().st_mtime)
        return (datetime.now() - mtime).total_seconds()
    except Exception:
        return 0


# ============================================================
# Routes
# ============================================================

@app.context_processor
def inject_stats():
    """Make stats available in all templates."""
    return {"stats": get_dashboard_stats()}


@app.route("/")
def index():
    """Main dashboard page."""
    return render_template("dashboard.html")


@app.route("/api/stats")
def api_stats():
    """API endpoint for real-time stats."""
    return jsonify(get_dashboard_stats())


@app.route("/api/watchers")
def api_watchers():
    """API endpoint for watcher status."""
    return jsonify(get_watcher_status())


def get_dashboard_stats() -> Dict[str, Any]:
    """Get dashboard statistics."""
    needs_actions = list(NEEDS_ACTIONS.glob("*.md"))
    pending = list(PENDING_APPROVAL.glob("*.md"))
    approved = list(APPROVED.glob("*.md"))
    rejected = list(REJECTED.glob("*.md"))
    done = list(DONE.glob("*.md"))
    plans = list(PLANS.glob("*.md"))
    error_files = list(ERRORS.glob("*.md"))
    briefings = list(BRIEFINGS.glob("*.md"))
    
    # Get today's audit log
    date_str = datetime.now().strftime("%Y%m%d")
    audit_file = LOGS / f"audit_{date_str}.json"
    audit_entries = []
    if audit_file.exists():
        try:
            audit_entries = json.loads(read_file_safe(audit_file))
        except:
            pass
    
    # Count by result
    success_count = sum(1 for e in audit_entries if e.get("result") == "success")
    failed_count = sum(1 for e in audit_entries if e.get("result") == "failed")
    
    # Count by actor
    actors = {}
    for e in audit_entries:
        actor = e.get("actor", "unknown")
        actors[actor] = actors.get(actor, 0) + 1
    
    # Recent errors
    error_logs = list(LOGS.glob("error_*.log"))
    recent_errors = []
    for log_file in sorted(error_logs, key=lambda f: f.stat().st_mtime, reverse=True)[:5]:
        content = read_file_safe(log_file)
        lines = content.strip().split("\n")
        recent_errors.append({
            "file": log_file.name,
            "last_error": lines[-1] if lines else "No errors",
            "time": get_file_age(log_file)
        })
    
    # Queue items with age
    queue_items = []
    for f in needs_actions[:10]:
        queue_items.append({
            "name": f.name,
            "age": get_file_age(f),
            "age_seconds": get_file_age_seconds(f)
        })
    
    pending_items = []
    for f in pending[:10]:
        content = read_file_safe(f)
        fm = parse_frontmatter(content)
        pending_items.append({
            "name": f.name,
            "type": fm.get("type", fm.get("domain", "unknown")),
            "age": get_file_age(f),
            "age_seconds": get_file_age_seconds(f)
        })
    
    return {
        "queues": {
            "needs_actions": len(needs_actions),
            "pending_approval": len(pending),
            "approved": len(approved),
            "rejected": len(rejected),
            "done": len(done),
            "plans": len(plans)
        },
        "audit": {
            "total_actions": len(audit_entries),
            "success": success_count,
            "failed": failed_count,
            "success_rate": round(success_count / max(len(audit_entries), 1) * 100, 1),
            "by_actor": actors
        },
        "errors": {
            "total": len(error_files),
            "recent": recent_errors
        },
        "briefings": len(briefings),
        "queue_items": queue_items,
        "pending_items": pending_items,
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }


def get_watcher_status() -> List[Dict[str, Any]]:
    """Get status of all watchers."""
    watchers = [
        {"name": "File System Watcher", "script": "watchers/filesystem_watcher.py", "interval": "Real-time"},
        {"name": "Gmail Watcher", "script": "watchers/gmail_watcher.py", "interval": "120s"},
        {"name": "LinkedIn Watcher", "script": "watchers/linkedin_watcher.py", "interval": "60s"},
        {"name": "WhatsApp Watcher", "script": "watchers/whatsapp_watcher.py", "interval": "30s"},
        {"name": "Facebook/Instagram Watcher", "script": "watchers/facebook_instagram_watcher.py", "interval": "60s"},
        {"name": "Twitter Watcher", "script": "watchers/twitter_watcher.py", "interval": "60s"}
    ]
    
    # Check for recent error logs
    for watcher in watchers:
        name = watcher["script"].split("/")[-1].replace(".py", "")
        date_str = datetime.now().strftime("%Y%m%d")
        error_log = LOGS / f"error_{name}_{date_str}.log"
        
        if error_log.exists():
            content = read_file_safe(error_log)
            lines = content.strip().split("\n")
            watcher["last_error"] = lines[-1] if lines else None
            watcher["error_count"] = len(lines)
            watcher["status"] = "error" if len(lines) > 0 else "unknown"
        else:
            watcher["status"] = "ok"
            watcher["last_error"] = None
            watcher["error_count"] = 0
    
    return watchers


@app.route("/approvals")
def approvals():
    """Approval management page."""
    pending = []
    for f in sorted(PENDING_APPROVAL.glob("*.md"), key=lambda x: x.stat().st_mtime):
        content = read_file_safe(f)
        fm = parse_frontmatter(content)
        pending.append({
            "name": f.name,
            "type": fm.get("type", fm.get("domain", "unknown")),
            "source": fm.get("source", "unknown"),
            "created": fm.get("created", "unknown"),
            "age": get_file_age(f),
            "content": content[:500] + "..." if len(content) > 500 else content
        })
    
    return render_template("approvals.html", pending=pending)


@app.route("/approve/<filename>", methods=["POST"])
def approve_file(filename):
    """Approve a pending item."""
    src = PENDING_APPROVAL / filename
    dst = APPROVED / filename
    if src.exists():
        shutil.move(str(src), str(dst))
        flash(f"✅ Approved: {filename}", "success")
    return redirect(url_for("approvals"))


@app.route("/reject/<filename>", methods=["POST"])
def reject_file(filename):
    """Reject a pending item."""
    reason = request.form.get("reason", "No reason provided")
    src = PENDING_APPROVAL / filename
    dst = REJECTED / filename
    if src.exists():
        # Add rejection reason
        content = read_file_safe(src)
        content += f"\n\n## Rejection Reason\n\n{reason}\n\n**Rejected:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        with open(src, "w") as f:
            f.write(content)
        shutil.move(str(src), str(dst))
        flash(f"❌ Rejected: {filename}", "error")
    return redirect(url_for("approvals"))


@app.route("/queue")
def queue():
    """Needs_Actions queue management page."""
    items = []
    for f in sorted(NEEDS_ACTIONS.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True):
        content = read_file_safe(f)
        fm = parse_frontmatter(content)
        items.append({
            "name": f.name,
            "type": fm.get("type", "unknown"),
            "priority": fm.get("priority", "normal"),
            "keywords": fm.get("keywords", ""),
            "age": get_file_age(f),
            "content": content[:300] + "..." if len(content) > 300 else content
        })
    
    return render_template("queue.html", items=items)


@app.route("/logs")
def logs():
    """Audit log viewer page."""
    # Get available log files
    audit_files = sorted(LOGS.glob("audit_*.json"), key=lambda x: x.name, reverse=True)
    error_files = sorted(LOGS.glob("error_*.log"), key=lambda x: x.stat().st_mtime, reverse=True)
    
    # Load selected log (default: today)
    date_str = request.args.get("date", datetime.now().strftime("%Y%m%d"))
    selected_audit = LOGS / f"audit_{date_str}.json"
    audit_entries = []
    if selected_audit.exists():
        try:
            audit_entries = json.loads(read_file_safe(selected_audit))
        except:
            pass
    
    # Load recent error logs
    error_logs = {}
    for f in error_files[:10]:
        error_logs[f.name] = read_file_safe(f)
    
    # Filter options
    filter_actor = request.args.get("actor", "")
    filter_result = request.args.get("result", "")
    
    if filter_actor:
        audit_entries = [e for e in audit_entries if e.get("actor") == filter_actor]
    if filter_result:
        audit_entries = [e for e in audit_entries if e.get("result") == filter_result]
    
    # Get unique actors for filter dropdown
    all_entries = []
    if selected_audit.exists():
        try:
            all_entries = json.loads(read_file_safe(selected_audit))
        except:
            pass
    actors = sorted(set(e.get("actor", "unknown") for e in all_entries))
    
    return render_template("logs.html", 
                          audit_entries=audit_entries[-100:],  # Last 100 entries
                          error_logs=error_logs,
                          audit_files=[f.name.replace("audit_", "").replace(".json", "") for f in audit_files],
                          selected_date=date_str,
                          actors=actors,
                          filter_actor=filter_actor,
                          filter_result=filter_result)


@app.route("/errors")
def errors():
    """Error files viewer page."""
    error_files = []
    for f in sorted(ERRORS.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True)[:50]:
        content = read_file_safe(f)
        fm = parse_frontmatter(content)
        error_files.append({
            "name": f.name,
            "component": fm.get("component", "unknown"),
            "error_type": fm.get("error_type", "unknown"),
            "timestamp": fm.get("timestamp", "unknown"),
            "content": content
        })
    
    return render_template("errors.html", error_files=error_files)


@app.route("/briefings")
def briefings():
    """CEO briefings viewer page."""
    briefing_files = []
    for f in sorted(BRIEFINGS.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True):
        content = read_file_safe(f)
        fm = parse_frontmatter(content)
        briefing_files.append({
            "name": f.name,
            "period": fm.get("period", "unknown"),
            "week": fm.get("week_number", "unknown"),
            "generated": fm.get("generated", "unknown"),
            "content": content
        })
    
    return render_template("briefings.html", briefings=briefing_files)


@app.route("/api/process-queue", methods=["POST"])
def api_process_queue():
    """API endpoint to trigger Cross Domain Integrator."""
    import subprocess
    try:
        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "Skills" / "cross_domain_integrator.py")],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(PROJECT_ROOT)
        )
        return jsonify({
            "status": "success",
            "stdout": result.stdout,
            "stderr": result.stderr
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/ml")
def ml_dashboard():
    """ML Classifier management page."""
    try:
        sys.path.insert(0, str(PROJECT_ROOT / "utils"))
        from ml_classifier import MLClassifier
        classifier = MLClassifier()
        stats = classifier.get_stats()
        training_data = classifier.get_training_data()
        return render_template("ml.html", stats=stats, training_data=training_data[:20])
    except Exception as e:
        # Return full stats structure so base template works
        error_stats = get_dashboard_stats()
        error_stats["ml_error"] = str(e)
        return render_template("ml.html", stats=error_stats, training_data=[])


@app.route("/api/ml/retrain", methods=["POST"])
def api_ml_retrain():
    """API endpoint to retrain ML classifier."""
    try:
        sys.path.insert(0, str(PROJECT_ROOT / "utils"))
        from ml_classifier import MLClassifier
        classifier = MLClassifier()
        # Train from directories
        for dir_name in ["Needs_Actions", "Done"]:
            dir_path = PROJECT_ROOT / dir_name
            classifier.train_from_directory(str(dir_path))
        return jsonify({"status": "success", "samples": len(classifier.training_data)})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/ml/learn", methods=["POST"])
def api_ml_learn():
    """API endpoint to teach ML classifier a correction."""
    data = request.json
    try:
        sys.path.insert(0, str(PROJECT_ROOT / "utils"))
        from ml_classifier import MLClassifier
        classifier = MLClassifier()
        # Find the file content
        for dir_name in ["Needs_Actions", "Done", "Pending_Approval"]:
            filepath = PROJECT_ROOT / dir_name / data.get("filename", "")
            if filepath.exists():
                content = read_file_safe(filepath)
                classifier.learn(content, data["filename"], data["domain"], data.get("source", "unknown"))
                return jsonify({"status": "success"})
        return jsonify({"status": "error", "message": "File not found"}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/llm")
def llm_page():
    """LLM Generator page."""
    try:
        sys.path.insert(0, str(PROJECT_ROOT / "utils"))
        from llm_generator import LLMGenerator
        gen = LLMGenerator()
        status = gen.get_status()
        return render_template("llm.html", status=status)
    except Exception as e:
        return render_template("llm.html", status={"error": str(e)})


@app.route("/api/llm/generate", methods=["POST"])
def api_llm_generate():
    """API endpoint to generate content with LLM."""
    data = request.json
    try:
        sys.path.insert(0, str(PROJECT_ROOT / "utils"))
        from llm_generator import LLMGenerator
        gen = LLMGenerator()

        content_type = data.get("type", "linkedin")
        tone = data.get("tone", "professional")

        if content_type == "linkedin":
            result = gen.generate_linkedin_post(data.get("lead", ""), tone)
        elif content_type == "email":
            result = gen.generate_email_response(
                data.get("original", ""),
                data.get("response_type", "sales_reply"),
                tone,
                data.get("sender_name")
            )
        elif content_type == "tweet":
            result = gen.generate_tweet(data.get("topic", ""), tone)
        elif content_type == "whatsapp":
            result = gen.generate_whatsapp_response(data.get("message", ""), "positive", tone)
        else:
            return jsonify({"status": "error", "message": "Unknown type"}), 400

        return jsonify({"status": "success", "content": result})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/run-skill/<skill_name>", methods=["POST"])
def api_run_skill(skill_name):
    """API endpoint to trigger a skill."""
    skill_map = {
        "cross_domain": "cross_domain_integrator.py",
        "linkedin_poster": "auto_linkedin_poster.py",
        "social_summary": "social_summary_generator.py",
        "twitter_generator": "twitter_post_generator.py",
        "hitl_handler": "hitl_approval_handler.py",
        "weekly_audit": "weekly_audit_briefer.py"
    }
    
    script = skill_map.get(skill_name)
    if not script:
        return jsonify({"status": "error", "message": "Unknown skill"}), 400
    
    import subprocess
    try:
        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "Skills" / script)],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=str(PROJECT_ROOT)
        )
        return jsonify({
            "status": "success",
            "stdout": result.stdout[:2000],
            "stderr": result.stderr[:2000]
        })
    except subprocess.TimeoutExpired:
        return jsonify({"status": "error", "message": "Skill timed out"}), 500
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


# ============================================================
# Main
# ============================================================

def main():
    print("=" * 60)
    print("  AI Employee Vault - Web Dashboard (Platinum Tier)")
    print("=" * 60)
    print()
    print("  Starting web server...")
    print("  Open your browser to: http://localhost:5000")
    print()
    print("  Press Ctrl+C to stop the server.")
    print("=" * 60)
    
    app.run(host="0.0.0.0", port=5000, debug=True)


if __name__ == "__main__":
    main()
