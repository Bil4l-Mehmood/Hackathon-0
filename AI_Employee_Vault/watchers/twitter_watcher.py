#!/usr/bin/env python3
"""
Twitter (X) Watcher - Gold Tier (Error Recovery)
=================================================
Monitors Twitter (X) for DMs, tweets, and notifications with keywords: sales, client, project
Saves flagged content as .md files in /Needs_Actions with YAML frontmatter

Gold Tier Error Recovery:
- Exponential backoff retry on browser/network errors (max 3 retries, 1-60s delay)
- Error logging to /Logs/error_twitter_watcher_[date].log
- Graceful skip on bad messages, continue loop
- Auto-reconnect on session timeout
- Error files in /Errors/ for critical failures

Setup:
------
1. Install Playwright browsers: playwright install
2. First run will open browser for Twitter (X) login
3. Session is saved to /session/twitter for persistent login

Run with PM2:
-------------
pm2 start watchers/twitter_watcher.py --name "twitter_watcher" --interpreter python

Test:
-----
1. Send yourself a Twitter DM containing "sales" or "project"
2. Wait up to 60 seconds or run script manually
3. Check /Needs_Actions folder for generated .md file

Test Error Recovery:
--------------------
1. Close browser during monitoring
2. Watcher should detect and attempt reconnection
3. Check /Logs/error_twitter_watcher_[date].log
"""

import os
import sys
import time
import asyncio
import re
import traceback
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright, Page
from playwright.async_api import Error as PlaywrightError

# Add utils to path
sys.path.insert(0, str(Path(__file__).parent.parent / "utils"))
from error_recovery import (
    log_error,
    write_error_file,
    create_degradation_plan,
    graceful_skip,
    MAX_RETRIES,
    BASE_DELAY,
    MAX_DELAY
)

# Configuration
KEYWORDS = ["sales", "client", "project", "business", "lead", "partnership", "opportunity", "hiring", "collaboration"]
CHECK_INTERVAL = 60  # seconds
NEEDS_ACTIONS_DIR = Path(__file__).parent.parent / "Needs_Actions"
SESSION_PATH = Path(__file__).parent.parent / "session" / "twitter"
COMPONENT_NAME = "twitter_watcher"

# Ensure directories exist
NEEDS_ACTIONS_DIR.mkdir(parents=True, exist_ok=True)
SESSION_PATH.mkdir(parents=True, exist_ok=True)

# Track processed items to avoid duplicates
processed_items = set()

# Error tracking
error_count = 0
consecutive_errors = 0
MAX_CONSECUTIVE_ERRORS = 10


def determine_priority(text: str, item_type: str) -> str:
    """Determine item priority based on keywords and type."""
    text_lower = text.lower()

    # DMs are higher priority than public mentions
    if item_type == "dm":
        if any(kw in text_lower for kw in ["urgent", "asap", "immediate"]):
            return "high"
        if any(kw in text_lower for kw in ["sales", "client", "project", "hiring"]):
            return "high"
        if any(kw in text_lower for kw in ["business", "partnership", "opportunity"]):
            return "medium"
        return "normal"
    else:  # tweet/mention
        if any(kw in text_lower for kw in ["sales", "client", "project"]):
            return "high"
        if any(kw in text_lower for kw in ["partnership", "opportunity"]):
            return "medium"
        return "normal"


def extract_summary(text: str, max_length: int = 200) -> str:
    """Extract a brief summary from the tweet/DM."""
    # Clean up text
    text = re.sub(r'\s+', ' ', text).strip()
    # Remove URLs
    text = re.sub(r'https?://\S+', '', text)
    # Remove @mentions for cleaner summary
    text = re.sub(r'@\w+', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    
    if len(text) <= max_length:
        return text
    
    # Truncate at sentence boundary
    truncated = text[:max_length]
    last_period = truncated.rfind('.')
    if last_period > 0:
        return truncated[:last_period + 1]
    
    return truncated + "..."


def save_item_as_md(item_data: dict) -> str:
    """Save Twitter item data as markdown file with YAML frontmatter."""
    try:
        timestamp = item_data['received'].strftime('%Y%m%d_%H%M%S')
        username_clean = re.sub(r'[^\w\s-]', '', item_data.get('username', 'unknown')[:20])
        filename = f"twitter_{item_data['type']}_{timestamp}_{username_clean}.md"
        filepath = NEEDS_ACTIONS_DIR / filename

        content = f"""---
type: twitter_{item_data['type']}
platform: twitter
from: {item_data.get('username', 'Unknown')}
username: {item_data.get('username', 'Unknown')}
received: {item_data['received'].isoformat()}
priority: {item_data['priority']}
status: pending
keywords: {', '.join(item_data['matched_keywords'])}
tweet_id: {item_data.get('tweet_id', 'N/A')}
item_type: {item_data['type']}
---

# Twitter (X) {item_data['type'].title()}

**From:** @{item_data.get('username', 'Unknown')}
**Platform:** Twitter (X)
**Type:** {item_data['type'].title()}
**Received:** {item_data['received'].strftime('%Y-%m-%d %H:%M:%S')}
**Priority:** {item_data['priority']}

---

## Summary

{item_data['summary']}

---

## Full Content

{item_data['text']}

---

## Actions

- [ ] Review and classify (personal vs business)
- [ ] Route to Cross Domain Integrator
- [ ] For DMs: Draft response using Twitter Post Generator
- [ ] For mentions: Consider engagement/response
- [ ] Update status in frontmatter when done

"""

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        return str(filepath)
    
    except Exception as e:
        log_error(COMPONENT_NAME, e, f"Failed to save Twitter {item_data.get('type', 'unknown')} item")
        write_error_file(COMPONENT_NAME, e, {
            "type": item_data.get('type', 'unknown'),
            "username": item_data.get('username', 'unknown')
        })
        return ""


async def monitor_twitter(page):
    """Monitor Twitter (X) for DMs and notifications."""
    print("[*] Monitoring Twitter (X)...")
    
    try:
        # Check Direct Messages
        await check_twitter_dms(page)
        
        # Check Notifications/Mentions
        await check_twitter_notifications(page)
        
    except Exception as e:
        print(f"[ERROR] Twitter monitoring error: {e}")


async def check_twitter_dms(page):
    """Check Twitter Direct Messages for business-related messages."""
    try:
        # Navigate to DMs
        await page.goto("https://twitter.com/messages", wait_until="domcontentloaded")
        await page.wait_for_timeout(5000)
        
        # Look for conversation items in DM list
        conversations = await page.query_selector_all('div[data-testid="DMDrawer"] div[role="group"] a[href^="/messages/"]')
        
        if not conversations:
            # Try alternative selector for DM list items
            conversations = await page.query_selector_all('div[aria-label*="message"]')
        
        for conv in conversations[:10]:  # Check top 10 conversations
            try:
                # Get conversation preview text
                preview_elem = await conv.query_selector('span[dir="auto"], span[dir="ltr"]')
                if not preview_elem:
                    continue
                
                preview_text = await preview_elem.inner_text()
                
                # Check for keywords in preview
                matched = [kw for kw in KEYWORDS if kw.lower() in preview_text.lower()]
                
                if matched:
                    # Click to open conversation for full details
                    await conv.click()
                    await page.wait_for_timeout(1500)
                    
                    # Get username/sender
                    username_elem = await page.query_selector('div[data-testid="conversationHeader"] span[dir="auto"]')
                    username = await username_elem.inner_text() if username_elem else "Unknown"
                    
                    # Get recent messages
                    messages = await page.query_selector_all('div[data-testid="messageEntry"]')
                    
                    for msg in messages[-5:]:  # Last 5 messages
                        try:
                            msg_text_elem = await msg.query_selector('span[dir="auto"]')
                            if not msg_text_elem:
                                continue
                            
                            msg_text = await msg_text_elem.inner_text()
                            msg_id = await msg.get_attribute('data-testid') or str(hash(msg_text))
                            
                            if msg_id in processed_items:
                                continue
                            
                            # Check keywords in full message
                            msg_matched = [kw for kw in KEYWORDS if kw.lower() in msg_text.lower()]
                            
                            if msg_matched:
                                processed_items.add(msg_id)
                                
                                message_data = {
                                    "type": "dm",
                                    "username": username,
                                    "text": msg_text,
                                    "summary": extract_summary(msg_text),
                                    "received": datetime.now(),
                                    "priority": determine_priority(msg_text, "dm"),
                                    "matched_keywords": msg_matched,
                                    "tweet_id": msg_id
                                }
                                
                                filepath = save_item_as_md(message_data)
                                print(f"[{datetime.now().strftime('%H:%M:%S')}] [Twitter DM] Saved: {filepath}")
                                print(f"  From: @{username}")
                                print(f"  Matched: {', '.join(msg_matched)}")
                        
                        except Exception:
                            continue
                    
                    # Navigate back to DM list
                    back_button = await page.query_selector('button[aria-label="Back"]')
                    if back_button:
                        await back_button.click()
                        await page.wait_for_timeout(500)
                
            except Exception:
                continue
                
    except Exception as e:
        print(f"[ERROR] Twitter DM check error: {e}")


async def check_twitter_notifications(page):
    """Check Twitter notifications for mentions with business keywords."""
    try:
        # Navigate to notifications
        await page.goto("https://twitter.com/notifications", wait_until="domcontentloaded")
        await page.wait_for_timeout(5000)
        
        # Look for notification items (mentions, replies)
        notifications = await page.query_selector_all('article[data-testid="tweet"]')
        
        for notif in notifications[:15]:  # Check top 15 notifications
            try:
                # Get the tweet content
                tweet_elem = await notif.query_selector('div[data-testid="tweetText"]')
                if not tweet_elem:
                    continue
                
                tweet_text = await tweet_elem.inner_text()
                
                # Check for keywords
                matched = [kw for kw in KEYWORDS if kw.lower() in tweet_text.lower()]
                
                if matched:
                    # Get tweet ID
                    tweet_id = str(hash(tweet_text))
                    
                    if tweet_id in processed_items:
                        continue
                    
                    # Get username
                    username_elem = await notif.query_selector('a[href^="/"][data-testid="UserLink"] span[dir="auto"]')
                    username = await username_elem.inner_text() if username_elem else "Unknown"
                    
                    processed_items.add(tweet_id)
                    
                    notification_data = {
                        "type": "mention",
                        "username": username,
                        "text": tweet_text,
                        "summary": extract_summary(tweet_text),
                        "received": datetime.now(),
                        "priority": determine_priority(tweet_text, "mention"),
                        "matched_keywords": matched,
                        "tweet_id": tweet_id
                    }
                    
                    filepath = save_item_as_md(notification_data)
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] [Twitter Mention] Saved: {filepath}")
                    print(f"  From: @{username}")
                    print(f"  Matched: {', '.join(matched)}")
                
            except Exception:
                continue
                
    except Exception as e:
        print(f"[ERROR] Twitter notification check error: {e}")


async def run_monitoring():
    """Main monitoring loop for Twitter (X) with error recovery."""
    global error_count, consecutive_errors
    
    playwright = None
    browser = None
    reconnect_attempts = 0
    max_reconnect_attempts = 5
    
    while reconnect_attempts < max_reconnect_attempts:
        try:
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch_persistent_context(
                    user_data_dir=str(SESSION_PATH),
                    headless=False,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-dev-shm-usage"
                    ]
                )

                page = browser.pages[0]
                reconnect_attempts = 0  # Reset on successful connection

                print("[*] Navigating to Twitter (X)...")
                await page.goto("https://twitter.com")
                await page.wait_for_timeout(5000)

                print("[*] Please ensure you are logged in to Twitter (X)")
                print("[*] Session will be saved for future runs")
                print()

                # Main monitoring loop
                while True:
                    try:
                        # Check if page is still valid
                        if page.is_closed():
                            print("[WARN] Page closed, attempting reconnect...")
                            break

                        await monitor_twitter(page)
                        
                        # Reset consecutive errors on success
                        consecutive_errors = 0

                    except PlaywrightError as e:
                        error_count += 1
                        consecutive_errors += 1
                        log_error(COMPONENT_NAME, e, f"Monitoring error (#{error_count})")
                        
                        if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                            print(f"[ERROR] Too many consecutive errors. Breaking to reconnect.")
                            break
                    
                    except KeyboardInterrupt:
                        print("\n[*] Watcher stopped by user")
                        return
                    
                    except Exception as e:
                        log_error(COMPONENT_NAME, e, "Unexpected monitoring error")
                    
                    await page.wait_for_timeout(CHECK_INTERVAL * 1000)

        except PlaywrightError as e:
            error_count += 1
            reconnect_attempts += 1
            log_error(COMPONENT_NAME, e, f"Browser error (attempt {reconnect_attempts}/{max_reconnect_attempts})")
            
            if reconnect_attempts < max_reconnect_attempts:
                delay = BASE_DELAY * (2 ** reconnect_attempts)
                print(f"[RETRY] Reconnecting in {delay}s... (attempt {reconnect_attempts}/{max_reconnect_attempts})")
                await asyncio.sleep(delay)
            else:
                print(f"[ERROR] Failed to reconnect after {max_reconnect_attempts} attempts")
                write_error_file(COMPONENT_NAME, e, {
                    "reconnect_attempts": reconnect_attempts,
                    "error_count": error_count
                })
                break
                
        except Exception as e:
            error_count += 1
            reconnect_attempts += 1
            log_error(COMPONENT_NAME, e, f"Unexpected error (attempt {reconnect_attempts}/{max_reconnect_attempts})")
            
            if reconnect_attempts < max_reconnect_attempts:
                delay = BASE_DELAY * (2 ** reconnect_attempts)
                print(f"[RETRY] Retrying in {delay}s...")
                await asyncio.sleep(delay)
            else:
                write_error_file(COMPONENT_NAME, e, {
                    "reconnect_attempts": reconnect_attempts
                })
                break
    
    # Too many reconnect attempts
    if reconnect_attempts >= max_reconnect_attempts:
        plan_path = create_degradation_plan(
            COMPONENT_NAME,
            "Twitter (X) monitoring",
            "Manually check Twitter for business DMs and mentions, create entries in /Needs_Actions/"
        )
        print(f"[DEGRADED] Too many reconnection failures. Manual action plan created: {plan_path}")


def main():
    """Main entry point with error recovery."""
    print("=" * 60)
    print("Twitter (X) Watcher - Gold Tier (Error Recovery)")
    print("=" * 60)
    print(f"[*] Monitoring keywords: {', '.join(KEYWORDS)}")
    print(f"[*] Check interval: {CHECK_INTERVAL} seconds")
    print(f"[*] Max retries: {MAX_RETRIES} (exponential backoff {BASE_DELAY}-{MAX_DELAY}s)")
    print(f"[*] Saving to: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Session path: {SESSION_PATH}")
    print(f"[*] Error logs: /Logs/error_{COMPONENT_NAME}_[date].log")
    print()
    print("[*] Browser will open for Twitter (X) login")
    print("[*] Auto-reconnect on session timeout")
    print()

    try:
        asyncio.run(run_monitoring())
    except KeyboardInterrupt:
        print("\n[*] Watcher stopped by user")
    except Exception as e:
        log_error(COMPONENT_NAME, e, "Fatal error")
        write_error_file(COMPONENT_NAME, e, {
            "traceback": traceback.format_exc()
        })
        sys.exit(1)


if __name__ == "__main__":
    main()
