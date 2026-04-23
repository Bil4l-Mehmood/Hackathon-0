#!/usr/bin/env python3
"""
Cross Domain Integrator - Gold Tier Skill (Error Recovery)
===========================================================
Integrates personal (Gmail, WhatsApp) and business (LinkedIn, Twitter, Facebook)
communications in one unified flow.

Gold Tier Error Recovery:
- Try-except in all processing logic
- On fail, write to /Errors/skill_error_[date].md
- Degrade: If routing fails, draft manual action in /Plans/
- Graceful skip on bad input, continue processing

Usage:
------
python Skills/cross_domain_integrator.py

Or with PM2:
pm2 start Skills/cross_domain_integrator.py --name "cross_domain" --interpreter python

Trigger:
--------
@Cross Domain Integrator process Needs_Action
"""

import os
import sys
import re
import json
import shutil
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

# Add utils to path
sys.path.insert(0, str(Path(__file__).parent.parent / "utils"))
from error_recovery import (
    log_error,
    write_error_file,
    create_degradation_plan,
    graceful_skip,
    safe_execute
)
from audit_logger import AuditLogger, audit_action

# Try to import ML classifier (Platinum Tier)
try:
    from ml_classifier import MLClassifier
    ml_classifier = MLClassifier()
    ML_AVAILABLE = True
except ImportError:
    ml_classifier = None
    ML_AVAILABLE = False

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
NEEDS_ACTIONS_DIR = PROJECT_ROOT / "Needs_Actions"
PENDING_APPROVAL_DIR = PROJECT_ROOT / "Pending_Approval"
APPROVED_DIR = PROJECT_ROOT / "Approved"
PLANS_DIR = PROJECT_ROOT / "Plans"
LOGS_DIR = PROJECT_ROOT / "Logs"
ERRORS_DIR = PROJECT_ROOT / "Errors"
SKILLS_DIR = PROJECT_ROOT / "Skills"
COMPONENT_NAME = "cross_domain_integrator"

# Initialize audit logger
audit_logger = AuditLogger(COMPONENT_NAME)

# Ensure directories exist
for dir_path in [NEEDS_ACTIONS_DIR, PENDING_APPROVAL_DIR, APPROVED_DIR, PLANS_DIR, LOGS_DIR, ERRORS_DIR]:
    dir_path.mkdir(parents=True, exist_ok=True)

# Classification keywords
PERSONAL_KEYWORDS = [
    'gmail', 'email', 'message', 'personal', 'family', 'friend',
    'whatsapp', 'chat', 'text', 'private', 'birthday', 'anniversary'
]

BUSINESS_KEYWORDS = [
    'linkedin', 'sales', 'client', 'project', 'business', 'lead',
    'partnership', 'twitter', 'tweet', 'facebook', 'social', 'marketing',
    'proposal', 'contract', 'invoice', 'meeting', 'presentation'
]

# Domain detection patterns
DOMAIN_PATTERNS = {
    'gmail': r'gmail|email|@.*\.com',
    'whatsapp': r'whatsapp|wa\.me|chat',
    'linkedin': r'linkedin|linked-in|sales|client|lead',
    'twitter': r'twitter|tweet|x\.com',
    'facebook': r'facebook|fb\.com|meta'
}

# Track processed files
processed_files = set()


def get_log_file() -> Path:
    """Get today's cross-domain log file path."""
    date_str = datetime.now().strftime("%Y%m%d")
    return LOGS_DIR / f"cross_domain_{date_str}.md"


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


def classify_item(content: str, filename: str) -> Tuple[str, str, str]:
    """
    Classify item as personal or business.
    Uses ML classifier if available (Platinum Tier), falls back to keywords.

    Returns:
        Tuple of (domain_type, source, confidence)
        domain_type: 'personal' or 'business'
        source: detected source (gmail, whatsapp, linkedin, etc.)
        confidence: 'high', 'medium', 'low'
    """
    # Try ML classification first (Platinum Tier)
    if ML_AVAILABLE and ml_classifier:
        try:
            domain_type, source, confidence = ml_classifier.classify(content, filename)
            return domain_type, source, confidence
        except Exception as e:
            # Fall through to keyword matching
            pass

    # Fallback: keyword-based classification (Gold Tier)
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
        # Tie-breaker: check filename patterns
        if any(p in filename_lower for p in ['gmail', 'email', 'whatsapp']):
            domain_type = "personal"
        elif any(p in filename_lower for p in ['linkedin', 'sales', 'client']):
            domain_type = "business"
        else:
            domain_type = "personal"  # Default to personal for safety (HITL)

    # Determine confidence
    max_score = max(personal_score, business_score)
    if max_score >= 3:
        confidence = "high"
    elif max_score >= 1:
        confidence = "medium"
    else:
        confidence = "low"

    return domain_type, detected_source, confidence


def route_to_hitl(filepath: Path, content: str, classification: Dict[str, Any]) -> str:
    """Route personal item to HITL workflow."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"personal_{classification['source']}_{timestamp}.md"
    dest_path = PENDING_APPROVAL_DIR / filename
    
    # Create YAML frontmatter
    frontmatter = {
        'domain': 'personal',
        'source': classification['source'],
        'original_file': filepath.name,
        'classification': classification['type'],
        'routed_to': 'hitl',
        'processed': datetime.now().isoformat()
    }
    
    new_content = f"""---
domain: personal
source: {classification['source']}
original_file: {filepath.name}
classification: {classification['type']}
routed_to: hitl
processed: {datetime.now().isoformat()}
---

# Personal Communication (HITL Review Required)

**Original File:** {filepath.name}
**Source:** {classification['source']}
**Processed:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Domain:** Personal

---

## Content

{content}

---

## Actions

- [ ] **Approve:** Move this file to `/Approved/` folder
- [ ] **Reject:** Move this file to `/Rejected/` folder with reason below

---

## Review Notes

<!-- Add review notes here -->

"""
    
    with open(dest_path, "w", encoding="utf-8") as f:
        f.write(new_content)
    
    # Optionally move original file to processed
    # shutil.move(str(filepath), str(PROJECT_ROOT / "Done" / filepath.name))
    
    return str(dest_path)


def route_to_auto_linkedin(filepath: Path, content: str, classification: Dict[str, Any]) -> str:
    """Route business item to Auto LinkedIn Poster workflow."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"business_{classification['source']}_{timestamp}.md"
    dest_path = PLANS_DIR / filename
    
    # Extract potential sales/business info
    lines = content.split('\n')
    excerpt = '\n'.join(lines[:10]) if len(lines) > 10 else content
    
    new_content = f"""---
domain: business
source: {classification['source']}
original_file: {filepath.name}
classification: {classification['type']}
routed_to: auto_linkedin_poster
processed: {datetime.now().isoformat()}
type: linkedin_post_draft
status: pending_approval
keywords: ["{classification['source']}", "business"]
---

# Business Lead - Auto LinkedIn Post Draft

**Original File:** {filepath.name}
**Source:** {classification['source']}
**Processed:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Domain:** Business

---

## Lead Content

{excerpt}

---

## Suggested LinkedIn Post

<!-- Auto-generated draft for review -->

🚀 Exciting business opportunity!

[Post content to be generated based on lead details]

#Business #Networking #Growth

---

## Next Steps

1. Review and edit the draft post above
2. Move to `/Pending_Approval/` for HITL approval
3. On approval, publish to LinkedIn

"""
    
    with open(dest_path, "w", encoding="utf-8") as f:
        f.write(new_content)
    
    return str(dest_path)


def create_cross_domain_log(processed_items: List[Dict[str, Any]]) -> str:
    """Create unified cross-domain summary log."""
    log_file = get_log_file()
    
    # Calculate stats
    total = len(processed_items)
    personal_count = sum(1 for item in processed_items if item['domain'] == 'personal')
    business_count = sum(1 for item in processed_items if item['domain'] == 'business')
    
    # Generate log content
    log_content = f"""# Cross-Domain Integration Log - {datetime.now().strftime('%Y-%m-%d')}

## Summary
- **Total Items Processed:** {total}
- **Personal Items:** {personal_count}
- **Business Items:** {business_count}
- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## Personal Domain (HITL)

"""
    
    if personal_count > 0:
        log_content += "| Time | Source | Original File | Routed To | Status |\n"
        log_content += "|------|--------|---------------|-----------|--------|\n"
        for item in processed_items:
            if item['domain'] == 'personal':
                log_content += f"| {item['time']} | {item['source']} | {item['original']} | HITL | {item['status']} |\n"
    else:
        log_content += "*No personal items processed*\n"
    
    log_content += "\n---\n\n## Business Domain (Auto)\n\n"
    
    if business_count > 0:
        log_content += "| Time | Source | Original File | Routed To | Status |\n"
        log_content += "|------|--------|---------------|-----------|--------|\n"
        for item in processed_items:
            if item['domain'] == 'business':
                log_content += f"| {item['time']} | {item['source']} | {item['original']} | Auto Poster | {item['status']} |\n"
    else:
        log_content += "*No business items processed*\n"
    
    log_content += f"""
---

## Actions Taken

"""
    
    for item in processed_items:
        log_content += f"- [{item['time']}] {item['original']}: Classified as '{item['domain']}' ({item['source']}), routed to {item['routed_to']}\n"
    
    log_content += f"""
---

## Pending Review

"""
    
    pending_personal = [item for item in processed_items if item['domain'] == 'personal']
    if pending_personal:
        log_content += "### Personal Items (HITL Queue)\n"
        for item in pending_personal:
            log_content += f"- {item['original']} -> `/Pending_Approval/`\n"
    else:
        log_content += "*No pending personal items*\n"
    
    log_content += "\n---\n\n*Log generated by Cross Domain Integrator - Gold Tier Skill*\n"
    
    with open(log_file, "w", encoding="utf-8") as f:
        f.write(log_content)
    
    return str(log_file)


def process_needs_action() -> List[Dict[str, Any]]:
    """Process all items in /Needs_Action folder."""
    processed_items = []
    
    # Log start
    audit_logger.log_start(
        action_type="process",
        target=str(NEEDS_ACTIONS_DIR),
        parameters={"directory": "Needs_Actions"}
    )

    if not NEEDS_ACTIONS_DIR.exists():
        print("[*] /Needs_Action directory not found")
        audit_logger.log_end(result="skipped", details={"reason": "Directory not found"})
        return processed_items

    files = list(NEEDS_ACTIONS_DIR.glob("*"))
    files = [f for f in files if f.is_file() and f.name not in processed_files]

    if not files:
        print("[*] No new files to process in /Needs_Action")
        audit_logger.log_end(result="success", details={"items_processed": 0})
        return processed_items

    print(f"\n[*] Found {len(files)} item(s) to process\n")
    audit_logger.log(
        action_type="scan",
        target=str(NEEDS_ACTIONS_DIR),
        parameters={"file_count": len(files)},
        result="success"
    )

    for filepath in files:
        print(f"[*] Processing: {filepath.name}")

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()

            # Classify the item
            domain_type, source, confidence = classify_item(content, filepath.name)

            classification = {
                'type': domain_type,
                'source': source,
                'confidence': confidence
            }

            print(f"  -> Classified: {domain_type.upper()} (Source: {source}, Confidence: {confidence})")
            
            # Log classification
            audit_logger.log(
                action_type="classify",
                target=filepath.name,
                parameters={
                    "domain": domain_type,
                    "source": source,
                    "confidence": confidence
                },
                result="success"
            )

            # Route based on classification
            if domain_type == "personal":
                dest_path = route_to_hitl(filepath, content, classification)
                routed_to = "HITL"
                print(f"  -> Routed to HITL: {dest_path}")
                audit_logger.log(
                    action_type="route",
                    target=filepath.name,
                    parameters={"destination": str(dest_path)},
                    approval_status="pending",
                    result="success"
                )
            else:  # business
                dest_path = route_to_auto_linkedin(filepath, content, classification)
                routed_to = "Auto LinkedIn Poster"
                print(f"  -> Routed to Auto Poster: {dest_path}")
                audit_logger.log(
                    action_type="route",
                    target=filepath.name,
                    parameters={"destination": str(dest_path)},
                    approval_status="not_required",
                    result="success"
                )

            # Track processed item
            processed_items.append({
                'time': datetime.now().strftime("%H:%M:%S"),
                'original': filepath.name,
                'domain': domain_type,
                'source': source,
                'confidence': confidence,
                'routed_to': routed_to,
                'status': 'routed',
                'destination': dest_path
            })

            processed_files.add(filepath.name)

        except Exception as e:
            print(f"  [ERROR] Failed to process: {str(e)}")
            audit_logger.log_error(e, filepath.name, "process")
            processed_items.append({
                'time': datetime.now().strftime("%H:%M:%S"),
                'original': filepath.name,
                'domain': 'unknown',
                'source': 'unknown',
                'confidence': 'error',
                'routed_to': 'none',
                'status': f'error: {str(e)}',
                'destination': ''
            })

    # Log completion
    personal_count = sum(1 for i in processed_items if i.get('domain') == 'personal')
    business_count = sum(1 for i in processed_items if i.get('domain') == 'business')
    error_count = sum(1 for i in processed_items if 'error' in i.get('status', '').lower())
    
    audit_logger.log_end(
        result="partial" if error_count > 0 else "success",
        details={
            "items_processed": len(processed_items),
            "personal_count": personal_count,
            "business_count": business_count,
            "error_count": error_count
        }
    )

    return processed_items


def main():
    """Main entry point with error recovery."""
    print("=" * 60)
    print("Cross Domain Integrator - Gold Tier Skill (Error Recovery)")
    print("=" * 60)
    print(f"[*] Needs Action: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Personal -> HITL: {PENDING_APPROVAL_DIR}")
    print(f"[*] Business -> Auto: {PLANS_DIR}")
    print(f"[*] Logs: {LOGS_DIR}")
    print(f"[*] Errors: {ERRORS_DIR}")
    print()

    try:
        # Process all items
        processed_items = process_needs_action()

        # Create unified log
        if processed_items:
            log_path = create_cross_domain_log(processed_items)
            print()
            print("=" * 60)
            print(f"[SUCCESS] Cross-domain processing complete!")
            print(f"[LOG] Unified summary: {log_path}")
            print()
            print(f"  Total Processed: {len(processed_items)}")
            print(f"  Personal (HITL): {sum(1 for i in processed_items if i['domain'] == 'personal')}")
            print(f"  Business (Auto): {sum(1 for i in processed_items if i['domain'] == 'business')}")
            
            # Check for errors
            error_count = sum(1 for i in processed_items if 'error' in i.get('status', '').lower())
            if error_count > 0:
                print(f"  Errors: {error_count} (check /Errors/ for details)")
            
            print("=" * 60)
        else:
            print()
            print("=" * 60)
            print("[INFO] No items processed")
            print("=" * 60)

        return processed_items
    
    except Exception as e:
        log_error(COMPONENT_NAME, e, "Main execution failed")
        error_file = write_error_file(COMPONENT_NAME, e, {
            "traceback": traceback.format_exc()
        })
        print(f"[ERROR] Skill failed. Error file: {error_file}")
        
        # Create degradation plan
        plan_path = create_degradation_plan(
            COMPONENT_NAME,
            "Cross-domain item processing",
            "Manually classify items from /Needs_Actions/ and route to appropriate folders"
        )
        print(f"[DEGRADED] Manual action plan created: {plan_path}")
        
        sys.exit(1)


if __name__ == "__main__":
    main()
