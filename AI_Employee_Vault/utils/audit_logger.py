#!/usr/bin/env python3
"""
Audit Logger - Gold Tier Utility
================================
Centralized audit logging for all skills and watchers.

Features:
- Log every action to /Logs/audit_[date].json
- Format: timestamp, action_type, actor, target, parameters, approval_status, result
- Retain logs for 90 days (auto-cleanup)
- Thread-safe JSON file operations
- Generate weekly summaries for CEO Briefing

Usage:
------
from utils.audit_logger import AuditLogger

logger = AuditLogger("skill_name")
logger.log_start(action_type="process", target="Needs_Actions")
# ... do work ...
logger.log_end(result="success", details={"items_processed": 5})
"""

import os
import json
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List
from contextlib import contextmanager

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
LOGS_DIR = PROJECT_ROOT / "Logs"
BRIEFINGS_DIR = PROJECT_ROOT / "Briefings"
RETENTION_DAYS = 90

# Ensure directories exist
LOGS_DIR.mkdir(parents=True, exist_ok=True)
BRIEFINGS_DIR.mkdir(parents=True, exist_ok=True)

# Thread lock for file operations
_file_lock = threading.Lock()


class AuditLogger:
    """Audit logger for skills and watchers."""
    
    def __init__(self, actor: str, session_id: str = None):
        """
        Initialize audit logger.
        
        Args:
            actor: Name of the skill/watcher (e.g., "cross_domain_integrator")
            session_id: Unique session identifier (auto-generated if not provided)
        """
        self.actor = actor
        self.session_id = session_id or f"{self.actor}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self._current_action = None
        self._start_time = None
    
    def _get_log_file(self) -> Path:
        """Get today's audit log file path."""
        date_str = datetime.now().strftime("%Y%m%d")
        return LOGS_DIR / f"audit_{date_str}.json"
    
    def _read_log(self) -> List[Dict[str, Any]]:
        """Read existing log entries for today."""
        log_file = self._get_log_file()
        if not log_file.exists():
            return []
        
        try:
            with open(log_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return []
    
    def _write_log(self, entries: List[Dict[str, Any]]):
        """Write log entries to file."""
        log_file = self._get_log_file()
        
        with _file_lock:
            with open(log_file, "w", encoding="utf-8") as f:
                json.dump(entries, f, indent=2, default=str)
    
    def log(self, action_type: str, target: str, parameters: Dict[str, Any] = None,
            approval_status: str = "not_required", result: str = "success",
            details: Dict[str, Any] = None, actor: str = None):
        """
        Log an action.
        
        Args:
            action_type: Type of action (e.g., "process", "classify", "route", "generate")
            target: Target of the action (e.g., "Needs_Actions", "file.md")
            parameters: Action parameters
            approval_status: "pending", "approved", "rejected", "not_required"
            result: "success", "failed", "skipped", "partial"
            details: Additional details to log
            actor: Override actor name (optional, uses self.actor by default)
        """
        entry = {
            "timestamp": datetime.now().isoformat(),
            "action_type": action_type,
            "actor": actor or self.actor,
            "session_id": self.session_id,
            "target": target,
            "parameters": parameters or {},
            "approval_status": approval_status,
            "result": result,
            "details": details or {}
        }
        
        entries = self._read_log()
        entries.append(entry)
        self._write_log(entries)
        
        # Log to console as well
        print(f"[AUDIT] {entry['timestamp']} | {action_type} | {self.actor} | {target} | {result}")
        
        # Cleanup old logs periodically
        if len(entries) % 10 == 0:  # Every 10 entries
            self.cleanup_old_logs()
        
        return entry
    
    def log_start(self, action_type: str, target: str, parameters: Dict[str, Any] = None):
        """Log action start."""
        self._current_action = action_type
        self._start_time = datetime.now()
        return self.log(
            action_type=action_type,
            target=target,
            parameters=parameters,
            result="in_progress"
        )
    
    def log_end(self, result: str = "success", details: Dict[str, Any] = None):
        """Log action end."""
        duration = None
        if self._start_time:
            duration = (datetime.now() - self._start_time).total_seconds()
        
        entry_details = details or {}
        if duration:
            entry_details["duration_seconds"] = round(duration, 2)
        
        entry = self.log(
            action_type=self._current_action or "unknown",
            target=self._current_action or "unknown",
            result=result,
            details=entry_details
        )
        
        self._current_action = None
        self._start_time = None
        
        return entry
    
    def log_error(self, error: Exception, target: str = None, action_type: str = None):
        """Log an error."""
        return self.log(
            action_type=action_type or self._current_action or "error",
            target=target or "unknown",
            result="failed",
            details={
                "error_type": type(error).__name__,
                "error_message": str(error)
            }
        )
    
    def cleanup_old_logs(self):
        """Delete audit logs older than retention period."""
        cutoff = datetime.now() - timedelta(days=RETENTION_DAYS)
        deleted = 0
        
        for log_file in LOGS_DIR.glob("audit_*.json"):
            try:
                # Extract date from filename
                date_str = log_file.stem.replace("audit_", "")
                file_date = datetime.strptime(date_str, "%Y%m%d")
                
                if file_date < cutoff:
                    log_file.unlink()
                    deleted += 1
            except Exception:
                continue
        
        if deleted > 0:
            print(f"[AUDIT] Cleaned up {deleted} old log file(s)")
        
        return deleted
    
    def get_entries(self, start_date: datetime = None, end_date: datetime = None,
                    actor: str = None, action_type: str = None,
                    result: str = None) -> List[Dict[str, Any]]:
        """
        Query audit log entries.
        
        Args:
            start_date: Filter entries after this date
            end_date: Filter entries before this date
            actor: Filter by actor name
            action_type: Filter by action type
            result: Filter by result
            
        Returns:
            List of matching entries
        """
        all_entries = []
        
        # Determine which files to read
        if start_date and end_date:
            current = start_date
            while current <= end_date:
                date_str = current.strftime("%Y%m%d")
                log_file = LOGS_DIR / f"audit_{date_str}.json"
                if log_file.exists():
                    all_entries.extend(self._read_log_file(log_file))
                current += timedelta(days=1)
        else:
            # Read today's log
            all_entries = self._read_log()
        
        # Apply filters
        filtered = []
        for entry in all_entries:
            if actor and entry.get("actor") != actor:
                continue
            if action_type and entry.get("action_type") != action_type:
                continue
            if result and entry.get("result") != result:
                continue
            if start_date:
                entry_time = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))
                if entry_time < start_date:
                    continue
            if end_date:
                entry_time = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))
                if entry_time > end_date:
                    continue
            filtered.append(entry)
        
        return filtered
    
    def _read_log_file(self, log_file: Path) -> List[Dict[str, Any]]:
        """Read a specific log file."""
        try:
            with open(log_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return []
    
    def generate_summary(self, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """
        Generate summary of audit logs for a date range.
        
        Args:
            start_date: Start of period
            end_date: End of period
            
        Returns:
            Summary dictionary
        """
        entries = self.get_entries(start_date=start_date, end_date=end_date)
        
        summary = {
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat()
            },
            "total_actions": len(entries),
            "by_result": {},
            "by_actor": {},
            "by_action_type": {},
            "approval_stats": {
                "pending": 0,
                "approved": 0,
                "rejected": 0,
                "not_required": 0
            },
            "errors": [],
            "average_duration": 0
        }
        
        durations = []
        
        for entry in entries:
            # Count by result
            result = entry.get("result", "unknown")
            summary["by_result"][result] = summary["by_result"].get(result, 0) + 1
            
            # Count by actor
            actor = entry.get("actor", "unknown")
            summary["by_actor"][actor] = summary["by_actor"].get(actor, 0) + 1
            
            # Count by action type
            action_type = entry.get("action_type", "unknown")
            summary["by_action_type"][action_type] = summary["by_action_type"].get(action_type, 0) + 1
            
            # Count approval status
            approval = entry.get("approval_status", "not_required")
            if approval in summary["approval_stats"]:
                summary["approval_stats"][approval] += 1
            
            # Track errors
            if result == "failed":
                summary["errors"].append({
                    "timestamp": entry.get("timestamp"),
                    "actor": actor,
                    "action_type": action_type,
                    "target": entry.get("target"),
                    "error": entry.get("details", {}).get("error_message", "Unknown error")
                })
            
            # Track durations
            duration = entry.get("details", {}).get("duration_seconds")
            if duration:
                durations.append(duration)
        
        if durations:
            summary["average_duration"] = round(sum(durations) / len(durations), 2)
        
        return summary


@contextmanager
def audit_action(logger: AuditLogger, action_type: str, target: str, parameters: Dict[str, Any] = None):
    """
    Context manager for automatic audit logging.
    
    Usage:
        logger = AuditLogger("my_skill")
        with audit_action(logger, "process", "Needs_Actions"):
            # Do work
            pass
    """
    logger.log_start(action_type, target, parameters)
    try:
        yield
        logger.log_end(result="success")
    except Exception as e:
        logger.log_error(e, target, action_type)
        raise


# Global audit logger instance for quick access
_global_logger = None

def get_audit_logger(actor: str) -> AuditLogger:
    """Get or create global audit logger."""
    global _global_logger
    if _global_logger is None or _global_logger.actor != actor:
        _global_logger = AuditLogger(actor)
    return _global_logger


def log_audit(actor: str, action_type: str, target: str, result: str = "success",
              details: Dict[str, Any] = None):
    """Quick audit log without creating logger instance."""
    logger = get_audit_logger(actor)
    return logger.log(action_type, target, result=result, details=details)
