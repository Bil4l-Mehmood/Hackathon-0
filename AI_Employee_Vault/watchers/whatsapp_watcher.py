#!/usr/bin/env python3
"""
WhatsApp Watcher - Silver Tier (Gold Error Recovery)
=====================================================
Monitors WhatsApp Web for unread messages with keywords: urgent, invoice, payment, sales
Saves flagged messages as .md files in /Needs_Actions with YAML frontmatter

Gold Tier Error Recovery:
- Exponential backoff retry on browser/network errors (max 3 retries, 1-60s delay)
- Error logging to /Logs/error_whatsapp_watcher_[date].log
- Graceful skip on bad messages, continue loop
- Auto-reconnect on session timeout
- Error files in /Errors/ for critical failures

Setup:
------
1. Install Playwright browsers: playwright install
2. First run will open browser for WhatsApp Web login
3. Session is saved to /session/whatsapp for persistent login

Run with PM2:
-------------
pm2 start watchers/whatsapp_watcher.py --name "whatsapp_watcher" --interpreter python

Test:
-----
1. Have someone send you a WhatsApp message containing "urgent" or "invoice"
2. Wait up to 30 seconds or run script manually
3. Check /Needs_Actions folder for generated .md file

Test Error Recovery:
--------------------
1. Close browser during monitoring
2. Watcher should detect and attempt reconnection
3. Check /Logs/error_whatsapp_watcher_[date].log
4. Re-open browser - should recover automatically
"""

import os
import sys
import time
import asyncio
import traceback
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright, Playwright, Browser, Page
from playwright.async_api import Error as PlaywrightError

# Add utils to path
sys.path.insert(0, str(Path(__file__).parent.parent / "utils"))
from error_recovery import (
    log_error,
    write_error_file,
    create_degradation_plan,
    retry_with_backoff,
    graceful_skip,
    safe_execute,
    MAX_RETRIES,
    BASE_DELAY,
    MAX_DELAY
)

# Configuration
KEYWORDS = ["urgent", "invoice", "payment", "sales"]
CHECK_INTERVAL = 30  # seconds
NEEDS_ACTIONS_DIR = Path(__file__).parent.parent / "Needs_Actions"
SESSION_PATH = Path(__file__).parent.parent / "session" / "whatsapp"
COMPONENT_NAME = "whatsapp_watcher"

# Ensure directories exist
NEEDS_ACTIONS_DIR.mkdir(parents=True, exist_ok=True)
SESSION_PATH.mkdir(parents=True, exist_ok=True)

# Track processed messages to avoid duplicates
processed_messages = set()

# Error tracking
error_count = 0
consecutive_errors = 0
MAX_CONSECUTIVE_ERRORS = 10


def determine_priority(text: str) -> str:
    """Determine message priority based on keywords."""
    try:
        text_lower = text.lower()

        if "urgent" in text_lower:
            return "high"
        if any(kw in text_lower for kw in ["invoice", "payment"]):
            return "high"
        if "sales" in text_lower:
            return "medium"
        return "normal"
    except Exception:
        return "normal"


def save_message_as_md(message_data: dict) -> str:
    """Save message data as markdown file with YAML frontmatter."""
    try:
        filename = f"whatsapp_{message_data['received'].strftime('%Y%m%d_%H%M%S')}_{message_data['sender'][:20]}.md"
        filename = "".join(c if c.isalnum() or c in "._- " else "_" for c in filename)
        filepath = NEEDS_ACTIONS_DIR / filename

        content = f"""---
type: whatsapp_message
from: {message_data['sender']}
subject: Message from {message_data['sender']}
received: {message_data['received'].isoformat()}
priority: {message_data['priority']}
status: pending
keywords: {', '.join(message_data['matched_keywords'])}
chat_name: {message_data['chat_name']}
---

# WhatsApp Message

**From:** {message_data['sender']}
**Chat:** {message_data['chat_name']}
**Received:** {message_data['received'].strftime('%Y-%m-%d %H:%M:%S')}
**Priority:** {message_data['priority']}

---

## Message Content

{message_data['text']}

---

## Actions

- [ ] Review and respond
- [ ] Update status in frontmatter when done

"""

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        return str(filepath)
    
    except Exception as e:
        log_error(COMPONENT_NAME, e, f"Failed to save message from {message_data.get('sender', 'unknown')}")
        write_error_file(COMPONENT_NAME, e, {
            "sender": message_data.get('sender', 'unknown'),
            "chat_name": message_data.get('chat_name', 'unknown')
        })
        return ""


async def check_messages(page: Page):
    """Check for new important messages with error handling."""
    global error_count, consecutive_errors, processed_messages
    
    try:
        # Look for unread message indicators
        # WhatsApp Web structure may change, these selectors are approximate
        unread_chats = await page.query_selector_all('div[role="listitem"] span[dir="auto"]')

        processed = 0
        saved = 0

        for chat in unread_chats:
            try:
                chat_name_elem = await chat.query_selector('span[dir="auto"]')
                if not chat_name_elem:
                    continue

                chat_name = await chat_name_elem.inner_text()

                # Check if this chat has unread messages
                unread_badge = await chat.query_selector('span[aria-label*="unread"]')
                if not unread_badge:
                    continue

                # Click on chat to view messages
                await chat.click()
                await page.wait_for_timeout(1000)

                # Get recent messages
                messages = await page.query_selector_all('div[data-testid="message-in"]')

                for msg in messages[-5:]:  # Check last 5 messages
                    try:
                        msg_id = await msg.get_attribute('data-id')
                        if msg_id in processed_messages:
                            continue

                        # Get message text
                        text_elem = await msg.query_selector('span[data-testid="message-in"] span[dir="auto"]')
                        if not text_elem:
                            continue

                        text = await text_elem.inner_text()

                        # Check for keywords
                        matched = [kw for kw in KEYWORDS if kw.lower() in text.lower()]

                        if matched:
                            processed_messages.add(msg_id)

                            message_data = {
                                "sender": chat_name,
                                "chat_name": chat_name,
                                "text": text,
                                "received": datetime.now(),
                                "priority": determine_priority(text),
                                "matched_keywords": matched
                            }

                            filepath = save_message_as_md(message_data)
                            if filepath:
                                saved += 1
                                print(f"[{datetime.now().strftime('%H:%M:%S')}] Saved: {filepath}")
                                print(f"  From: {chat_name}")
                                print(f"  Matched: {', '.join(matched)}")

                    except PlaywrightError as e:
                        graceful_skip(e, COMPONENT_NAME, "message extraction")
                        continue
                    except Exception as e:
                        graceful_skip(e, COMPONENT_NAME, "message processing")
                        continue

                # Navigate back to chat list (click back button if on mobile view)
                back_button = await page.query_selector('button[aria-label="Back"]')
                if back_button:
                    await back_button.click()
                    await page.wait_for_timeout(500)

                processed += 1

            except PlaywrightError as e:
                graceful_skip(e, COMPONENT_NAME, "chat processing")
                continue
            except Exception as e:
                graceful_skip(e, COMPONENT_NAME, "chat iteration")
                continue

        # Reset consecutive errors on success
        consecutive_errors = 0
        
        if processed > 0:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Processed {processed} chats, saved {saved}")
        
        return True

    except PlaywrightError as e:
        log_error(COMPONENT_NAME, e, "Playwright error in check_messages")
        consecutive_errors += 1
        return False
    except Exception as e:
        log_error(COMPONENT_NAME, e, "Unexpected error in check_messages")
        consecutive_errors += 1
        return False


async def monitor_whatsapp():
    """Monitor WhatsApp Web with error recovery."""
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
                        "--no-sandbox"
                    ]
                )

                page = browser.pages[0]
                reconnect_attempts = 0  # Reset on successful connection

                print("[*] Navigating to WhatsApp Web...")
                await page.goto("https://web.whatsapp.com")
                await page.wait_for_timeout(5000)

                print("[*] Please ensure you are logged in to WhatsApp Web")
                print("[*] Session will be saved for future runs")
                print()

                # Main monitoring loop
                while True:
                    try:
                        # Check if page is still valid
                        if page.is_closed():
                            print("[WARN] Page closed, attempting reconnect...")
                            break

                        await check_messages(page)
                        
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
            "WhatsApp Web monitoring",
            "Manually check WhatsApp for urgent messages and create entries in /Needs_Actions/"
        )
        print(f"[DEGRADED] Too many reconnection failures. Manual action plan created: {plan_path}")


def main():
    """Main entry point with error recovery."""
    print("=" * 60)
    print("WhatsApp Watcher - Silver Tier (Gold Error Recovery)")
    print("=" * 60)
    print(f"[*] Monitoring keywords: {', '.join(KEYWORDS)}")
    print(f"[*] Check interval: {CHECK_INTERVAL} seconds")
    print(f"[*] Max retries: {MAX_RETRIES} (exponential backoff {BASE_DELAY}-{MAX_DELAY}s)")
    print(f"[*] Saving to: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Session path: {SESSION_PATH}")
    print(f"[*] Error logs: /Logs/error_{COMPONENT_NAME}_[date].log")
    print()
    print("[*] Browser will open for WhatsApp Web login")
    print("[*] Auto-reconnect on session timeout")
    print()

    try:
        asyncio.run(monitor_whatsapp())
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
