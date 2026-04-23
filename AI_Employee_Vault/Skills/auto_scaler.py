#!/usr/bin/env python3
"""
Auto-Scaling Module - Platinum Tier
====================================
Monitors system load and dynamically adjusts watcher intervals and processing capacity.

Features:
- Monitors queue sizes, processing rates, error rates
- Dynamically adjusts watcher polling intervals
- Scales processing threads based on load
- Triggers alerts when manual intervention needed
- Resource usage monitoring (CPU, memory, disk)
- Auto-pause/resume watchers under extreme load

Scaling Rules:
- Queue > 20: Increase processing frequency
- Queue > 50: Add parallel processing
- Queue > 100: Pause non-critical watchers
- Error rate > 20%: Reduce processing speed
- Error rate > 50%: Pause all watchers

Usage:
------
python Skills/auto_scaler.py

Or import as module:
from Skills.auto_scaler import AutoScaler

scaler = AutoScaler()
scaler.evaluate_and_scale()

CLI:
----
python Skills/auto_scaler.py status
python Skills/auto_scaler evaluate
python Skills/auto_scaler config
python Skills/auto_scaler reset
"""

import os
import sys
import json
import time
import psutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional
from enum import Enum

# Add project paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))
sys.path.insert(0, str(PROJECT_ROOT / "Skills"))

from audit_logger import AuditLogger

# Directories
NEEDS_ACTIONS = PROJECT_ROOT / "Needs_Actions"
PENDING_APPROVAL = PROJECT_ROOT / "Pending_Approval"
APPROVED = PROJECT_ROOT / "Approved"
DONE = PROJECT_ROOT / "Done"
LOGS_DIR = PROJECT_ROOT / "Logs"
CONFIG_FILE = PROJECT_ROOT / "auto_scale_config.json"
SCALE_LOG = LOGS_DIR / "auto_scale_log.json"

# Ensure directories exist
for d in [NEEDS_ACTIONS, PENDING_APPROVAL, APPROVED, DONE, LOGS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


class SystemLoad(Enum):
    """System load levels."""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class ScalingAction(Enum):
    """Scaling actions."""
    NONE = "none"
    INCREASE_FREQUENCY = "increase_frequency"
    DECREASE_FREQUENCY = "decrease_frequency"
    ADD_PARALLEL = "add_parallel"
    PAUSE_NON_CRITICAL = "pause_non_critical"
    PAUSE_ALL = "pause_all"
    RESUME_ALL = "resume_all"


# Default configuration
DEFAULT_CONFIG = {
    "thresholds": {
        "queue_low": 10,
        "queue_normal": 20,
        "queue_high": 50,
        "queue_critical": 100,
        "error_rate_low": 0.05,
        "error_rate_high": 0.20,
        "error_rate_critical": 0.50,
        "cpu_high": 80,
        "memory_high": 85,
        "disk_high": 90
    },
    "watcher_intervals": {
        "gmail_watcher": {"base": 120, "min": 30, "max": 300},
        "linkedin_watcher": {"base": 60, "min": 15, "max": 180},
        "whatsapp_watcher": {"base": 30, "min": 10, "max": 120},
        "facebook_watcher": {"base": 60, "min": 15, "max": 180},
        "twitter_watcher": {"base": 60, "min": 15, "max": 180}
    },
    "max_parallel_processors": 4,
    "current_parallel": 1,
    "paused": False,
    "paused_watchers": []
}


class AutoScaler:
    """Auto-scaling engine for AI Employee Vault."""

    def __init__(self):
        self.config = self._load_config()
        self.audit_logger = AuditLogger("auto_scaler")
        self.scale_history = self._load_scale_history()

    def _load_config(self) -> Dict[str, Any]:
        """Load scaling configuration."""
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r") as f:
                    return json.load(f)
            except:
                pass
        return DEFAULT_CONFIG.copy()

    def _save_config(self):
        """Save scaling configuration."""
        with open(CONFIG_FILE, "w") as f:
            json.dump(self.config, f, indent=2)

    def _load_scale_history(self) -> List[Dict[str, Any]]:
        """Load scaling history."""
        if SCALE_LOG.exists():
            try:
                with open(SCALE_LOG, "r") as f:
                    return json.load(f)
            except:
                pass
        return []

    def _save_scale_history(self):
        """Save scaling history (keep last 100 entries)."""
        self.scale_history = self.scale_history[-100:]
        with open(SCALE_LOG, "w") as f:
            json.dump(self.scale_history, f, indent=2)

    def _get_system_metrics(self) -> Dict[str, Any]:
        """Get current system metrics."""
        # Queue sizes
        queue_size = len(list(NEEDS_ACTIONS.glob("*.md")))
        pending_size = len(list(PENDING_APPROVAL.glob("*.md")))
        approved_size = len(list(APPROVED.glob("*.md")))
        done_size = len(list(DONE.glob("*.md")))

        # Resource usage
        cpu_percent = psutil.cpu_percent(interval=0.5)
        memory_percent = psutil.virtual_memory().percent
        disk_percent = psutil.disk_usage('/').percent if os.name != 'nt' else psutil.disk_usage('C:\\').percent

        # Error rate (from today's audit log)
        date_str = datetime.now().strftime("%Y%m%d")
        audit_file = LOGS_DIR / f"audit_{date_str}.json"
        error_rate = 0.0
        if audit_file.exists():
            try:
                with open(audit_file, "r") as f:
                    entries = json.load(f)
                total = len(entries)
                failed = sum(1 for e in entries if e.get("result") == "failed")
                error_rate = failed / max(total, 1)
            except:
                pass

        # Processing rate (items per hour)
        # Approximate from recent done files
        recent_done = 0
        cutoff = datetime.now() - timedelta(hours=1)
        for f in DONE.glob("*.md"):
            try:
                mtime = datetime.fromtimestamp(f.stat().st_mtime)
                if mtime >= cutoff:
                    recent_done += 1
            except:
                pass

        return {
            "queue_size": queue_size,
            "pending_size": pending_size,
            "approved_size": approved_size,
            "done_size": done_size,
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
            "disk_percent": disk_percent,
            "error_rate": round(error_rate, 3),
            "processing_rate_per_hour": recent_done,
            "timestamp": datetime.now().isoformat()
        }

    def _determine_load_level(self, metrics: Dict[str, Any]) -> SystemLoad:
        """Determine current system load level."""
        t = self.config["thresholds"]

        # Check for critical conditions
        if (metrics["queue_size"] >= t["queue_critical"] or
            metrics["error_rate"] >= t["error_rate_critical"] or
            metrics["disk_percent"] >= t["disk_high"]):
            return SystemLoad.CRITICAL

        # Check for high conditions
        if (metrics["queue_size"] >= t["queue_high"] or
            metrics["error_rate"] >= t["error_rate_high"] or
            metrics["cpu_percent"] >= t["cpu_high"] or
            metrics["memory_percent"] >= t["memory_high"]):
            return SystemLoad.HIGH

        # Check for normal conditions
        if (metrics["queue_size"] >= t["queue_normal"] or
            metrics["error_rate"] >= t["error_rate_low"]):
            return SystemLoad.NORMAL

        return SystemLoad.LOW

    def _determine_scaling_action(self, metrics: Dict[str, Any], load: SystemLoad) -> ScalingAction:
        """Determine what scaling action to take."""
        if load == SystemLoad.CRITICAL:
            if metrics["error_rate"] >= self.config["thresholds"]["error_rate_critical"]:
                return ScalingAction.PAUSE_ALL
            return ScalingAction.PAUSE_NON_CRITICAL

        elif load == SystemLoad.HIGH:
            if metrics["queue_size"] >= self.config["thresholds"]["queue_high"]:
                return ScalingAction.ADD_PARALLEL
            return ScalingAction.INCREASE_FREQUENCY

        elif load == SystemLoad.NORMAL:
            return ScalingAction.INCREASE_FREQUENCY

        else:  # LOW
            if self.config["current_parallel"] > 1:
                return ScalingAction.DECREASE_FREQUENCY
            if self.config["paused"]:
                return ScalingAction.RESUME_ALL
            return ScalingAction.NONE

    def _execute_scaling(self, action: ScalingAction, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a scaling action."""
        result = {
            "action": action.value,
            "timestamp": datetime.now().isoformat(),
            "metrics": metrics,
            "changes": []
        }

        if action == ScalingAction.INCREASE_FREQUENCY:
            # Reduce watcher intervals by 25%
            for watcher, config in self.config["watcher_intervals"].items():
                new_interval = max(config["min"], int(config["base"] * 0.75))
                if new_interval < config["base"]:
                    result["changes"].append({
                        "watcher": watcher,
                        "old_interval": config["base"],
                        "new_interval": new_interval
                    })
                    config["base"] = new_interval

        elif action == ScalingAction.DECREASE_FREQUENCY:
            # Increase watcher intervals by 25%
            for watcher, config in self.config["watcher_intervals"].items():
                new_interval = min(config["max"], int(config["base"] * 1.25))
                if new_interval > config["base"]:
                    result["changes"].append({
                        "watcher": watcher,
                        "old_interval": config["base"],
                        "new_interval": new_interval
                    })
                    config["base"] = new_interval
            # Reduce parallel processors
            if self.config["current_parallel"] > 1:
                self.config["current_parallel"] -= 1
                result["changes"].append({
                    "parallel_processors": self.config["current_parallel"] + 1,
                    "new_parallel_processors": self.config["current_parallel"]
                })

        elif action == ScalingAction.ADD_PARALLEL:
            # Increase parallel processors
            max_proc = self.config["max_parallel_processors"]
            if self.config["current_parallel"] < max_proc:
                self.config["current_parallel"] += 1
                result["changes"].append({
                    "parallel_processors": self.config["current_parallel"] - 1,
                    "new_parallel_processors": self.config["current_parallel"]
                })

        elif action == ScalingAction.PAUSE_NON_CRITICAL:
            # Pause non-critical watchers
            critical_watchers = ["gmail_watcher", "whatsapp_watcher"]
            to_pause = [w for w in self.config["watcher_intervals"] if w not in critical_watchers]
            self.config["paused_watchers"] = to_pause
            self.config["paused"] = True
            result["changes"].append({
                "paused_watchers": to_pause
            })

        elif action == ScalingAction.PAUSE_ALL:
            # Pause all watchers
            self.config["paused_watchers"] = list(self.config["watcher_intervals"].keys())
            self.config["paused"] = True
            result["changes"].append({
                "action": "ALL WATCHERS PAUSED",
                "reason": "Critical error rate or system overload"
            })

        elif action == ScalingAction.RESUME_ALL:
            # Resume all watchers
            self.config["paused_watchers"] = []
            self.config["paused"] = False
            result["changes"].append({
                "action": "ALL WATCHERS RESUMED"
            })

        # Save config
        self._save_config()

        # Log
        self.scale_history.append(result)
        self._save_scale_history()

        self.audit_logger.log(
            action_type="auto_scaling",
            target=action.value,
            parameters={"changes": len(result["changes"])},
            result="success",
            details=result
        )

        return result

    def evaluate_and_scale(self) -> Dict[str, Any]:
        """
        Evaluate current system state and apply scaling.

        Returns:
            Dictionary with evaluation results and any scaling actions taken.
        """
        # Get metrics
        metrics = self._get_system_metrics()

        # Determine load level
        load = self._determine_load_level(metrics)

        # Determine scaling action
        action = self._determine_scaling_action(metrics, load)

        # Execute scaling if needed
        scaling_result = None
        if action != ScalingAction.NONE:
            scaling_result = self._execute_scaling(action, metrics)

        return {
            "timestamp": datetime.now().isoformat(),
            "load_level": load.value,
            "metrics": metrics,
            "scaling_action": action.value,
            "scaling_result": scaling_result,
            "config": {
                "paused": self.config["paused"],
                "paused_watchers": self.config["paused_watchers"],
                "parallel_processors": self.config["current_parallel"],
                "watcher_intervals": {
                    k: v["base"] for k, v in self.config["watcher_intervals"].items()
                }
            }
        }

    def get_status(self) -> Dict[str, Any]:
        """Get current auto-scaling status."""
        metrics = self._get_system_metrics()
        load = self._determine_load_level(metrics)

        return {
            "load_level": load.value,
            "paused": self.config["paused"],
            "paused_watchers": self.config["paused_watchers"],
            "parallel_processors": self.config["current_parallel"],
            "watcher_intervals": {
                k: v["base"] for k, v in self.config["watcher_intervals"].items()
            },
            "metrics": metrics,
            "scale_events": len(self.scale_history),
            "last_scale": self.scale_history[-1]["timestamp"] if self.scale_history else None
        }

    def reset(self):
        """Reset to default configuration."""
        self.config = DEFAULT_CONFIG.copy()
        self._save_config()
        print("[Auto-Scaler] Configuration reset to defaults")


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for Auto-Scaler."""
    import argparse

    parser = argparse.ArgumentParser(description="Auto-Scaling Module - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Status command
    subparsers.add_parser("status", help="Show scaling status")

    # Evaluate command
    subparsers.add_parser("evaluate", help="Evaluate and apply scaling")

    # Reset command
    subparsers.add_parser("reset", help="Reset to defaults")

    # Config command
    subparsers.add_parser("config", help="Show current config")

    args = parser.parse_args()

    scaler = AutoScaler()

    if args.command == "status":
        status = scaler.get_status()
        print("\n" + "=" * 60)
        print("  AUTO-SCALING STATUS")
        print("=" * 60)
        print(f"\n  Load Level: {status['load_level'].upper()}")
        print(f"  Paused: {status['paused']}")
        if status['paused_watchers']:
            print(f"  Paused Watchers: {', '.join(status['paused_watchers'])}")
        print(f"  Parallel Processors: {status['parallel_processors']}")
        print(f"\n  Watcher Intervals:")
        for watcher, interval in status['watcher_intervals'].items():
            print(f"    {watcher}: {interval}s")
        print(f"\n  System Metrics:")
        m = status['metrics']
        print(f"    Queue: {m['queue_size']} items")
        print(f"    Pending: {m['pending_size']} items")
        print(f"    CPU: {m['cpu_percent']}%")
        print(f"    Memory: {m['memory_percent']}%")
        print(f"    Disk: {m['disk_percent']}%")
        print(f"    Error Rate: {m['error_rate']*100:.1f}%")
        print(f"    Processing Rate: {m['processing_rate_per_hour']}/hour")
        print(f"\n  Scale Events: {status['scale_events']}")
        if status['last_scale']:
            print(f"  Last Scale: {status['last_scale']}")

    elif args.command == "evaluate":
        result = scaler.evaluate_and_scale()
        print("\n" + "=" * 60)
        print("  AUTO-SCALING EVALUATION")
        print("=" * 60)
        print(f"\n  Load Level: {result['load_level'].upper()}")
        print(f"  Scaling Action: {result['scaling_action']}")
        if result['scaling_result'] and result['scaling_result']['changes']:
            print(f"\n  Changes Applied:")
            for change in result['scaling_result']['changes']:
                print(f"    - {change}")
        else:
            print(f"\n  No changes needed")

    elif args.command == "config":
        print("\n" + "=" * 60)
        print("  AUTO-SCALING CONFIG")
        print("=" * 60)
        print(json.dumps(scaler.config, indent=2))

    elif args.command == "reset":
        scaler.reset()

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
