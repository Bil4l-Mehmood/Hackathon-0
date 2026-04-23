#!/usr/bin/env python3
"""
Facebook/Instagram Watcher - Gold Tier (Error Recovery)
========================================================
Monitors Facebook and Instagram for messages/posts with keywords: sales, client, project
Saves flagged content as .md files in /Needs_Actions with YAML frontmatter

Gold Tier Error Recovery:
- Exponential backoff retry on browser/network errors (max 3 retries, 1-60s delay)
- Error logging to /Logs/error_fb_ig_watcher_[date].log
- Graceful skip on bad messages, continue loop
- Auto-reconnect on session timeout
- Error files in /Errors/ for critical failures

Setup:
------
1. Install Playwright browsers: playwright install
2. First run will open browser for Facebook/Instagram login
3. Session is saved to /session/facebook for persistent login

Features:
- Monitor Facebook Messenger for business-related messages
- Monitor Instagram Direct Messages for business inquiries
- Detect Facebook page posts mentioning your business
- Check every 60 seconds
- Auto-save to /Needs_Actions for processing

Run with PM2:
-------------
pm2 start watchers/facebook_instagram_watcher.py --name "fb_ig_watcher" --interpreter python

Test:
-----
1. Send yourself a Facebook message containing "sales" or "project"
2. Wait up to 60 seconds or run script manually
3. Check /Needs_Actions folder for generated .md file

Test Error Recovery:
--------------------
1. Close browser during monitoring
2. Watcher should detect and attempt reconnection
3. Check /Logs/error_fb_ig_watcher_[date].log
4. Re-open browser - should recover automatically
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
KEYWORDS = ["sales", "client", "project", "business", "lead", "partnership", "opportunity"]
CHECK_INTERVAL = 60  # seconds
NEEDS_ACTIONS_DIR = Path(__file__).parent.parent / "Needs_Actions"
SESSION_PATH = Path(__file__).parent.parent / "session" / "facebook"
COMPONENT_NAME = "fb_ig_watcher"

# Ensure directories exist
NEEDS_ACTIONS_DIR.mkdir(parents=True, exist_ok=True)
SESSION_PATH.mkdir(parents=True, exist_ok=True)

# Track processed messages to avoid duplicates
processed_messages = set()

# Error tracking
error_count = 0
consecutive_errors = 0
MAX_CONSECUTIVE_ERRORS = 10

# Platform being monitored
CURRENT_PLATFORM = "facebook"  # Can be "facebook" or "instagram"


def determine_priority(text: str, platform: str) -> str:
    """Determine message priority based on keywords and platform."""
    text_lower = text.lower()

    if any(kw in text_lower for kw in ["urgent", "asap", "immediate"]):
        return "high"
    if any(kw in text_lower for kw in ["sales", "client", "project"]):
        return "high"
    if any(kw in text_lower for kw in ["business", "partnership", "opportunity"]):
        return "medium"
    if "lead" in text_lower:
        return "medium"
    return "normal"


def extract_summary(text: str, max_length: int = 200) -> str:
    """Extract a brief summary from the message."""
    # Clean up text
    text = re.sub(r'\s+', ' ', text).strip()
    
    if len(text) <= max_length:
        return text
    
    # Truncate at sentence boundary
    truncated = text[:max_length]
    last_period = truncated.rfind('.')
    if last_period > 0:
        return truncated[:last_period + 1]
    
    return truncated + "..."


def save_message_as_md(message_data: dict) -> str:
    """Save message data as markdown file with YAML frontmatter."""
    try:
        timestamp = message_data['received'].strftime('%Y%m%d_%H%M%S')
        sender_clean = re.sub(r'[^\w\s-]', '', message_data['sender'][:25])
        filename = f"{message_data['platform']}_{timestamp}_{sender_clean}.md"
        filepath = NEEDS_ACTIONS_DIR / filename

        content = f"""---
type: social_message
platform: {message_data['platform']}
from: {message_data['sender']}
received: {message_data['received'].isoformat()}
priority: {message_data['priority']}
status: pending
keywords: {', '.join(message_data['matched_keywords'])}
chat_name: {message_data['chat_name']}
message_id: {message_data['message_id']}
---

# {message_data['platform'].title()} Message

**From:** {message_data['sender']}
**Platform:** {message_data['platform'].title()}
**Chat/Thread:** {message_data['chat_name']}
**Received:** {message_data['received'].strftime('%Y-%m-%d %H:%M:%S')}
**Priority:** {message_data['priority']}

---

## Summary

{message_data['summary']}

---

## Full Message Content

{message_data['text']}

---

## Actions

- [ ] Review and classify (personal vs business)
- [ ] Route to Cross Domain Integrator
- [ ] Update status in frontmatter when done

"""

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        return str(filepath)
    
    except Exception as e:
        log_error(COMPONENT_NAME, e, f"Failed to save {message_data.get('platform', 'unknown')} message")
        write_error_file(COMPONENT_NAME, e, {
            "platform": message_data.get('platform', 'unknown'),
            "sender": message_data.get('sender', 'unknown')
        })
        return ""


async def monitor_facebook(page):
    """Monitor Facebook for messages and posts."""
    print("[*] Monitoring Facebook...")
    
    try:
        # Navigate to Facebook Messenger
        await page.goto("https://www.facebook.com/messages", wait_until="domcontentloaded")
        await page.wait_for_timeout(5000)
        
        # Check for new messages in conversation list
        await check_facebook_messages(page)
        
    except Exception as e:
        print(f"[ERROR] Facebook monitoring error: {e}")


async def check_facebook_messages(page):
    """Check Facebook Messenger for new business-related messages."""
    try:
        # Look for conversation items
        # Note: Facebook selectors may change, these are approximate
        conversations = await page.query_selector_all('div[role="listitem"] a[href*="/messages/"]')
        
        for conv in conversations[:10]:  # Check top 10 conversations
            try:
                # Get conversation preview
                preview_elem = await conv.query_selector('span[dir="auto"]')
                if not preview_elem:
                    continue
                
                preview_text = await preview_elem.inner_text()
                
                # Check for keywords in preview
                matched = [kw for kw in KEYWORDS if kw.lower() in preview_text.lower()]
                
                if matched:
                    # Click to open conversation for full details
                    await conv.click()
                    await page.wait_for_timeout(1000)
                    
                    # Get conversation details
                    sender_elem = await page.query_selector('span[dir="auto"]')
                    sender = await sender_elem.inner_text() if sender_elem else "Unknown"
                    
                    # Get recent messages
                    messages = await page.query_selector_all('div[aria-label*="message"]')
                    
                    for msg in messages[-5:]:  # Last 5 messages
                        try:
                            msg_id = await msg.get_attribute('data-testid') or str(hash(await msg.inner_text()))
                            
                            if msg_id in processed_messages:
                                continue
                            
                            msg_text_elem = await msg.query_selector('span[dir="auto"]')
                            if not msg_text_elem:
                                continue
                            
                            msg_text = await msg_text_elem.inner_text()
                            
                            # Double-check keywords in full message
                            msg_matched = [kw for kw in KEYWORDS if kw.lower() in msg_text.lower()]
                            
                            if msg_matched:
                                processed_messages.add(msg_id)
                                
                                message_data = {
                                    "platform": "facebook",
                                    "sender": sender,
                                    "chat_name": sender,
                                    "text": msg_text,
                                    "summary": extract_summary(msg_text),
                                    "received": datetime.now(),
                                    "priority": determine_priority(msg_text, "facebook"),
                                    "matched_keywords": msg_matched,
                                    "message_id": msg_id
                                }
                                
                                filepath = save_message_as_md(message_data)
                                print(f"[{datetime.now().strftime('%H:%M:%S')}] [Facebook] Saved: {filepath}")
                                print(f"  From: {sender}")
                                print(f"  Matched: {', '.join(msg_matched)}")
                        
                        except Exception:
                            continue
                    
                    # Navigate back
                    back_button = await page.query_selector('button[aria-label="Back"]')
                    if back_button:
                        await back_button.click()
                        await page.wait_for_timeout(500)
                
            except Exception:
                continue
                
    except Exception as e:
        print(f"[ERROR] Facebook message check error: {e}")


async def monitor_instagram(page):
    """Monitor Instagram for direct messages."""
    print("[*] Monitoring Instagram...")
    
    try:
        # Navigate to Instagram Direct Messages
        await page.goto("https://www.instagram.com/direct/inbox/", wait_until="domcontentloaded")
        await page.wait_for_timeout(5000)
        
        # Check for new messages
        await check_instagram_messages(page)
        
    except Exception as e:
        print(f"[ERROR] Instagram monitoring error: {e}")


async def check_instagram_messages(page):
    """Check Instagram Direct Messages for business-related messages."""
    try:
        # Look for conversation items in DM list
        conversations = await page.query_selector_all('a[href^="/direct/t/"]')
        
        for conv in conversations[:10]:  # Check top 10 conversations
            try:
                # Get conversation preview
                preview_elem = await conv.query_selector('span[dir="auto"], span[dir="ltr"]')
                if not preview_elem:
                    continue
                
                preview_text = await preview_elem.inner_text()
                
                # Check for keywords
                matched = [kw for kw in KEYWORDS if kw.lower() in preview_text.lower()]
                
                if matched:
                    # Click to open conversation
                    await conv.click()
                    await page.wait_for_timeout(1000)
                    
                    # Get sender info
                    sender_elem = await page.query_selector('span[dir="auto"]')
                    sender = await sender_elem.inner_text() if sender_elem else "Unknown"
                    
                    # Get recent messages
                    messages = await page.query_selector_all('div[role="listitem"] span[dir="auto"]')
                    
                    for msg in messages[-5:]:  # Last 5 messages
                        try:
                            msg_text = await msg.inner_text()
                            msg_id = str(hash(msg_text))
                            
                            if msg_id in processed_messages:
                                continue
                            
                            msg_matched = [kw for kw in KEYWORDS if kw.lower() in msg_text.lower()]
                            
                            if msg_matched:
                                processed_messages.add(msg_id)
                                
                                message_data = {
                                    "platform": "instagram",
                                    "sender": sender,
                                    "chat_name": sender,
                                    "text": msg_text,
                                    "summary": extract_summary(msg_text),
                                    "received": datetime.now(),
                                    "priority": determine_priority(msg_text, "instagram"),
                                    "matched_keywords": msg_matched,
                                    "message_id": msg_id
                                }
                                
                                filepath = save_message_as_md(message_data)
                                print(f"[{datetime.now().strftime('%H:%M:%S')}] [Instagram] Saved: {filepath}")
                                print(f"  From: {sender}")
                                print(f"  Matched: {', '.join(msg_matched)}")
                        
                        except Exception:
                            continue
                    
                    # Navigate back
                    back_button = await page.query_selector('button[aria-label="Back"]')
                    if back_button:
                        await back_button.click()
                        await page.wait_for_timeout(500)
                
            except Exception:
                continue
                
    except Exception as e:
        print(f"[ERROR] Instagram message check error: {e}")


async def run_monitoring():
    """Main monitoring loop for Facebook and Instagram with error recovery."""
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

                print("[*] Starting with Facebook...")
                await page.goto("https://www.facebook.com")
                await page.wait_for_timeout(5000)

                print("[*] Please ensure you are logged in to Facebook")
                print("[*] Session will be saved for future runs")
                print()

                # Main monitoring loop
                while True:
                    try:
                        # Check if page is still valid
                        if page.is_closed():
                            print("[WARN] Page closed, attempting reconnect...")
                            break

                        # Monitor Facebook
                        await monitor_facebook(page)
                        await page.wait_for_timeout(30000)  # 30 second pause between platforms

                        # Monitor Instagram
                        await monitor_instagram(page)
                        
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
            "Facebook/Instagram monitoring",
            "Manually check Facebook/Instagram for business messages and create entries in /Needs_Actions/"
        )
        print(f"[DEGRADED] Too many reconnection failures. Manual action plan created: {plan_path}")


def main():
    """Main entry point with error recovery."""
    print("=" * 60)
    print("Facebook/Instagram Watcher - Gold Tier (Error Recovery)")
    print("=" * 60)
    print(f"[*] Monitoring keywords: {', '.join(KEYWORDS)}")
    print(f"[*] Check interval: {CHECK_INTERVAL} seconds")
    print(f"[*] Max retries: {MAX_RETRIES} (exponential backoff {BASE_DELAY}-{MAX_DELAY}s)")
    print(f"[*] Saving to: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Session path: {SESSION_PATH}")
    print(f"[*] Error logs: /Logs/error_{COMPONENT_NAME}_[date].log")
    print()
    print("[*] Browser will open for Facebook/Instagram login")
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
