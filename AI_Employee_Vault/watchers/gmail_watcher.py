#!/usr/bin/env python3
"""
Gmail Watcher - Silver Tier (Gold Error Recovery)
==================================================
Monitors Gmail for unread important emails with keywords: urgent, invoice, payment, sales
Saves flagged emails as .md files in /Needs_Actions with YAML frontmatter

Gold Tier Error Recovery:
- Exponential backoff retry on API errors (max 3 retries, 1-60s delay)
- Error logging to /Logs/error_gmail_watcher_[date].log
- Graceful skip on bad messages, continue loop
- Error files in /Errors/ for critical failures

Setup:
------
1. Enable Gmail API: https://console.cloud.google.com/apis/library/gmail.googleapis.com
2. Download credentials.json to project root
3. First run will open browser for OAuth authorization
4. token.json will be auto-generated for future runs

Run with PM2:
-------------
pm2 start watchers/gmail_watcher.py --name "gmail_watcher" --interpreter python

Test:
-----
1. Send yourself an email with subject containing "urgent" or "invoice"
2. Mark it as unread in Gmail
3. Wait up to 120 seconds or run script manually
4. Check /Needs_Actions folder for generated .md file

Test Error Recovery:
--------------------
1. Disconnect network
2. Run watcher - should retry 3 times with backoff
3. Check /Logs/error_gmail_watcher_[date].log
4. Reconnect network - should recover automatically
"""

import os
import sys
import time
import base64
import traceback
from datetime import datetime
from pathlib import Path
from email.utils import parsedate_to_datetime

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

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
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
KEYWORDS = ["urgent", "invoice", "payment", "sales"]
CHECK_INTERVAL = 120  # seconds
NEEDS_ACTIONS_DIR = Path(__file__).parent.parent / "Needs_Actions"
CREDENTIALS_FILE = Path(__file__).parent.parent.parent / "credentials.json"
TOKEN_FILE = Path(__file__).parent / "token.json"
COMPONENT_NAME = "gmail_watcher"

# Ensure directories exist
NEEDS_ACTIONS_DIR.mkdir(parents=True, exist_ok=True)

# Error tracking
error_count = 0
consecutive_errors = 0
MAX_CONSECUTIVE_ERRORS = 10


def get_gmail_service():
    """Authenticate and return Gmail API service with error handling."""
    try:
        creds = None
        if TOKEN_FILE.exists():
            creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                except Exception as e:
                    log_error(COMPONENT_NAME, e, "Token refresh failed")
                    raise
            
            if not CREDENTIALS_FILE.exists():
                error_msg = (
                    f"credentials.json not found at {CREDENTIALS_FILE}\n"
                    "Please download from Google Cloud Console and place in project root."
                )
                log_error(COMPONENT_NAME, FileNotFoundError(error_msg))
                write_error_file(COMPONENT_NAME, FileNotFoundError(error_msg), {
                    "credentials_path": str(CREDENTIALS_FILE)
                })
                raise FileNotFoundError(error_msg)
            
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)

            with open(TOKEN_FILE, "w") as token:
                token.write(creds.to_json())

        return build("gmail", "v1", credentials=creds)
    
    except Exception as e:
        log_error(COMPONENT_NAME, e, "Gmail service initialization failed")
        raise


def decode_message_part(part):
    """Decode message part body with error handling."""
    try:
        if part.get("body", {}).get("data"):
            return base64.urlsafe_b64decode(part["body"]["data"]).decode("utf-8", errors="replace")
        return ""
    except Exception as e:
        graceful_skip(e, COMPONENT_NAME, "message part decode")
        return ""


def get_message_body(message):
    """Extract plain text body from Gmail message with error handling."""
    try:
        parts = message.get("payload", {}).get("parts", [])

        # Try to find plain text part
        for part in parts:
            if part.get("mimeType") == "text/plain":
                return decode_message_part(part)

        # Fallback to HTML if no plain text
        for part in parts:
            if part.get("mimeType") == "text/html":
                return decode_message_part(part)

        # If no parts, try direct body
        return decode_message_part(message.get("payload", {}))
    
    except Exception as e:
        graceful_skip(e, COMPONENT_NAME, "message body extraction")
        return "[Error extracting message body]"


def determine_priority(subject: str, snippet: str) -> str:
    """Determine email priority based on keywords."""
    try:
        subject_lower = subject.lower()
        snippet_lower = snippet.lower()

        if "urgent" in subject_lower or "urgent" in snippet_lower:
            return "high"
        if any(kw in subject_lower for kw in ["invoice", "payment"]):
            return "high"
        if "sales" in subject_lower or "sales" in snippet_lower:
            return "medium"
        return "normal"
    except Exception:
        return "normal"


def save_email_as_md(email_data: dict) -> str:
    """Save email data as markdown file with YAML frontmatter."""
    try:
        filename = f"gmail_{email_data['received'].strftime('%Y%m%d_%H%M%S')}_{email_data['subject'][:30]}.md"
        # Clean filename
        filename = "".join(c if c.isalnum() or c in "._- " else "_" for c in filename)
        filepath = NEEDS_ACTIONS_DIR / filename

        content = f"""---
type: email
from: {email_data['from']}
subject: {email_data['subject']}
received: {email_data['received'].isoformat()}
priority: {email_data['priority']}
status: pending
keywords: {', '.join(email_data['matched_keywords'])}
message_id: {email_data['message_id']}
---

# Email: {email_data['subject']}

**From:** {email_data['from']}
**Received:** {email_data['received'].strftime('%Y-%m-%d %H:%M:%S')}
**Priority:** {email_data['priority']}

---

## Message

{email_data['body']}

---

## Actions

- [ ] Review and respond
- [ ] Update status in frontmatter when done

"""

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        return str(filepath)
    
    except Exception as e:
        log_error(COMPONENT_NAME, e, f"Failed to save email: {email_data.get('subject', 'unknown')}")
        write_error_file(COMPONENT_NAME, e, {
            "email_subject": email_data.get('subject', 'unknown'),
            "email_from": email_data.get('from', 'unknown')
        })
        return ""


@retry_with_backoff(max_retries=MAX_RETRIES, base_delay=BASE_DELAY, max_delay=MAX_DELAY, 
                    exceptions=(HttpError, ConnectionError, TimeoutError))
def check_emails_with_retry(service):
    """Check for new important unread emails with retry logic."""
    global error_count, consecutive_errors
    
    try:
        # Search for unread messages
        results = service.users().messages().list(
            userId="me",
            q="is:unread",
            maxResults=50
        ).execute()

        messages = results.get("messages", [])
        processed = 0
        saved = 0

        for message in messages:
            try:
                msg = service.users().messages().get(
                    userId="me",
                    id=message["id"],
                    format="full"
                ).execute()

                headers = msg["payload"]["headers"]
                subject = next((h["value"] for h in headers if h["name"] == "Subject"), "No Subject")
                from_addr = next((h["value"] for h in headers if h["name"] == "From"), "Unknown")
                date_str = next((h["value"] for h in headers if h["name"] == "Date"), "")

                try:
                    received = parsedate_to_datetime(date_str)
                except Exception:
                    received = datetime.now()

                snippet = msg.get("snippet", "")

                # Check for keywords
                matched = [kw for kw in KEYWORDS if kw.lower() in subject.lower() or kw.lower() in snippet.lower()]

                if matched:
                    email_data = {
                        "from": from_addr,
                        "subject": subject,
                        "received": received,
                        "priority": determine_priority(subject, snippet),
                        "matched_keywords": matched,
                        "message_id": msg["id"],
                        "body": get_message_body(msg)
                    }

                    filepath = save_email_as_md(email_data)
                    if filepath:
                        saved += 1
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] Saved: {filepath}")
                        print(f"  Matched keywords: {', '.join(matched)}")
                
                processed += 1
                
            except Exception as e:
                # Gracefully skip bad messages, continue processing
                graceful_skip(e, COMPONENT_NAME, f"message {message.get('id', 'unknown')}")
                continue

        # Reset consecutive errors on success
        consecutive_errors = 0
        
        if processed > 0:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Processed {processed} messages, saved {saved}")
        
        return True
    
    except (HttpError, ConnectionError, TimeoutError) as e:
        # These will be retried by the decorator
        raise
    except Exception as e:
        log_error(COMPONENT_NAME, e, "Unexpected error in check_emails")
        consecutive_errors += 1
        return False


def check_emails(service):
    """Wrapper for check_emails_with_retry with error recovery."""
    global error_count, consecutive_errors
    
    try:
        return check_emails_with_retry(service)
    except Exception as e:
        error_count += 1
        consecutive_errors += 1
        
        log_error(COMPONENT_NAME, e, f"Check failed (error #{error_count})")
        
        # Write error file for critical failures
        if consecutive_errors >= 3:
            write_error_file(COMPONENT_NAME, e, {
                "error_count": error_count,
                "consecutive_errors": consecutive_errors
            })
        
        # Create degradation plan if too many consecutive errors
        if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            plan_path = create_degradation_plan(
                COMPONENT_NAME,
                "Gmail API monitoring",
                "Manually check Gmail for urgent messages and create entries in /Needs_Actions/"
            )
            print(f"[DEGRADED] Too many errors. Manual action plan created: {plan_path}")
        
        return False


def main():
    """Main loop for Gmail watcher with error recovery."""
    global consecutive_errors
    
    print("=" * 60)
    print("Gmail Watcher - Silver Tier (Gold Error Recovery)")
    print("=" * 60)
    print(f"[*] Monitoring keywords: {', '.join(KEYWORDS)}")
    print(f"[*] Check interval: {CHECK_INTERVAL} seconds")
    print(f"[*] Max retries: {MAX_RETRIES} (exponential backoff {BASE_DELAY}-{MAX_DELAY}s)")
    print(f"[*] Saving to: {NEEDS_ACTIONS_DIR}")
    print(f"[*] Error logs: /Logs/error_{COMPONENT_NAME}_[date].log")
    print()

    service = None
    auth_retries = 0
    
    # Try to authenticate with retries
    while auth_retries < MAX_RETRIES:
        try:
            service = get_gmail_service()
            print("[*] Successfully authenticated with Gmail API")
            break
        except Exception as e:
            auth_retries += 1
            if auth_retries < MAX_RETRIES:
                delay = BASE_DELAY * (2 ** auth_retries)
                print(f"[RETRY] Authentication attempt {auth_retries}/{MAX_RETRIES} failed")
                print(f"       Retrying in {delay}s...")
                time.sleep(delay)
            else:
                print(f"[ERROR] Authentication failed after {MAX_RETRIES} attempts")
                write_error_file(COMPONENT_NAME, e, {
                    "auth_retries": auth_retries
                })
                return

    if not service:
        return

    print()
    print("[*] Starting monitoring loop with error recovery...")
    print()

    while True:
        try:
            check_emails(service)
            
            # Reset consecutive errors after successful check
            if consecutive_errors > 0:
                consecutive_errors = 0
                
        except KeyboardInterrupt:
            print("\n[*] Watcher stopped by user")
            break
        except Exception as e:
            # Catch-all for unexpected errors
            log_error(COMPONENT_NAME, e, "Main loop error")
            consecutive_errors += 1
        
        # Check if we should exit due to too many errors
        if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            print(f"[ERROR] Too many consecutive errors ({consecutive_errors}). Exiting.")
            print("        Please check logs and restart manually.")
            break
        
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Final catch-all
        log_error(COMPONENT_NAME, e, "Fatal error")
        write_error_file(COMPONENT_NAME, e, {
            "traceback": traceback.format_exc()
        })
        sys.exit(1)
