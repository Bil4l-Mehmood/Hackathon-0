#!/usr/bin/env python3
"""
Cloud Agent - Platinum Tier
============================
Runs on a cloud VM 24/7. Handles email triage, social post drafts, and health monitoring.
Communicates with Local agent via synced vault (Git/Syncthing).

Work-Zone Specialization:
- Cloud owns: Email triage + draft replies + social post drafts/scheduling
  (draft-only; requires Local approval before send/post)
- Local owns: approvals, WhatsApp session, payments/banking, final send/post

Agents communicate by writing files into:
- /Needs_Action/<domain>/
- /Plans/<domain>/
- /Pending_Approval/<domain>/
- /In_Progress/<agent>/ (claim-by-move rule)
- /Updates/ (cloud writes updates, local merges into Dashboard.md)

Security rule: Vault sync includes only markdown/state. Secrets never sync.
Cloud never stores or uses WhatsApp sessions, banking credentials, or payment tokens.

Usage:
------
python cloud_agent/agent.py

CLI:
----
python cloud_agent/agent.py run
python cloud_agent/agent.py status
python cloud_agent/agent.py health
"""

import os
import sys
import json
import time
import shutil
import hashlib
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional
from enum import Enum

# Add project paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))
sys.path.insert(0, str(PROJECT_ROOT / "Skills"))

from audit_logger import AuditLogger
from error_recovery import log_error, graceful_skip

# Directories
VAULT_ROOT = PROJECT_ROOT
NEEDS_ACTIONS = VAULT_ROOT / "Needs_Actions"
PLANS = VAULT_ROOT / "Plans"
PENDING_APPROVAL = VAULT_ROOT / "Pending_Approval"
IN_PROGRESS = VAULT_ROOT / "In_Progress"
UPDATES = VAULT_ROOT / "Updates"
SIGNALS = VAULT_ROOT / "Signals"
DONE = VAULT_ROOT / "Done"
LOGS = VAULT_ROOT / "Logs"
SESSION_DIR = VAULT_ROOT / "session"

# Ensure directories exist
for d in [NEEDS_ACTIONS, PLANS, PENDING_APPROVAL, IN_PROGRESS, UPDATES, SIGNALS, DONE, LOGS]:
    d.mkdir(parents=True, exist_ok=True)

# Agent identity
AGENT_NAME = "cloud"
AGENT_ID = f"cloud_{hashlib.md5(AGENT_NAME.encode()).hexdigest()[:8]}"

# Cloud-owned domains (draft-only, no final send)
CLOUD_DOMAINS = ["email", "linkedin", "twitter", "facebook", "instagram"]
# Local-owned domains (requires local execution)
LOCAL_DOMAINS = ["whatsapp", "payments", "banking", "approvals"]

# Health check configuration
HEALTH_CHECK_INTERVAL = 60  # seconds
MAX_UNHEALTHY_COUNT = 5


class AgentStatus(Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    OFFLINE = "offline"


class CloudAgent:
    """Cloud agent for 24/7 email triage and social post drafting."""

    def __init__(self):
        self.audit_logger = AuditLogger(AGENT_NAME)
        self.status = AgentStatus.HEALTHY
        self.unhealthy_count = 0
        self.last_sync = None
        self.processed_files = set()
        self._load_state()

    def _load_state(self):
        """Load agent state from disk."""
        state_file = LOGS / f"{AGENT_NAME}_state.json"
        if state_file.exists():
            try:
                with open(state_file, "r") as f:
                    state = json.load(f)
                self.processed_files = set(state.get("processed_files", []))
                self.last_sync = state.get("last_sync")
            except:
                pass

    def _save_state(self):
        """Save agent state to disk."""
        state_file = LOGS / f"{AGENT_NAME}_state.json"
        with open(state_file, "w") as f:
            json.dump({
                "agent_id": AGENT_ID,
                "agent_name": AGENT_NAME,
                "status": self.status.value,
                "last_sync": self.last_sync,
                "processed_files": list(self.processed_files),
                "updated": datetime.now().isoformat()
            }, f, indent=2)

    def _is_cloud_domain(self, filepath: Path) -> bool:
        """Check if a file belongs to a cloud-owned domain."""
        content = ""
        try:
            content = filepath.read_text(encoding="utf-8")[:500].lower()
        except:
            pass

        # Check for domain indicators in content/filename
        filename = filepath.name.lower()

        for domain in CLOUD_DOMAINS:
            if domain in filename or domain in content:
                return True

        # Default: if it's an email or social media related file, cloud owns it
        email_indicators = ["gmail", "email", "@"]
        social_indicators = ["linkedin", "twitter", "facebook", "instagram", "social"]

        for indicator in email_indicators + social_indicators:
            if indicator in filename or indicator in content:
                return True

        return False

    def _is_local_domain(self, filepath: Path) -> bool:
        """Check if a file belongs to a local-owned domain."""
        content = ""
        try:
            content = filepath.read_text(encoding="utf-8")[:500].lower()
        except:
            pass

        filename = filepath.name.lower()

        for domain in LOCAL_DOMAINS:
            if domain in filename or domain in content:
                return True

        local_indicators = ["whatsapp", "payment", "bank", "approval", "invoice"]
        for indicator in local_indicators:
            if indicator in filename or indicator in content:
                return True

        return False

    def claim_item(self, filepath: Path) -> bool:
        """
        Claim-by-move rule: First agent to move an item from /Needs_Action
        to /In_Progress/<agent>/ owns it. Other agents must ignore it.

        Returns True if successfully claimed, False if already claimed.
        """
        agent_dir = IN_PROGRESS / AGENT_NAME
        agent_dir.mkdir(parents=True, exist_ok=True)

        dest = agent_dir / filepath.name

        try:
            # Atomic move (fails if file already moved by another agent)
            shutil.move(str(filepath), str(dest))
            self.processed_files.add(filepath.name)
            self._save_state()

            self.audit_logger.log(
                action_type="claim_item",
                target=filepath.name,
                parameters={"agent": AGENT_NAME, "destination": str(dest)},
                result="success"
            )
            return True
        except (FileNotFoundError, OSError):
            # File already claimed by another agent
            return False

    def process_email_triage(self) -> List[Dict[str, Any]]:
        """
        Cloud-owned: Triage emails, draft replies.
        Does NOT send emails - writes drafts to /Plans/email/ for Local approval.
        """
        results = []

        # Scan Needs_Actions for email items
        for filepath in NEEDS_ACTIONS.glob("*.md"):
            if filepath.name in self.processed_files:
                continue

            if not self._is_cloud_domain(filepath):
                continue  # Skip local-domain items

            # Claim the item
            if not self.claim_item(filepath):
                continue  # Already claimed by another agent

            try:
                content = filepath.read_text(encoding="utf-8")

                # Parse frontmatter
                fm = {}
                import re
                match = re.search(r"^---\n(.*?)\n---", content, re.DOTALL)
                if match:
                    for line in match.group(1).split("\n"):
                        if ":" in line:
                            key, value = line.split(":", 1)
                            fm[key.strip()] = value.strip()

                # Determine if this is an email
                item_type = fm.get("type", "").lower()
                if item_type in ("email", "gmail") or "gmail" in filepath.name.lower():
                    # Draft a reply
                    draft_path = PLANS / f"email_draft_{filepath.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"

                    draft_content = f"""---
type: email_draft
source: {filepath.name}
agent: {AGENT_NAME}
created: {datetime.now().isoformat()}
status: draft_pending_local_approval
domain: email
---

# Email Draft (Cloud-Generated, Local Approval Required)

**Source:** {filepath.name}
**Generated by:** Cloud Agent
**Status:** Draft - requires Local approval before sending

---

## Original Email

{content}

---

## Suggested Reply

[Reply content to be generated by LLM or template]

---

## To Send
Move this file to /Pending_Approval/ for Local review.
Local agent will execute the actual send via Email MCP.
"""
                    draft_path.write_text(draft_content, encoding="utf-8")

                    results.append({
                        "action": "email_draft_created",
                        "source": filepath.name,
                        "draft": str(draft_path),
                        "status": "pending_local_approval"
                    })

                    self.audit_logger.log(
                        action_type="email_triage",
                        target=filepath.name,
                        parameters={"draft": str(draft_path)},
                        result="success"
                    )

            except Exception as e:
                log_error(AGENT_NAME, e, f"Email triage failed for {filepath.name}")
                graceful_skip(e, AGENT_NAME, filepath.name)

        return results

    def process_social_drafts(self) -> List[Dict[str, Any]]:
        """
        Cloud-owned: Draft social media posts.
        Does NOT publish - writes drafts to /Plans/<platform>/ for Local approval.
        """
        results = []

        for filepath in NEEDS_ACTIONS.glob("*.md"):
            if filepath.name in self.processed_files:
                continue

            if not self._is_cloud_domain(filepath):
                continue

            if not self.claim_item(filepath):
                continue

            try:
                content = filepath.read_text(encoding="utf-8")

                # Check for social media indicators
                for platform in ["linkedin", "twitter", "facebook", "instagram"]:
                    if platform in filepath.name.lower() or platform in content.lower():
                        draft_path = PLANS / f"{platform}_draft_{filepath.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"

                        draft_content = f"""---
type: {platform}_draft
source: {filepath.name}
agent: {AGENT_NAME}
created: {datetime.now().isoformat()}
status: draft_pending_local_approval
domain: {platform}
---

# {platform.title()} Post Draft (Cloud-Generated, Local Approval Required)

**Source:** {filepath.name}
**Generated by:** Cloud Agent
**Platform:** {platform.title()}
**Status:** Draft - requires Local approval before posting

---

## Draft Content

{content}

---

## To Publish
Move this file to /Pending_Approval/ for Local review.
Local agent will execute the actual publish via MCP/browser.
"""
                        draft_path.write_text(draft_content, encoding="utf-8")

                        results.append({
                            "action": f"{platform}_draft_created",
                            "source": filepath.name,
                            "draft": str(draft_path),
                            "status": "pending_local_approval"
                        })

                        self.audit_logger.log(
                            action_type="social_draft_created",
                            target=filepath.name,
                            parameters={"platform": platform, "draft": str(draft_path)},
                            result="success"
                        )
                        break

            except Exception as e:
                log_error(AGENT_NAME, e, f"Social draft failed for {filepath.name}")
                graceful_skip(e, AGENT_NAME, filepath.name)

        return results

    def write_update(self, update_type: str, data: Dict[str, Any]):
        """
        Write an update to /Updates/ for Local to merge into Dashboard.md.
        Cloud writes updates, Local merges them.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        update_file = UPDATES / f"{AGENT_NAME}_{update_type}_{timestamp}.md"

        content = f"""---
type: cloud_update
agent: {AGENT_NAME}
update_type: {update_type}
created: {datetime.now().isoformat()}
---

# Cloud Update: {update_type}

**Agent:** {AGENT_NAME}
**Time:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## Data

```json
{json.dumps(data, indent=2, default=str)}
```

---

## Action Required (Local)

Merge this update into Dashboard.md and take any necessary actions.
"""
        update_file.write_text(content, encoding="utf-8")

    def write_signal(self, signal_type: str, data: Dict[str, Any]):
        """
        Write a signal to /Signals/ for Local to react to.
        Signals are lightweight notifications that don't require file movement.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        signal_file = SIGNALS / f"{AGENT_NAME}_{signal_type}_{timestamp}.json"

        signal_data = {
            "agent": AGENT_NAME,
            "signal_type": signal_type,
            "timestamp": datetime.now().isoformat(),
            "data": data
        }

        with open(signal_file, "w") as f:
            json.dump(signal_data, f, indent=2)

    def health_check(self) -> Dict[str, Any]:
        """Run health check and return status."""
        checks = {
            "disk_space": True,
            "memory": True,
            "network": True,
            "vault_sync": True,
            "processed_items": len(self.processed_files)
        }

        # Check disk space
        import psutil
        try:
            disk = psutil.disk_usage(str(VAULT_ROOT))
            if disk.percent > 90:
                checks["disk_space"] = False
        except:
            pass

        # Check memory
        try:
            mem = psutil.virtual_memory()
            if mem.percent > 90:
                checks["memory"] = False
        except:
            pass

        # Check network (simple ping)
        try:
            import socket
            socket.create_connection(("8.8.8.8", 53), timeout=3)
        except:
            checks["network"] = False

        # Determine overall status
        failed = sum(1 for v in checks.values() if v is False)
        if failed == 0:
            self.status = AgentStatus.HEALTHY
            self.unhealthy_count = 0
        elif failed <= 1:
            self.status = AgentStatus.DEGRADED
            self.unhealthy_count += 1
        else:
            self.status = AgentStatus.UNHEALTHY
            self.unhealthy_count += 1

        return {
            "agent": AGENT_NAME,
            "agent_id": AGENT_ID,
            "status": self.status.value,
            "timestamp": datetime.now().isoformat(),
            "checks": checks,
            "unhealthy_count": self.unhealthy_count
        }

    def run(self):
        """Main cloud agent loop."""
        print("=" * 60)
        print(f"  Cloud Agent Starting")
        print(f"  Agent: {AGENT_NAME} ({AGENT_ID})")
        print(f"  Domains: {', '.join(CLOUD_DOMAINS)}")
        print(f"  Draft-only mode (Local approval required)")
        print("=" * 60)

        self.audit_logger.log(
            action_type="cloud_agent_start",
            target=AGENT_NAME,
            result="success"
        )

        while True:
            try:
                # Process email triage
                email_results = self.process_email_triage()
                if email_results:
                    print(f"  [{datetime.now().strftime('%H:%M:%S')}] Email triage: {len(email_results)} drafts created")

                # Process social drafts
                social_results = self.process_social_drafts()
                if social_results:
                    print(f"  [{datetime.now().strftime('%H:%M:%S')}] Social drafts: {len(social_results)} drafts created")

                # Write periodic update
                self.write_update("status", {
                    "processed_items": len(self.processed_files),
                    "status": self.status.value
                })

                # Health check
                health = self.health_check()
                if health["status"] != "healthy":
                    print(f"  [WARN] Health: {health['status']} (unhealthy count: {health['unhealthy_count']})")
                    self.write_signal("health_alert", health)

                # Save state
                self._save_state()

                # Update last sync time
                self.last_sync = datetime.now().isoformat()

            except KeyboardInterrupt:
                print("\n  Cloud Agent stopped by user")
                self.audit_logger.log(
                    action_type="cloud_agent_stop",
                    target=AGENT_NAME,
                    result="success"
                )
                break
            except Exception as e:
                log_error(AGENT_NAME, e, "Cloud agent main loop error")
                self.unhealthy_count += 1

            time.sleep(HEALTH_CHECK_INTERVAL)

    def get_status(self) -> Dict[str, Any]:
        """Get current agent status."""
        return {
            "agent": AGENT_NAME,
            "agent_id": AGENT_ID,
            "status": self.status.value,
            "processed_items": len(self.processed_files),
            "last_sync": self.last_sync,
            "cloud_domains": CLOUD_DOMAINS,
            "local_domains": LOCAL_DOMAINS
        }


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for Cloud Agent."""
    import argparse

    parser = argparse.ArgumentParser(description="Cloud Agent - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Run command
    subparsers.add_parser("run", help="Start cloud agent")

    # Status command
    subparsers.add_parser("status", help="Show agent status")

    # Health command
    subparsers.add_parser("health", help="Run health check")

    args = parser.parse_args()

    agent = CloudAgent()

    if args.command == "run":
        agent.run()

    elif args.command == "status":
        status = agent.get_status()
        print(f"\n=== Cloud Agent Status ===")
        print(f"  Agent: {status['agent']} ({status['agent_id']})")
        print(f"  Status: {status['status']}")
        print(f"  Processed Items: {status['processed_items']}")
        print(f"  Last Sync: {status['last_sync'] or 'Never'}")
        print(f"  Cloud Domains: {', '.join(status['cloud_domains'])}")
        print(f"  Local Domains: {', '.join(status['local_domains'])}")

    elif args.command == "health":
        health = agent.health_check()
        print(f"\n=== Health Check ===")
        print(f"  Agent: {health['agent']}")
        print(f"  Status: {health['status']}")
        for check, passed in health['checks'].items():
            icon = "✅" if passed else "❌"
            print(f"  {icon} {check}")
        print(f"  Unhealthy Count: {health['unhealthy_count']}")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
