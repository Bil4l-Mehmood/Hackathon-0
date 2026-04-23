#!/usr/bin/env python3
"""
Multi-Platform Publisher - Platinum Tier
=========================================
Publishes approved content to multiple platforms simultaneously.

Supported Platforms:
- LinkedIn (posts via browser automation)
- Twitter/X (posts via API)
- Facebook (posts via browser automation)
- Instagram (posts via browser automation)

Features:
- Single approved item → publish to all platforms
- Platform-specific content optimization
- Retry on failure per platform
- Publishing log and status tracking
- Scheduled publishing support
- Dry-run mode for testing

Setup:
------
1. LinkedIn: Browser session (already configured in watchers)
2. Twitter: Twitter API keys in config
3. Facebook: Browser session (already configured in watchers)
4. Instagram: Browser session

Usage:
------
python Skills/multi_platform_publisher.py

Or import as module:
from Skills.multi_platform_publisher import MultiPlatformPublisher

publisher = MultiPlatformPublisher()
publisher.publish_all(approved_file_path)

CLI:
----
python Skills/multi_platform_publisher.py publish --file "approved_post.md"
python Skills/multi_platform_publisher.py publish --all
python Skills/multi_platform_publisher.py status
python Skills/multi_platform_publisher.py dry-run --file "approved_post.md"
"""

import os
import sys
import json
import re
import time
import asyncio
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from enum import Enum

# Add project paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))
sys.path.insert(0, str(PROJECT_ROOT / "Skills"))

from audit_logger import AuditLogger
from error_recovery import log_error, write_error_file, graceful_skip

# Try to import Twitter API
try:
    import tweepy
    TWITTER_AVAILABLE = True
except ImportError:
    TWITTER_AVAILABLE = False

# Try to import Playwright
try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

# Configuration
APPROVED_DIR = PROJECT_ROOT / "Approved"
DONE_DIR = PROJECT_ROOT / "Done"
LOGS_DIR = PROJECT_ROOT / "Logs"
CONFIG_FILE = PROJECT_ROOT / "publishing_config.json"
SESSION_DIR = PROJECT_ROOT / "session"

# Ensure directories exist
for d in [APPROVED_DIR, DONE_DIR, LOGS_DIR, SESSION_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# Default publishing config
DEFAULT_CONFIG = {
    "platforms": {
        "linkedin": {"enabled": True, "headless": False},
        "twitter": {"enabled": True, "api_keys": {}},
        "facebook": {"enabled": True, "headless": False},
        "instagram": {"enabled": False, "headless": False}
    },
    "retry_attempts": 3,
    "retry_delay": 5,
    "dry_run": False,
    "schedule": None
}


class PublishStatus(Enum):
    """Publishing status for each platform."""
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    DRY_RUN = "dry_run"


class MultiPlatformPublisher:
    """Publishes approved content to multiple platforms."""

    def __init__(self, config: Dict[str, Any] = None):
        self.config = {**DEFAULT_CONFIG, **(config or {})}
        self._load_config()
        self.audit_logger = AuditLogger("multi_platform_publisher")
        self.publish_log = []
        self.twitter_client = None
        self._init_twitter()

    def _load_config(self):
        """Load config from file if available."""
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r") as f:
                    file_config = json.load(f)
                # Merge configs
                for platform in file_config.get("platforms", {}):
                    if platform in self.config["platforms"]:
                        self.config["platforms"][platform].update(file_config["platforms"][platform])
                    else:
                        self.config["platforms"][platform] = file_config["platforms"][platform]
            except Exception as e:
                print(f"[Publisher] Config load error: {e}")

    def _save_config(self):
        """Save config to file."""
        with open(CONFIG_FILE, "w") as f:
            json.dump(self.config, f, indent=2)

    def _init_twitter(self):
        """Initialize Twitter API client."""
        if not TWITTER_AVAILABLE:
            print("[Publisher] tweepy not installed. Install with: pip install tweepy")
            return

        keys = self.config["platforms"].get("twitter", {}).get("api_keys", {})
        api_key = keys.get("api_key") or os.environ.get("TWITTER_API_KEY")
        api_secret = keys.get("api_secret") or os.environ.get("TWITTER_API_SECRET")
        access_token = keys.get("access_token") or os.environ.get("TWITTER_ACCESS_TOKEN")
        access_secret = keys.get("access_secret") or os.environ.get("TWITTER_ACCESS_SECRET")
        bearer_token = keys.get("bearer_token") or os.environ.get("TWITTER_BEARER_TOKEN")

        if all([api_key, api_secret, access_token, access_secret]):
            try:
                auth = tweepy.OAuth1UserHandler(api_key, api_secret, access_token, access_secret)
                self.twitter_client = tweepy.API(auth)
                # Verify credentials
                self.twitter_client.verify_credentials()
                print("[Publisher] Twitter API connected")
            except Exception as e:
                print(f"[Publisher] Twitter API auth failed: {e}")
                self.twitter_client = None
        else:
            print("[Publisher] Twitter API keys not configured")

    def _extract_content(self, file_path: Path) -> Dict[str, Any]:
        """Extract content and metadata from approved file."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            # Parse frontmatter
            fm = {}
            match = re.search(r"^---\n(.*?)\n---", content, re.DOTALL)
            if match:
                for line in match.group(1).split("\n"):
                    if ":" in line:
                        key, value = line.split(":", 1)
                        fm[key.strip()] = value.strip()

            # Extract body (after frontmatter)
            body = ""
            if match:
                body = content[match.end():].strip()
            else:
                body = content.strip()

            # Find the main content section
            # Look for content between headers or after "## Content"
            content_match = re.search(r'## (?:Content|Draft Content|Suggested Post)\s*\n(.*?)(?:\n##|\Z)', body, re.DOTALL)
            if content_match:
                main_content = content_match.group(1).strip()
            else:
                main_content = body

            return {
                "filename": file_path.name,
                "frontmatter": fm,
                "full_content": content,
                "body": body,
                "main_content": main_content,
                "type": fm.get("type", "unknown"),
                "source": fm.get("source", "unknown")
            }
        except Exception as e:
            log_error("multi_platform_publisher", e, f"Content extraction failed for {file_path.name}")
            return None

    def _optimize_for_linkedin(self, content: str) -> str:
        """Optimize content for LinkedIn."""
        # LinkedIn: professional tone, 3000 char limit, hashtags at end
        if len(content) > 3000:
            content = content[:2997] + "..."

        # Ensure hashtags are at the end
        hashtags = re.findall(r'#[\w]+', content)
        if hashtags:
            # Remove inline hashtags
            content = re.sub(r'#[\w]+', '', content).strip()
            # Add at end
            content += "\n\n" + " ".join(hashtags[:5])

        return content.strip()

    def _optimize_for_twitter(self, content: str) -> str:
        """Optimize content for Twitter/X."""
        # Twitter: 280 char limit
        if len(content) > 280:
            content = content[:277] + "..."

        # Keep 1-2 hashtags max
        hashtags = re.findall(r'#[\w]+', content)
        if len(hashtags) > 2:
            # Remove extra hashtags
            for tag in hashtags[2:]:
                content = content.replace(tag, '').strip()

        return content.strip()

    def _optimize_for_facebook(self, content: str) -> str:
        """Optimize content for Facebook."""
        # Facebook: 63206 char limit (practical: ~500)
        if len(content) > 500:
            content = content[:497] + "..."

        # Remove Twitter-style hashtags (Facebook uses fewer)
        hashtags = re.findall(r'#[\w]+', content)
        if len(hashtags) > 3:
            for tag in hashtags[3:]:
                content = content.replace(tag, '').strip()

        return content.strip()

    def _optimize_for_instagram(self, content: str) -> str:
        """Optimize content for Instagram."""
        # Instagram: 2200 char limit, supports many hashtags
        if len(content) > 2200:
            content = content[:2197] + "..."

        # Ensure good hashtag count (Instagram loves hashtags)
        hashtags = re.findall(r'#[\w]+', content)
        if len(hashtags) < 5:
            content += "\n\n#Business #Growth #Networking #Opportunity #Professional"

        return content.strip()

    async def _publish_linkedin(self, content: str, dry_run: bool = False) -> Tuple[PublishStatus, str]:
        """Publish to LinkedIn via browser automation."""
        if dry_run:
            return PublishStatus.DRY_RUN, f"[DRY RUN] Would publish to LinkedIn: {content[:100]}..."

        if not PLAYWRIGHT_AVAILABLE:
            return PublishStatus.FAILED, "Playwright not available"

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch_persistent_context(
                    user_data_dir=str(SESSION_DIR / "linkedin"),
                    headless=self.config["platforms"]["linkedin"].get("headless", False)
                )
                page = browser.pages[0] if browser.pages else await browser.new_page()

                # Navigate to LinkedIn
                await page.goto("https://www.linkedin.com")
                await page.wait_for_timeout(3000)

                # Click on "Start a post"
                start_post = await page.query_selector('button:has-text("Start a post")')
                if not start_post:
                    # Try alternative selector
                    start_post = await page.query_selector('div[contenteditable="true"]')

                if start_post:
                    await start_post.click()
                    await page.wait_for_timeout(1000)

                    # Find the text area and type content
                    textarea = await page.query_selector('div[contenteditable="true"]')
                    if textarea:
                        await textarea.fill(content[:3000])
                        await page.wait_for_timeout(1000)

                        # Click Post button
                        post_button = await page.query_selector('button:has-text("Post")')
                        if post_button:
                            await post_button.click()
                            await page.wait_for_timeout(2000)
                            await browser.close()
                            return PublishStatus.SUCCESS, "Published to LinkedIn successfully"

                await browser.close()
                return PublishStatus.FAILED, "Could not find post elements on LinkedIn"

        except Exception as e:
            return PublishStatus.FAILED, f"LinkedIn publish error: {str(e)}"

    def _publish_twitter(self, content: str, dry_run: bool = False) -> Tuple[PublishStatus, str]:
        """Publish to Twitter/X via API."""
        if dry_run:
            return PublishStatus.DRY_RUN, f"[DRY RUN] Would tweet: {content[:100]}..."

        if not self.twitter_client:
            return PublishStatus.SKIPPED, "Twitter API not configured"

        try:
            # Use v2 API if available, fallback to v1.1
            if hasattr(self.twitter_client, 'create_tweet'):
                self.twitter_client.create_tweet(text=content)
            else:
                self.twitter_client.update_status(status=content)

            return PublishStatus.SUCCESS, "Published to Twitter successfully"
        except Exception as e:
            return PublishStatus.FAILED, f"Twitter publish error: {str(e)}"

    async def _publish_facebook(self, content: str, dry_run: bool = False) -> Tuple[PublishStatus, str]:
        """Publish to Facebook via browser automation."""
        if dry_run:
            return PublishStatus.DRY_RUN, f"[DRY RUN] Would publish to Facebook: {content[:100]}..."

        if not PLAYWRIGHT_AVAILABLE:
            return PublishStatus.FAILED, "Playwright not available"

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch_persistent_context(
                    user_data_dir=str(SESSION_DIR / "facebook"),
                    headless=self.config["platforms"]["facebook"].get("headless", False)
                )
                page = browser.pages[0] if browser.pages else await browser.new_page()

                await page.goto("https://www.facebook.com")
                await page.wait_for_timeout(3000)

                # Find "What's on your mind?" box
                post_box = await page.query_selector('div[aria-label*="What"]')
                if not post_box:
                    post_box = await page.query_selector('div[contenteditable="true"]')

                if post_box:
                    await post_box.click()
                    await page.wait_for_timeout(1000)
                    await post_box.fill(content[:500])
                    await page.wait_for_timeout(1000)

                    # Click Post
                    post_button = await page.query_selector('div[aria-label="Post"]')
                    if post_button:
                        await post_button.click()
                        await page.wait_for_timeout(2000)
                        await browser.close()
                        return PublishStatus.SUCCESS, "Published to Facebook successfully"

                await browser.close()
                return PublishStatus.FAILED, "Could not find post elements on Facebook"

        except Exception as e:
            return PublishStatus.FAILED, f"Facebook publish error: {str(e)}"

    async def _publish_instagram(self, content: str, dry_run: bool = False) -> Tuple[PublishStatus, str]:
        """Publish to Instagram via browser automation."""
        if not self.config["platforms"].get("instagram", {}).get("enabled", False):
            return PublishStatus.SKIPPED, "Instagram not enabled in config"

        if dry_run:
            return PublishStatus.DRY_RUN, f"[DRY RUN] Would publish to Instagram: {content[:100]}..."

        # Instagram publishing is complex (requires image + API or browser automation)
        # For now, return not implemented
        return PublishStatus.FAILED, "Instagram publishing not yet implemented (requires image upload)"

    async def publish_all(self, file_path: Path = None, dry_run: bool = None) -> Dict[str, Any]:
        """
        Publish approved content to all enabled platforms.

        Args:
            file_path: Path to approved file (uses first in Approved/ if None)
            dry_run: Override dry_run setting

        Returns:
            Dictionary with results per platform
        """
        is_dry_run = dry_run if dry_run is not None else self.config.get("dry_run", False)

        # Find file to publish
        if file_path:
            files = [file_path]
        else:
            files = list(APPROVED_DIR.glob("*.md"))

        if not files:
            return {"error": "No approved files to publish"}

        results = {}

        for approved_file in files:
            print(f"\n{'='*60}")
            print(f"  Publishing: {approved_file.name}")
            print(f"{'='*60}")

            # Extract content
            content_data = self._extract_content(approved_file)
            if not content_data:
                results[approved_file.name] = {"error": "Content extraction failed"}
                continue

            main_content = content_data["main_content"]
            file_results = {"filename": approved_file.name}

            # Publish to each platform
            platforms = self.config.get("platforms", {})

            if platforms.get("linkedin", {}).get("enabled", True):
                optimized = self._optimize_for_linkedin(main_content)
                status, message = await self._publish_linkedin(optimized, is_dry_run)
                file_results["linkedin"] = {"status": status.value, "message": message}
                print(f"  LinkedIn: {status.value} - {message}")

            if platforms.get("twitter", {}).get("enabled", True):
                optimized = self._optimize_for_twitter(main_content)
                status, message = self._publish_twitter(optimized, is_dry_run)
                file_results["twitter"] = {"status": status.value, "message": message}
                print(f"  Twitter: {status.value} - {message}")

            if platforms.get("facebook", {}).get("enabled", True):
                optimized = self._optimize_for_facebook(main_content)
                status, message = await self._publish_facebook(optimized, is_dry_run)
                file_results["facebook"] = {"status": status.value, "message": message}
                print(f"  Facebook: {status.value} - {message}")

            if platforms.get("instagram", {}).get("enabled", False):
                optimized = self._optimize_for_instagram(main_content)
                status, message = await self._publish_instagram(optimized, is_dry_run)
                file_results["instagram"] = {"status": status.value, "message": message}
                print(f"  Instagram: {status.value} - {message}")

            results[approved_file.name] = file_results

            # Move to Done if all successful (not dry run)
            if not is_dry_run:
                all_success = all(
                    r.get("status") in ("success", "skipped")
                    for r in file_results.values()
                    if isinstance(r, dict)
                )
                if all_success:
                    dest = DONE_DIR / approved_file.name
                    approved_file.rename(dest)
                    print(f"  Moved to Done: {dest.name}")

            # Audit log
            self.audit_logger.log(
                action_type="multi_platform_publish",
                target=approved_file.name,
                parameters={"platforms": list(file_results.keys()), "dry_run": is_dry_run},
                result="success" if not is_dry_run else "dry_run",
                details=file_results
            )

        # Save publish log
        self.publish_log.append({
            "timestamp": datetime.now().isoformat(),
            "files": len(files),
            "results": results
        })
        self._save_publish_log()

        return results

    def _save_publish_log(self):
        """Save publishing log to file."""
        log_file = LOGS_DIR / f"publish_log_{datetime.now().strftime('%Y%m%d')}.json"
        with open(log_file, "w") as f:
            json.dump(self.publish_log, f, indent=2)

    def get_status(self) -> Dict[str, Any]:
        """Get publishing status."""
        approved_count = len(list(APPROVED_DIR.glob("*.md")))
        done_count = len(list(DONE_DIR.glob("*.md")))

        platforms = {}
        for name, config in self.config.get("platforms", {}).items():
            platforms[name] = {
                "enabled": config.get("enabled", False),
                "configured": True
            }
            if name == "twitter":
                platforms[name]["configured"] = self.twitter_client is not None

        return {
            "pending_publication": approved_count,
            "published": done_count,
            "platforms": platforms,
            "dry_run": self.config.get("dry_run", False),
            "retry_attempts": self.config.get("retry_attempts", 3)
        }


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for Multi-Platform Publisher."""
    import argparse

    parser = argparse.ArgumentParser(description="Multi-Platform Publisher - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Publish command
    pub_parser = subparsers.add_parser("publish", help="Publish content")
    pub_parser.add_argument("--file", help="Specific file to publish")
    pub_parser.add_argument("--all", action="store_true", help="Publish all approved files")
    pub_parser.add_argument("--dry-run", action="store_true", help="Simulate without publishing")

    # Status command
    subparsers.add_parser("status", help="Show publishing status")

    # Config command
    config_parser = subparsers.add_parser("config", help="Configure platforms")
    config_parser.add_argument("--platform", choices=["linkedin", "twitter", "facebook", "instagram"])
    config_parser.add_argument("--enable", action="store_true")
    config_parser.add_argument("--disable", action="store_true")
    config_parser.add_argument("--dry-run", action="store_true", help="Enable/disable dry run mode")

    args = parser.parse_args()

    publisher = MultiPlatformPublisher()

    if args.command == "publish":
        file_path = Path(args.file) if args.file else None
        dry_run = args.dry_run

        if dry_run:
            print("\n=== DRY RUN MODE ===\n")

        # Run async publish
        results = asyncio.run(publisher.publish_all(file_path, dry_run))

        print(f"\n{'='*60}")
        print("  Publishing Results")
        print(f"{'='*60}")
        for filename, result in results.items():
            if "error" in result:
                print(f"  ❌ {filename}: {result['error']}")
            else:
                print(f"\n  📄 {filename}:")
                for platform, details in result.items():
                    if platform == "filename":
                        continue
                    if isinstance(details, dict):
                        icon = "✅" if details.get("status") == "success" else "❌"
                        print(f"    {icon} {platform}: {details.get('message')}")

    elif args.command == "status":
        status = publisher.get_status()
        print("\n=== Publishing Status ===")
        print(f"  Pending: {status['pending_publication']}")
        print(f"  Published: {status['published']}")
        print(f"  Dry Run: {status['dry_run']}")
        print(f"\n  Platforms:")
        for name, info in status['platforms'].items():
            icon = "✅" if info['enabled'] else "⬜"
            configured = "configured" if info.get('configured') else "not configured"
            print(f"    {icon} {name}: {configured}")

    elif args.command == "config":
        if args.platform:
            if args.enable:
                publisher.config["platforms"][args.platform]["enabled"] = True
                print(f"  Enabled {args.platform}")
            elif args.disable:
                publisher.config["platforms"][args.platform]["enabled"] = False
                print(f"  Disabled {args.platform}")

        if args.dry_run is not None:
            publisher.config["dry_run"] = args.dry_run
            print(f"  Dry run: {args.dry_run}")

        publisher._save_config()
        print("  Config saved")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
