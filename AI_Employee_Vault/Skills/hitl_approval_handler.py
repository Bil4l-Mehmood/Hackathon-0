#!/usr/bin/env python3
"""
HITL Approval Handler - Silver Tier Skill
==========================================
Manages Human-In-The-Loop approval workflow for sensitive actions:
- Email drafts (Email MCP)
- LinkedIn posts (Auto LinkedIn Poster)
- Payment requests (Company Handbook: >$500 requires approval)

Usage:
------
python Skills/hitl_approval_handler.py

Or with PM2:
pm2 start Skills/hitl_approval_handler.py --name "hitl_handler" --interpreter python

Trigger:
--------
@HITL Approval Handler check Pending_Approval
"""

import os
import re
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
PENDING_APPROVAL_DIR = PROJECT_ROOT / "Pending_Approval"
APPROVED_DIR = PROJECT_ROOT / "Approved"
REJECTED_DIR = PROJECT_ROOT / "Rejected"
LOGS_DIR = PROJECT_ROOT / "Logs"
PLANS_DIR = PROJECT_ROOT / "Plans"
NEEDS_ACTIONS_DIR = PROJECT_ROOT / "Needs_Actions"

# Ensure directories exist
for dir_path in [PENDING_APPROVAL_DIR, APPROVED_DIR, REJECTED_DIR, LOGS_DIR]:
    dir_path.mkdir(parents=True, exist_ok=True)

# Track processed files
processed_files = set()


def get_log_file() -> Path:
    """Get today's log file path."""
    date_str = datetime.now().strftime("%Y%m%d")
    return LOGS_DIR / f"hitl_{date_str}.md"


def log_action(action: str, details: Dict[str, Any], result: str):
    """Log action to daily HITL log file."""
    log_file = get_log_file()
    
    # Create log file if not exists
    if not log_file.exists():
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"# HITL Approval Log - {datetime.now().strftime('%Y-%m-%d')}\n\n")
            f.write("| Time | Action | Type | Status | Details |\n")
            f.write("|------|--------|------|--------|--------|\n")
    
    timestamp = datetime.now().strftime("%H:%M:%S")
    action_type = details.get("type", "unknown")
    details_summary = str(details.get("details", {}))[:50]
    
    log_entry = f"| {timestamp} | {action} | {action_type} | {result} | {details_summary} |\n"
    
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(log_entry)
    
    print(f"  [LOG] {action}: {result}")


def parse_yaml_frontmatter(content: str) -> Dict[str, Any]:
    """Parse YAML frontmatter from markdown content."""
    match = re.search(r"^---\n(.*?)\n---", content, re.DOTALL)
    if not match:
        return {}
    
    yaml_str = match.group(1)
    data = {}
    
    for line in yaml_str.split("\n"):
        if ":" in line:
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip()
            
            # Handle JSON-like values
            if value.startswith("{") or value.startswith("["):
                try:
                    value = json.loads(value)
                except json.JSONDecodeError:
                    pass
            
            data[key] = value
    
    return data


def create_approval_request(action_type: str, details: Dict[str, Any]) -> str:
    """Create approval request in /Pending_Approval/."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{action_type}_{timestamp}.md"
    filepath = PENDING_APPROVAL_DIR / filename
    
    content = f"""---
type: {action_type}
details: {json.dumps(details)}
status: pending
created: {datetime.now().isoformat()}
reviewed_by: 
---

# Approval Request: {action_type.replace('_', ' ').title()}

**Created:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**Type:** {action_type}  
**Status:** Pending Review

---

## Details

```json
{json.dumps(details, indent=2)}
```

---

## Actions

- [ ] **Approve:** Move this file to `/Approved/` folder
- [ ] **Reject:** Move this file to `/Rejected/` folder with reason below

---

## Review Notes (if rejected)

<!-- Add reason for rejection here -->

"""
    
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    
    return str(filepath)


def execute_approved_action(filepath: Path) -> bool:
    """Execute action based on approved file content."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    
    data = parse_yaml_frontmatter(content)
    action_type = data.get("type", "")
    details = data.get("details", {})
    
    if isinstance(details, str):
        try:
            details = json.loads(details)
        except json.JSONDecodeError:
            details = {}
    
    print(f"  [EXEC] Executing: {action_type}")
    
    success = False
    result_message = ""
    
    try:
        if action_type in ["email_draft", "email"]:
            # Integrate with Email MCP - move to approved for sending
            result_message = "Email draft approved, ready for send_email MCP call"
            success = True
            
        elif action_type in ["linkedin_post", "linkedin_post_draft"]:
            # Integrate with LinkedIn Poster - publish post
            result_message = "LinkedIn post approved, ready for publishing"
            success = True
            
        elif action_type == "payment_request":
            # Check Company Handbook rule: >$500 requires approval
            amount = details.get("amount", 0)
            if isinstance(amount, str):
                amount = float(amount.replace("$", "").replace(",", ""))
            
            if amount > 500:
                result_message = f"Payment ${amount} approved (Company Handbook: >$500 requires HITL)"
            else:
                result_message = f"Payment ${amount} approved (under $500 threshold)"
            success = True
            
        else:
            result_message = f"Unknown action type: {action_type}"
            success = False
            
    except Exception as e:
        result_message = f"Execution error: {str(e)}"
        success = False
    
    return success, result_message


def check_approved_folder():
    """Check /Approved/ for newly approved actions to execute."""
    if not APPROVED_DIR.exists():
        return
    
    for file in APPROVED_DIR.glob("*.md"):
        if file.name in processed_files:
            continue
        
        print(f"\n[*] Processing approved: {file.name}")
        
        success, result_message = execute_approved_action(file)
        
        log_action(
            action="execute_approved",
            details={"file": file.name},
            result="SUCCESS" if success else "FAILED"
        )
        
        print(f"  Result: {result_message}")
        processed_files.add(file.name)


def check_rejected_folder():
    """Check /Rejected/ for rejected actions to log."""
    if not REJECTED_DIR.exists():
        return
    
    for file in REJECTED_DIR.glob("*.md"):
        if file.name in processed_files:
            continue
        
        print(f"\n[*] Processing rejected: {file.name}")
        
        with open(file, "r", encoding="utf-8") as f:
            content = f.read()
        
        data = parse_yaml_frontmatter(content)
        
        log_action(
            action="log_rejected",
            details={"file": file.name, "type": data.get("type", "unknown")},
            result="REJECTED"
        )
        
        processed_files.add(file.name)


def check_pending_approval():
    """Check /Pending_Approval/ for items awaiting review."""
    if not PENDING_APPROVAL_DIR.exists():
        print("[*] No pending approvals found")
        return []
    
    pending = []
    for file in PENDING_APPROVAL_DIR.glob("*.md"):
        with open(file, "r", encoding="utf-8") as f:
            content = f.read()
        
        data = parse_yaml_frontmatter(content)
        pending.append({
            "file": file.name,
            "type": data.get("type", "unknown"),
            "created": data.get("created", "unknown"),
            "status": data.get("status", "pending")
        })
    
    if pending:
        print(f"\n[*] Pending approvals ({len(pending)}):")
        for item in pending:
            print(f"  - {item['file']} ({item['type']})")
    else:
        print("[*] No pending approvals found")
    
    return pending


def process_all():
    """Main processing loop."""
    print("=" * 60)
    print("HITL Approval Handler - Silver Tier Skill")
    print("=" * 60)
    print(f"[*] Pending Approval: {PENDING_APPROVAL_DIR}")
    print(f"[*] Approved: {APPROVED_DIR}")
    print(f"[*] Rejected: {REJECTED_DIR}")
    print(f"[*] Logs: {LOGS_DIR}")
    print()
    
    # Check pending approvals
    pending = check_pending_approval()
    
    # Check for newly approved actions
    check_approved_folder()
    
    # Check for rejected actions
    check_rejected_folder()
    
    print()
    print("=" * 60)
    if pending:
        print(f"[INFO] {len(pending)} item(s) awaiting approval")
        print("  Action: Review files in /Pending_Approval/")
        print("  Approve: Move to /Approved/")
        print("  Reject: Move to /Rejected/")
    else:
        print("[INFO] No pending actions")
    print("=" * 60)
    
    log_file = get_log_file()
    print(f"\n[LOG] Today's log: {log_file}")
    
    return pending


def main():
    """Main entry point."""
    process_all()


if __name__ == "__main__":
    main()
