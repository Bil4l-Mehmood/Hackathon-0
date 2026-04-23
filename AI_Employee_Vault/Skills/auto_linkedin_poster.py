#!/usr/bin/env python3
"""
Auto LinkedIn Poster - Silver Tier Skill
=========================================
Scans /Needs_Actions for sales/business leads and drafts LinkedIn posts
Requires HITL approval before publishing

Usage:
------
python skills/auto_linkedin_poster.py

Or with PM2:
pm2 start skills/auto_linkedin_poster.py --name "linkedin_poster" --interpreter python

Trigger:
--------
@Auto LinkedIn Poster process sales lead
"""

import os
import re
import shutil
from datetime import datetime
from pathlib import Path

# Configuration
NEEDS_ACTIONS_DIR = Path(__file__).parent.parent / "Needs_Actions"
PLANS_DIR = Path(__file__).parent.parent / "Plans"
PENDING_APPROVAL_DIR = Path(__file__).parent.parent / "Pending_Approval"
COMPANY_HANDBOOK = Path(__file__).parent.parent / "Company_Handbook.md"

KEYWORDS = ["sales", "client", "project", "business", "lead"]
SCAN_INTERVAL = 300  # seconds

# Ensure directories exist
PLANS_DIR.mkdir(parents=True, exist_ok=True)
PENDING_APPROVAL_DIR.mkdir(parents=True, exist_ok=True)

# Track processed files
processed_files = set()


def load_company_handbook():
    """Load company handbook for language guidelines."""
    if COMPANY_HANDBOOK.exists():
        with open(COMPANY_HANDBOOK, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def extract_service_info(content: str) -> dict:
    """Extract service and benefit information from lead content."""
    service_patterns = [
        r"(?:offering|provid|selling|service)[s]?\s*(?:of|:)?\s*([^\n.]+)",
        r"(?:product|solution)[s]?\s*(?:for|:)?\s*([^\n.]+)",
    ]
    
    benefit_patterns = [
        r"(?:benefit|help|enable|improve)[s]?\s*(?:to)?\s*([^\n.]+)",
        r"(?:for|to)\s*(?:better|increased|improved)\s*([^\n.]+)",
    ]
    
    service = "our services"
    benefit = "your business needs"
    
    for pattern in service_patterns:
        match = re.search(pattern, content, re.IGNORECASE)
        if match:
            service = match.group(1).strip()
            break
    
    for pattern in benefit_patterns:
        match = re.search(pattern, content, re.IGNORECASE)
        if match:
            benefit = match.group(1).strip()
            break
    
    return {"service": service, "benefit": benefit}


def generate_linkedin_post(lead_data: dict, handbook: str) -> str:
    """Generate a professional LinkedIn post draft."""
    service = lead_data.get("service", "our services")
    benefit = lead_data.get("benefit", "your business needs")
    
    # Polite, professional tone per Company Handbook
    post_template = f"""Excited to offer {service} for {benefit}! DM for more."""
    
    # Add hashtags
    hashtags = "#Business #Services #Professional"
    
    full_post = f"{post_template}\n\n{hashtags}"
    
    return full_post


def save_draft(lead_data: dict, post_content: str) -> str:
    """Save draft to /Plans/ with YAML frontmatter."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"linkedin_post_{timestamp}.md"
    filepath = PLANS_DIR / filename

    content = f"""---
type: linkedin_post_draft
source: {lead_data['source_file']}
created: {datetime.now().isoformat()}
status: pending_approval
keywords: {', '.join(lead_data['matched_keywords'])}
original_sender: {lead_data.get('sender', 'Unknown')}
---

# LinkedIn Post Draft

**Created:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**Source:** {lead_data['source_file']}  
**Status:** Pending Approval (HITL required)

---

## Draft Content

{post_content}

---

## Source Lead Information

**From:** {lead_data.get('sender', 'Unknown')}  
**Original Type:** {lead_data.get('type', 'unknown')}  
**Matched Keywords:** {', '.join(lead_data['matched_keywords'])}

---

## Approval Checklist

- [ ] Review post content for accuracy
- [ ] Ensure polite and professional tone (Company Handbook)
- [ ] Verify service/benefit alignment
- [ ] Approve for publishing

---

## Actions

To approve: Move this file to /Approved/ and publish manually
To reject: Move this file to /Rejected/ with reason

"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    return str(filepath)


def move_to_pending_approval(filepath: str) -> str:
    """Move draft from /Plans/ to /Pending_Approval/ for HITL review."""
    src = Path(filepath)
    dst = PENDING_APPROVAL_DIR / src.name
    
    shutil.move(str(src), str(dst))
    return str(dst)


def scan_needs_actions():
    """Scan /Needs_Actions for sales/business leads."""
    leads = []
    
    if not NEEDS_ACTIONS_DIR.exists():
        print(f"[WARN] {NEEDS_ACTIONS_DIR} does not exist")
        return leads
    
    for file in NEEDS_ACTIONS_DIR.glob("*.md"):
        if file.name in processed_files:
            continue
        
        with open(file, "r", encoding="utf-8") as f:
            content = f.read()
        
        # Check for keywords
        matched = [kw for kw in KEYWORDS if kw.lower() in content.lower()]
        
        if matched:
            # Parse YAML frontmatter if present
            sender = "Unknown"
            lead_type = "unknown"
            
            yaml_match = re.search(r"^---\n(.*?)\n---", content, re.DOTALL)
            if yaml_match:
                yaml_content = yaml_match.group(1)
                from_match = re.search(r"from:\s*(.+)", yaml_content, re.IGNORECASE)
                type_match = re.search(r"type:\s*(.+)", yaml_content, re.IGNORECASE)
                
                if from_match:
                    sender = from_match.group(1).strip()
                if type_match:
                    lead_type = type_match.group(1).strip()
            
            lead_data = {
                "source_file": file.name,
                "content": content,
                "matched_keywords": matched,
                "sender": sender,
                "type": lead_type,
            }
            
            leads.append(lead_data)
            processed_files.add(file.name)
    
    return leads


def process_leads():
    """Process all detected leads and create draft posts."""
    handbook = load_company_handbook()
    print(f"[*] Loaded Company Handbook: {COMPANY_HANDBOOK.exists()}")
    
    leads = scan_needs_actions()
    
    if not leads:
        print("[*] No new sales/business leads found")
        return []
    
    print(f"[*] Found {len(leads)} lead(s) to process")
    
    results = []
    for lead in leads:
        print(f"\n[*] Processing: {lead['source_file']}")
        print(f"    Keywords: {', '.join(lead['matched_keywords'])}")
        
        # Extract service/benefit info
        service_info = extract_service_info(lead["content"])
        lead["service"] = service_info["service"]
        lead["benefit"] = service_info["benefit"]
        
        # Generate post
        post_content = generate_linkedin_post(lead, handbook)
        print(f"    Draft: {post_content[:60]}...")
        
        # Save draft
        draft_path = save_draft(lead, post_content)
        print(f"    Saved draft: {draft_path}")
        
        # Move to pending approval (HITL)
        final_path = move_to_pending_approval(draft_path)
        print(f"    Moved to Pending_Approval: {final_path}")
        
        results.append(final_path)
    
    return results


def main():
    """Main entry point."""
    print("=" * 60)
    print("Auto LinkedIn Poster - Silver Tier Skill")
    print("=" * 60)
    print(f"[*] Scanning: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Keywords: {', '.join(KEYWORDS)}")
    print(f"[*] HITL: Enabled (drafts -> Pending_Approval)")
    print()
    
    results = process_leads()
    
    print()
    print("=" * 60)
    if results:
        print(f"[SUCCESS] Created {len(results)} draft(s) for approval")
        for path in results:
            print(f"  -> {path}")
    else:
        print("[INFO] No drafts created")
    print("=" * 60)


if __name__ == "__main__":
    main()
