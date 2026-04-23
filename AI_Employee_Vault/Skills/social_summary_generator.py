#!/usr/bin/env python3
"""
Social Summary Generator - Gold Tier Skill
==========================================
Generates intelligent summaries and draft responses for Facebook/Instagram
messages detected in /Needs_Actions.

Features:
- Scans /Needs_Actions for Facebook/Instagram message files
- Generates concise summaries of message content
- Drafts professional responses for sales leads
- Creates LinkedIn post drafts for business opportunities
- Saves drafts to /Plans/ for HITL approval

Usage:
------
python Skills/social_summary_generator.py

Or with PM2:
pm2 start Skills/social_summary_generator.py --name "social_summary" --interpreter python

Trigger:
--------
@Social Summary Generator process Needs_Action
"""

import os
import re
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
NEEDS_ACTIONS_DIR = PROJECT_ROOT / "Needs_Actions"
PLANS_DIR = PROJECT_ROOT / "Plans"
PENDING_APPROVAL_DIR = PROJECT_ROOT / "Pending_Approval"
LOGS_DIR = PROJECT_ROOT / "Logs"

# Ensure directories exist
for dir_path in [NEEDS_ACTIONS_DIR, PLANS_DIR, PENDING_APPROVAL_DIR, LOGS_DIR]:
    dir_path.mkdir(parents=True, exist_ok=True)

# Detection patterns
SOCIAL_FILE_PATTERN = re.compile(r'^(facebook|instagram)_.*\.md$', re.IGNORECASE)

# Classification keywords
SALES_KEYWORDS = ['sales', 'client', 'project', 'business', 'lead', 'buy', 'purchase', 'service', 'pricing']
PARTNERSHIP_KEYWORDS = ['partnership', 'opportunity', 'collaborate', 'collaboration', 'joint venture']
URGENT_KEYWORDS = ['urgent', 'asap', 'immediate', 'emergency', 'quick', 'fast']

# Track processed files
processed_files = set()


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


def is_social_message_file(filename: str) -> bool:
    """Check if file is a Facebook/Instagram message file."""
    return bool(SOCIAL_FILE_PATTERN.match(filename))


def classify_message_type(content: str, frontmatter: Dict[str, Any]) -> Tuple[str, str]:
    """
    Classify message type and priority.
    
    Returns:
        Tuple of (lead_type, priority)
    """
    content_lower = content.lower()
    
    # Check for urgent keywords first
    if any(kw in content_lower for kw in URGENT_KEYWORDS):
        return "urgent", "high"
    
    # Check for sales keywords
    if any(kw in content_lower for kw in SALES_KEYWORDS):
        return "sales_lead", "high"
    
    # Check for partnership keywords
    if any(kw in content_lower for kw in PARTNERSHIP_KEYWORDS):
        return "partnership_inquiry", "medium"
    
    # Default to general message
    return "general", "normal"


def generate_summary(content: str, frontmatter: Dict[str, Any], max_length: int = 150) -> str:
    """Generate a concise summary of the message."""
    # Extract the main message body (after frontmatter)
    body_match = re.search(r"---\n.*?\n---\n(.+)", content, re.DOTALL)
    if body_match:
        body = body_match.group(1)
        # Remove markdown headers, bold markers, and extra whitespace
        body = re.sub(r'^#+\s*', '', body, flags=re.MULTILINE)
        body = re.sub(r'\*\*([^*]+)\*\*', r'\1', body)  # Remove bold markers
        body = re.sub(r'---+', '', body)  # Remove horizontal rules
        body = re.sub(r'\s+', ' ', body).strip()
        
        # Look for "Message Content" section
        content_match = re.search(r'Message Content\s*(.+?)(?:---|$)', body, re.DOTALL)
        if content_match:
            body = content_match.group(1).strip()
    else:
        body = content
    
    # Clean up any remaining markdown
    body = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', body)  # Remove links
    body = re.sub(r'[_*`]', '', body)  # Remove italic/code markers
    
    # Truncate to max length
    if len(body) <= max_length:
        return body
    
    # Try to truncate at sentence boundary
    truncated = body[:max_length]
    last_period = truncated.rfind('.')
    if last_period > 0:
        return truncated[:last_period + 1]
    
    return truncated + "..."


def extract_key_points(content: str) -> List[str]:
    """Extract key points from the message."""
    points = []
    
    # First, extract the message body content
    body_match = re.search(r"---\n.*?\n---\n(.+)", content, re.DOTALL)
    if body_match:
        body = body_match.group(1)
        # Look for "Message Content" section
        content_match = re.search(r'Message Content\s*(.+?)(?:---|$)', body, re.DOTALL)
        if content_match:
            body = content_match.group(1)
    else:
        body = content
    
    # Look for bullet points or numbered lists
    bullet_pattern = r'^[\s]*[-*•]\s*(.+)$'
    number_pattern = r'^[\s]*\d+[.)]\s*(.+)$'
    
    for line in body.split('\n'):
        line = line.strip()
        # Skip markdown headers and separators
        if line.startswith('#') or line.startswith('---') or line.startswith('**'):
            continue
        match = re.match(bullet_pattern, line) or re.match(number_pattern, line)
        if match:
            point = match.group(1).strip()
            if 10 < len(point) < 200:  # Avoid very short or long points
                points.append(point)
    
    # If no bullet points found, extract key sentences
    if not points:
        # Clean the body first
        clean_body = re.sub(r'\*\*([^*]+)\*\*', r'\1', body)
        clean_body = re.sub(r'^#+\s*', '', clean_body, flags=re.MULTILINE)
        clean_body = re.sub(r'\s+', ' ', clean_body).strip()
        
        sentences = re.split(r'[.!?]', clean_body)
        for sentence in sentences[:3]:  # First 3 sentences
            sentence = sentence.strip()
            if 15 < len(sentence) < 150:
                points.append(sentence)
    
    return points[:5]  # Max 5 key points


def generate_response(message_data: Dict[str, Any], lead_type: str) -> str:
    """Generate a draft response based on message type."""
    sender = message_data.get('from', 'there')
    platform = message_data.get('platform', 'social media')
    summary = message_data.get('summary', '')
    
    # Extract topic from summary
    topic = "your message"
    if summary:
        # Try to extract first meaningful phrase
        words = summary.split()[:5]
        if words:
            topic = ' '.join(words)
    
    if lead_type == "sales_lead":
        response = f"""Hi {sender},

Thank you for reaching out via {platform.title()} regarding {topic}.

I appreciate your interest in our services. I'd be happy to discuss how we can help with your needs and explore potential opportunities together.

Would you be available for a quick call this week to discuss this further? Please let me know what time works best for you.

Looking forward to connecting!

Best regards,
[Your Name]"""

    elif lead_type == "partnership_inquiry":
        response = f"""Hi {sender},

Thanks for your interest in a potential partnership via {platform.title()}.

This sounds like an exciting opportunity! I'd love to learn more about what you have in mind and explore how we might work together.

Could you share more details about your proposal? I'm particularly interested in understanding:
- What type of collaboration you're envisioning
- How we can create mutual value
- Next steps you have in mind

Looking forward to hearing from you.

Best regards,
[Your Name]"""

    elif lead_type == "urgent":
        response = f"""Hi {sender},

I received your urgent message regarding {topic}.

I understand this requires immediate attention. Let me look into this right away and get back to you as soon as possible.

Could you please provide any additional details that might help me address this quickly?

Best regards,
[Your Name]"""

    else:  # general
        response = f"""Hi {sender},

Thank you for your message via {platform.title()}.

I've received your message and will get back to you soon.

Best regards,
[Your Name]"""

    return response


def generate_linkedin_post_draft(message_data: Dict[str, Any]) -> str:
    """Generate a LinkedIn post draft based on sales lead."""
    summary = message_data.get('summary', 'New business opportunity')
    
    post = f"""🚀 Exciting Business Opportunity!

Just connected with a potential client about {summary[:50]}...

Always grateful for these moments when innovation meets opportunity. Here's to building great things together!

#Business #Sales #Networking #Growth #Opportunity #Entrepreneurship"""

    return post


def create_draft_file(message_data: Dict[str, Any], lead_type: str, priority: str) -> str:
    """Create draft response file in /Plans/."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    platform = message_data.get('platform', 'social')
    filename = f"facebook_draft_{timestamp}.md"
    filepath = PLANS_DIR / filename

    # Generate content
    summary = generate_summary(
        message_data.get('content', ''),
        message_data.get('frontmatter', {}),
    )
    
    key_points = extract_key_points(message_data.get('content', ''))
    response = generate_response(message_data, lead_type)
    
    # Build draft content
    content = f"""---
type: social_response_draft
platform: {message_data.get('platform', 'unknown')}
original_file: {message_data.get('original_file', 'unknown')}
lead_type: {lead_type}
priority: {priority}
status: pending_approval
created: {datetime.now().isoformat()}
sender: {message_data.get('from', 'unknown')}
---

# Social Media Response Draft

**Platform:** {message_data.get('platform', 'Unknown').title()}
**From:** {message_data.get('from', 'Unknown')}
**Lead Type:** {lead_type.replace('_', ' ').title()}
**Priority:** {priority.title()}
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

## Message Summary

{summary}

---

## Key Points

"""
    
    if key_points:
        for point in key_points:
            content += f"- {point}\n"
    else:
        content += "- Review original message for details\n"
    
    content += f"""
---

## Suggested Response

```
{response}
```

---

## Suggested LinkedIn Post (Sales Lead)

```
{generate_linkedin_post_draft(message_data)}
```

---

## Actions

- [ ] Review and edit response above
- [ ] Move to `/Pending_Approval/` for HITL approval
- [ ] On approval, send via {message_data.get('platform', 'platform')}
- [ ] For sales leads, consider posting to LinkedIn

---

## Original Message

See: `{message_data.get('original_file', 'N/A')}` in `/Needs_Actions/`

"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    return str(filepath)


def create_log_entry(processed_items: List[Dict[str, Any]]) -> str:
    """Create log entry for processed messages."""
    date_str = datetime.now().strftime("%Y%m%d")
    log_file = LOGS_DIR / f"social_summary_{date_str}.md"
    
    # Create or append to log file
    if not log_file.exists():
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"# Social Summary Generator Log - {datetime.now().strftime('%Y-%m-%d')}\n\n")
            f.write("| Time | Platform | Sender | Lead Type | Priority | Status |\n")
            f.write("|------|----------|--------|-----------|----------|--------|\n")
    
    with open(log_file, "a", encoding="utf-8") as f:
        for item in processed_items:
            f.write(f"| {item['time']} | {item['platform']} | {item['sender']} | {item['lead_type']} | {item['priority']} | {item['status']} |\n")
    
    return str(log_file)


def process_social_messages() -> List[Dict[str, Any]]:
    """Process all Facebook/Instagram message files in /Needs_Actions."""
    processed_items = []
    
    if not NEEDS_ACTIONS_DIR.exists():
        print("[*] /Needs_Actions directory not found")
        return processed_items
    
    files = [f for f in NEEDS_ACTIONS_DIR.glob("*.md") if f.name not in processed_files]
    social_files = [f for f in files if is_social_message_file(f.name)]
    
    if not social_files:
        print("[*] No Facebook/Instagram message files found in /Needs_Actions")
        return processed_items
    
    print(f"\n[*] Found {len(social_files)} social message(s) to process\n")
    
    for filepath in social_files:
        print(f"[*] Processing: {filepath.name}")
        
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            
            # Parse frontmatter
            frontmatter = parse_yaml_frontmatter(content)
            
            # Extract message data
            message_data = {
                'platform': frontmatter.get('platform', 'unknown'),
                'from': frontmatter.get('from', 'Unknown'),
                'content': content,
                'original_file': filepath.name,
                'frontmatter': frontmatter
            }
            
            # Classify message
            lead_type, priority = classify_message_type(content, frontmatter)
            
            print(f"  -> Platform: {message_data['platform'].title()}")
            print(f"  -> From: {message_data['from']}")
            print(f"  -> Lead Type: {lead_type.replace('_', ' ').title()}")
            print(f"  -> Priority: {priority.title()}")
            
            # Generate summary
            summary = generate_summary(content, frontmatter)
            print(f"  -> Summary: {summary[:50]}...")
            
            # Create draft file
            draft_path = create_draft_file(message_data, lead_type, priority)
            print(f"  -> Draft created: {draft_path}")
            
            # Track processed item
            processed_items.append({
                'time': datetime.now().strftime("%H:%M:%S"),
                'platform': message_data['platform'],
                'sender': message_data['from'],
                'lead_type': lead_type,
                'priority': priority,
                'status': 'draft_created',
                'draft_path': draft_path,
                'original_file': filepath.name
            })
            
            processed_files.add(filepath.name)
            
        except Exception as e:
            print(f"  [ERROR] Failed to process: {str(e)}")
            processed_items.append({
                'time': datetime.now().strftime("%H:%M:%S"),
                'platform': 'unknown',
                'sender': 'unknown',
                'lead_type': 'error',
                'priority': 'error',
                'status': f'error: {str(e)}',
                'draft_path': '',
                'original_file': filepath.name
            })
    
    return processed_items


def main():
    """Main entry point."""
    print("=" * 60)
    print("Social Summary Generator - Gold Tier Skill")
    print("=" * 60)
    print(f"[*] Needs Actions: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Plans: {PLANS_DIR}")
    print(f"[*] Logs: {LOGS_DIR}")
    print()
    
    # Process social messages
    processed_items = process_social_messages()
    
    # Create log
    if processed_items:
        log_path = create_log_entry(processed_items)
        print()
        print("=" * 60)
        print(f"[SUCCESS] Social summary generation complete!")
        print(f"[LOG] Log file: {log_path}")
        print()
        print(f"  Total Processed: {len(processed_items)}")
        
        # Count by type
        sales_count = sum(1 for i in processed_items if i['lead_type'] == 'sales_lead')
        partnership_count = sum(1 for i in processed_items if i['lead_type'] == 'partnership_inquiry')
        general_count = sum(1 for i in processed_items if i['lead_type'] == 'general')
        
        print(f"  Sales Leads: {sales_count}")
        print(f"  Partnership Inquiries: {partnership_count}")
        print(f"  General Messages: {general_count}")
        print()
        print(f"  Drafts saved to: {PLANS_DIR}")
        print(f"  Next step: Review drafts and move to /Pending_Approval/ for HITL")
        print("=" * 60)
    else:
        print()
        print("=" * 60)
        print("[INFO] No social messages processed")
        print("=" * 60)
    
    return processed_items


if __name__ == "__main__":
    main()
