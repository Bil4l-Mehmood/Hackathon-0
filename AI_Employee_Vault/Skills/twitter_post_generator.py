#!/usr/bin/env python3
"""
Twitter Post Generator - Gold Tier Skill
========================================
Generates intelligent summaries and draft tweet responses for Twitter (X)
messages detected in /Needs_Actions.

Features:
- Scans /Needs_Actions for Twitter DM/mention files
- Generates concise summaries of tweets/DMs
- Drafts professional responses for sales leads
- Creates tweet threads for detailed responses
- Saves drafts to /Plans/ for HITL approval

Usage:
------
python Skills/twitter_post_generator.py

Or with PM2:
pm2 start Skills/twitter_post_generator.py --name "twitter_generator" --interpreter python

Trigger:
--------
@Twitter Post Generator process Needs_Action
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
TWITTER_FILE_PATTERN = re.compile(r'^twitter_(dm|mention)_.*\.md$', re.IGNORECASE)

# Classification keywords
SALES_KEYWORDS = ['sales', 'client', 'project', 'business', 'lead', 'buy', 'purchase', 'service', 'pricing', 'quote']
PARTNERSHIP_KEYWORDS = ['partnership', 'opportunity', 'collaborate', 'collaboration', 'joint venture', 'collab']
HIRING_KEYWORDS = ['hiring', 'job', 'career', 'position', 'role', 'opportunity', 'looking for']
URGENT_KEYWORDS = ['urgent', 'asap', 'immediate', 'emergency', 'quick', 'fast', 'rush']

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


def is_twitter_file(filename: str) -> bool:
    """Check if file is a Twitter DM/mention file."""
    return bool(TWITTER_FILE_PATTERN.match(filename))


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
    
    # Check for hiring keywords
    if any(kw in content_lower for kw in HIRING_KEYWORDS):
        return "hiring_opportunity", "medium"
    
    # Default to general mention
    return "general_mention", "normal"


def generate_summary(content: str, frontmatter: Dict[str, Any], max_length: int = 150) -> str:
    """Generate a concise summary of the tweet/DM."""
    # Extract the main message body (after frontmatter)
    body_match = re.search(r"---\n.*?\n---\n(.+)", content, re.DOTALL)
    if body_match:
        body = body_match.group(1)
        # Remove markdown headers, bold markers, and extra whitespace
        body = re.sub(r'^#+\s*', '', body, flags=re.MULTILINE)
        body = re.sub(r'\*\*([^*]+)\*\*', r'\1', body)  # Remove bold markers
        body = re.sub(r'---+', '', body)  # Remove horizontal rules
        body = re.sub(r'\s+', ' ', body).strip()
        
        # Look for "Full Content" section
        content_match = re.search(r'Full Content\s*(.+?)(?:---|$)', body, re.DOTALL)
        if content_match:
            body = content_match.group(1).strip()
    else:
        body = content
    
    # Clean up any remaining markdown
    body = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', body)  # Remove links
    body = re.sub(r'[_*`]', '', body)  # Remove italic/code markers
    body = re.sub(r'https?://\S+', '', body)  # Remove URLs
    body = re.sub(r'@\w+', '', body)  # Remove @mentions
    
    # Truncate to max length
    if len(body) <= max_length:
        return body.strip()
    
    # Try to truncate at sentence boundary
    truncated = body[:max_length]
    last_period = truncated.rfind('.')
    if last_period > 0:
        return truncated[:last_period + 1].strip()
    
    return truncated.strip() + "..."


def extract_key_points(content: str) -> List[str]:
    """Extract key points from the message."""
    points = []
    
    # First, extract the message body content
    body_match = re.search(r"---\n.*?\n---\n(.+)", content, re.DOTALL)
    if body_match:
        body = body_match.group(1)
        # Look for "Full Content" section
        content_match = re.search(r'Full Content\s*(.+?)(?:---|$)', body, re.DOTALL)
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


def generate_dm_response(message_data: Dict[str, Any], lead_type: str) -> str:
    """Generate a draft DM response based on message type."""
    username = message_data.get('username', 'there')
    summary = message_data.get('summary', '')
    
    # Extract topic from summary
    topic = "your message"
    if summary:
        words = summary.split()[:5]
        if words:
            topic = ' '.join(words)
    
    if lead_type == "sales_lead":
        response = f"""Hi @{username}! Thanks for reaching out about {topic}.

I'd love to discuss how we can help with your project. DM me your email or let's schedule a quick call this week!

Looking forward to connecting! 🚀

#BusinessGrowth"""

    elif lead_type == "partnership_inquiry":
        response = f"""Hi @{username}! This sounds like an exciting opportunity!

I'd love to explore potential collaboration. Let's connect via DM to discuss further. 🤝

#Partnership #Growth"""

    elif lead_type == "hiring_opportunity":
        response = f"""Hi @{username}! Thanks for sharing this opportunity.

I'm interested in learning more about this role. Could you share additional details via DM?

#CareerOpportunity #Hiring"""

    elif lead_type == "urgent":
        response = f"""Hi @{username}! I received your urgent message.

Let me look into this right away and get back to you ASAP. Please share any additional details that might help.

#HereToHelp"""

    else:  # general_mention
        response = f"""Hi @{username}! Thanks for the mention!

Appreciate you sharing this with your network. 🙌

#Grateful"""

    return response


def generate_tweet_reply(message_data: Dict[str, Any], lead_type: str) -> str:
    """Generate a public tweet reply (under 280 chars)."""
    username = message_data.get('username', 'user')
    summary = message_data.get('summary', '')[:80]
    
    if lead_type == "sales_lead":
        reply = f"@{username} Thanks for your interest! Let's discuss your project. DM me your email or let's schedule a call this week! 🚀 #BusinessGrowth"
    elif lead_type == "partnership_inquiry":
        reply = f"@{username} Exciting opportunity! Let's connect via DM to explore collaboration possibilities. 🤝 #Partnership"
    elif lead_type == "hiring_opportunity":
        reply = f"@{username} Interesting role! Would love to learn more details. Sending you a DM! #CareerOpportunity"
    elif lead_type == "urgent":
        reply = f"@{username} Got your message! Looking into this now and will respond ASAP. #HereToHelp"
    else:
        reply = f"@{username} Thanks for the mention! Appreciate you sharing! 🙌 #Grateful"
    
    # Ensure under 280 characters
    if len(reply) > 280:
        reply = reply[:277] + "..."
    
    return reply


def generate_tweet_thread(message_data: Dict[str, Any]) -> List[str]:
    """Generate a tweet thread for detailed sales response."""
    username = message_data.get('username', 'user')
    summary = message_data.get('summary', '')[:100]
    
    thread = [
        f"1/4 @{username} Thanks for reaching out about {summary}... Let me share how we can help! 🧵",
        "2/4 We specialize in delivering tailored solutions that drive real business results. Our team has helped 100+ clients achieve their goals. 📈",
        "3/4 Here's what sets us apart:\n- Personalized approach\n- Proven track record\n- Dedicated support\n- Competitive pricing",
        "4/4 Ready to get started? DM me your email or let's schedule a quick discovery call. Looking forward to working together! 🚀 #BusinessGrowth #Sales"
    ]
    
    # Ensure each tweet is under 280 characters
    for i in range(len(thread)):
        if len(thread[i]) > 280:
            thread[i] = thread[i][:277] + "..."
    
    return thread


def create_draft_file(message_data: Dict[str, Any], lead_type: str, priority: str) -> str:
    """Create draft response file in /Plans/."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"twitter_draft_{timestamp}.md"
    filepath = PLANS_DIR / filename

    # Generate content
    summary = generate_summary(
        message_data.get('content', ''),
        message_data.get('frontmatter', {}),
    )
    
    key_points = extract_key_points(message_data.get('content', ''))
    dm_response = generate_dm_response(message_data, lead_type)
    tweet_reply = generate_tweet_reply(message_data, lead_type)
    tweet_thread = generate_tweet_thread(message_data)
    
    # Build draft content
    content = f"""---
type: twitter_response_draft
platform: twitter
original_file: {message_data.get('original_file', 'unknown')}
item_type: {message_data.get('item_type', 'unknown')}
lead_type: {lead_type}
priority: {priority}
status: pending_approval
created: {datetime.now().isoformat()}
username: {message_data.get('username', 'unknown')}
---

# Twitter Response Draft

**Platform:** Twitter (X)
**From:** @{message_data.get('username', 'Unknown')}
**Type:** {message_data.get('item_type', 'unknown').title()}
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

## Suggested DM Response

```
{dm_response}
```

---

## Suggested Tweet Reply (Public)

```
{tweet_reply}
```

---

## Suggested Tweet Thread (Sales Lead)

```
{chr(10).join(tweet_thread)}
```

---

## Actions

- [ ] Review and edit response above
- [ ] Move to `/Pending_Approval/` for HITL approval
- [ ] On approval, send via Twitter (X)
- [ ] For sales leads, consider following up with email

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
    log_file = LOGS_DIR / f"twitter_generator_{date_str}.md"
    
    # Create or append to log file
    if not log_file.exists():
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"# Twitter Post Generator Log - {datetime.now().strftime('%Y-%m-%d')}\n\n")
            f.write("| Time | Type | Username | Lead Type | Priority | Status |\n")
            f.write("|------|------|----------|-----------|----------|--------|\n")
    
    with open(log_file, "a", encoding="utf-8") as f:
        for item in processed_items:
            f.write(f"| {item['time']} | {item['item_type']} | @{item['username']} | {item['lead_type']} | {item['priority']} | {item['status']} |\n")
    
    return str(log_file)


def process_twitter_messages() -> List[Dict[str, Any]]:
    """Process all Twitter message files in /Needs_Actions."""
    processed_items = []
    
    if not NEEDS_ACTIONS_DIR.exists():
        print("[*] /Needs_Actions directory not found")
        return processed_items
    
    files = [f for f in NEEDS_ACTIONS_DIR.glob("*.md") if f.name not in processed_files]
    twitter_files = [f for f in files if is_twitter_file(f.name)]
    
    if not twitter_files:
        print("[*] No Twitter message files found in /Needs_Actions")
        return processed_items
    
    print(f"\n[*] Found {len(twitter_files)} Twitter message(s) to process\n")
    
    for filepath in twitter_files:
        print(f"[*] Processing: {filepath.name}")
        
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            
            # Parse frontmatter
            frontmatter = parse_yaml_frontmatter(content)
            
            # Extract message data
            message_data = {
                'platform': frontmatter.get('platform', 'twitter'),
                'username': frontmatter.get('username', 'Unknown'),
                'item_type': frontmatter.get('item_type', frontmatter.get('type', 'unknown')),
                'content': content,
                'original_file': filepath.name,
                'frontmatter': frontmatter
            }
            
            # Classify message
            lead_type, priority = classify_message_type(content, frontmatter)
            
            print(f"  -> Type: {message_data['item_type'].title()}")
            print(f"  -> From: @{message_data['username']}")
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
                'item_type': message_data['item_type'],
                'username': message_data['username'],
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
                'item_type': 'unknown',
                'username': 'unknown',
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
    print("Twitter Post Generator - Gold Tier Skill")
    print("=" * 60)
    print(f"[*] Needs Actions: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Plans: {PLANS_DIR}")
    print(f"[*] Logs: {LOGS_DIR}")
    print()
    
    # Process Twitter messages
    processed_items = process_twitter_messages()
    
    # Create log
    if processed_items:
        log_path = create_log_entry(processed_items)
        print()
        print("=" * 60)
        print(f"[SUCCESS] Twitter post generation complete!")
        print(f"[LOG] Log file: {log_path}")
        print()
        print(f"  Total Processed: {len(processed_items)}")
        
        # Count by type
        sales_count = sum(1 for i in processed_items if i['lead_type'] == 'sales_lead')
        partnership_count = sum(1 for i in processed_items if i['lead_type'] == 'partnership_inquiry')
        hiring_count = sum(1 for i in processed_items if i['lead_type'] == 'hiring_opportunity')
        general_count = sum(1 for i in processed_items if i['lead_type'] == 'general_mention')
        
        print(f"  Sales Leads: {sales_count}")
        print(f"  Partnership Inquiries: {partnership_count}")
        print(f"  Hiring Opportunities: {hiring_count}")
        print(f"  General Mentions: {general_count}")
        print()
        print(f"  Drafts saved to: {PLANS_DIR}")
        print(f"  Next step: Review drafts and move to /Pending_Approval/ for HITL")
        print("=" * 60)
    else:
        print()
        print("=" * 60)
        print("[INFO] No Twitter messages processed")
        print("=" * 60)
    
    return processed_items


if __name__ == "__main__":
    main()
