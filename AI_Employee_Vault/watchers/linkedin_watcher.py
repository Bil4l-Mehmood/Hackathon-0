#!/usr/bin/env python3
"""
LinkedIn Watcher - Silver Tier
==============================
Monitors LinkedIn for business leads in messages and notifications
Keywords: sales, client, project
Saves flagged items as .md files in /Needs_Actions with YAML frontmatter

Setup:
------
1. Install Playwright browsers: playwright install
2. First run will open browser for LinkedIn login
3. Session is saved to /session/linkedin for persistent login

Run with PM2:
-------------
pm2 start watchers/linkedin_watcher.py --name "linkedin_watcher" --interpreter python

Test:
-----
1. Have someone send you a LinkedIn message containing "project" or "client"
2. Or engage with a post about "sales" opportunities
3. Wait up to 60 seconds or run script manually
4. Check /Needs_Actions folder for generated .md file
"""

import os
import time
import asyncio
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright

# Configuration
KEYWORDS = ["sales", "client", "project"]
CHECK_INTERVAL = 60  # seconds
NEEDS_ACTIONS_DIR = Path(__file__).parent.parent / "Needs_Actions"
SESSION_PATH = Path(__file__).parent.parent / "session" / "linkedin"

# Ensure directories exist
NEEDS_ACTIONS_DIR.mkdir(parents=True, exist_ok=True)
SESSION_PATH.mkdir(parents=True, exist_ok=True)

# Track processed items to avoid duplicates
processed_items = set()


def determine_priority(text: str, notification_type: str) -> str:
    """Determine item priority based on keywords and type."""
    text_lower = text.lower()
    
    # Direct messages are higher priority
    if notification_type == "message":
        if any(kw in text_lower for kw in ["project", "client"]):
            return "high"
        return "medium"
    
    # Notifications
    if "sales" in text_lower or "client" in text_lower:
        return "high"
    if "project" in text_lower:
        return "medium"
    return "normal"


def save_item_as_md(item_data: dict) -> str:
    """Save item data as markdown file with YAML frontmatter."""
    filename = f"linkedin_{item_data['type']}_{item_data['received'].strftime('%Y%m%d_%H%M%S')}.md"
    filename = "".join(c if c.isalnum() or c in "._- " else "_" for c in filename)
    filepath = NEEDS_ACTIONS_DIR / filename

    content = f"""---
type: linkedin_{item_data['type']}
from: {item_data['sender']}
subject: LinkedIn {item_data['type'].title()} from {item_data['sender']}
received: {item_data['received'].isoformat()}
priority: {item_data['priority']}
status: pending
keywords: {', '.join(item_data['matched_keywords'])}
lead_type: business
---

# LinkedIn {item_data['type'].title()}

**From:** {item_data['sender']}  
**Type:** {item_data['type']}  
**Received:** {item_data['received'].strftime('%Y-%m-%d %H:%M:%S')}  
**Priority:** {item_data['priority']}

---

## Content

{item_data['content']}

---

## Actions

- [ ] Review lead opportunity
- [ ] Respond or take action
- [ ] Update status in frontmatter when done

"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)

    return str(filepath)


async def monitor_linkedin():
    """Monitor LinkedIn for business leads."""
    async with async_playwright() as p:
        browser = await p.chromium.launch_persistent_context(
            user_data_dir=str(SESSION_PATH),
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox"
            ]
        )

        page = browser.pages[0]
        
        print("[*] Navigating to LinkedIn...")
        await page.goto("https://www.linkedin.com/feed/")
        
        # Wait for initial load
        await page.wait_for_timeout(5000)
        
        print("[*] Please ensure you are logged in to LinkedIn")
        print("[*] Session will be saved for future runs")
        
        while True:
            try:
                await check_notifications(page)
                await check_messages(page)
            except Exception as e:
                print(f"[ERROR] Check failed: {e}")
            
            await page.wait_for_timeout(CHECK_INTERVAL * 1000)


async def check_notifications(page):
    """Check notifications for business leads."""
    try:
        # Click on notifications bell
        notifications_btn = await page.query_selector('button[aria-label="Notifications"]')
        if notifications_btn:
            await notifications_btn.click()
            await page.wait_for_timeout(2000)
            
            # Get notification items
            notification_items = await page.query_selector_all('ul[aria-label="Notifications list"] li')
            
            for item in notification_items[:10]:  # Check last 10 notifications
                try:
                    item_id = await item.get_attribute('data-id')
                    if item_id in processed_items:
                        continue
                    
                    content_elem = await item.query_selector('span[dir="ltr"]')
                    if not content_elem:
                        continue
                    
                    content = await content_elem.inner_text()
                    
                    # Check for keywords
                    matched = [kw for kw in KEYWORDS if kw.lower() in content.lower()]
                    
                    if matched:
                        processed_items.add(item_id)
                        
                        # Try to get sender name
                        sender_elem = await item.query_selector('strong')
                        sender = await sender_elem.inner_text() if sender_elem else "Unknown"
                        
                        item_data = {
                            "sender": sender,
                            "content": content,
                            "received": datetime.now(),
                            "priority": determine_priority(content, "notification"),
                            "matched_keywords": matched,
                            "type": "notification"
                        }
                        
                        filepath = save_item_as_md(item_data)
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] Saved notification: {filepath}")
                        print(f"  From: {sender}")
                        print(f"  Matched: {', '.join(matched)}")
                        
                except Exception:
                    continue
            
            # Close notifications panel
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(500)
            
    except Exception as e:
        print(f"[ERROR] Notification check error: {e}")


async def check_messages(page):
    """Check messaging for business leads."""
    try:
        # Navigate to messaging
        messaging_btn = await page.query_selector('a[aria-label="Messaging"]')
        if messaging_btn:
            await messaging_btn.click()
            await page.wait_for_timeout(3000)
            
            # Get conversation list
            conversations = await page.query_selector_all('ul[aria-label="Conversations"] li')
            
            for conv in conversations[:10]:
                try:
                    conv_id = await conv.get_attribute('data-id')
                    if conv_id in processed_items:
                        continue
                    
                    # Check for unread indicator
                    unread = await conv.query_selector('span[aria-label*="unread"]')
                    if not unread:
                        continue
                    
                    # Get sender and preview
                    sender_elem = await conv.query_selector('h3 span[dir="ltr"]')
                    preview_elem = await conv.query_selector('span[dir="ltr"]:last-of-type')
                    
                    if not preview_elem:
                        continue
                    
                    sender = await sender_elem.inner_text() if sender_elem else "Unknown"
                    preview = await preview_elem.inner_text()
                    
                    # Check for keywords
                    matched = [kw for kw in KEYWORDS if kw.lower() in preview.lower()]
                    
                    if matched:
                        processed_items.add(conv_id)
                        
                        item_data = {
                            "sender": sender,
                            "content": preview,
                            "received": datetime.now(),
                            "priority": determine_priority(preview, "message"),
                            "matched_keywords": matched,
                            "type": "message"
                        }
                        
                        filepath = save_item_as_md(item_data)
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] Saved message: {filepath}")
                        print(f"  From: {sender}")
                        print(f"  Matched: {', '.join(matched)}")
                        
                except Exception:
                    continue
            
            # Navigate back to feed
            await page.goto("https://www.linkedin.com/feed/")
            await page.wait_for_timeout(2000)
            
    except Exception as e:
        print(f"[ERROR] Message check error: {e}")


def main():
    """Main entry point."""
    print(f"[*] LinkedIn Watcher started (checking every {CHECK_INTERVAL}s)")
    print(f"[*] Monitoring keywords: {', '.join(KEYWORDS)}")
    print(f"[*] Saving to: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Session path: {SESSION_PATH}")
    print()
    print("[*] LinkedIn will open in browser")
    print("[*] Please log in if not already logged in")
    print()

    asyncio.run(monitor_linkedin())


if __name__ == "__main__":
    main()
