#!/usr/bin/env python3
"""
Voice Interface - Platinum Tier
================================
Voice commands for approvals, queries, and system control.

Features:
- Voice recognition for commands
- Text-to-speech responses
- Approve/reject items by voice
- Query system status by voice
- Query queue contents by voice
- Hands-free operation

Supported Commands:
- "approve [number]" - Approve item # from pending queue
- "reject [number]" - Reject item # from pending queue
- "status" - Read system status
- "queue" - Read queue contents
- "how many pending" - Count pending items
- "list approvals" - List pending approvals
- "help" - List available commands
- "exit" / "quit" - Exit voice mode

Setup:
------
pip install SpeechRecognition pyttsx3

Usage:
------
python Skills/voice_interface.py

Or use as module:
from Skills.voice_interface import VoiceInterface

voice = VoiceInterface()
voice.listen_and_respond()

CLI (text-based for testing):
----
python Skills/voice_interface.py cmd "status"
python Skills/voice_interface.py cmd "approve 1"
python Skills/voice_interface.py cmd "queue"
python Skills/voice_interface.py cmd "help"
"""

import os
import sys
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

# Add project paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))
sys.path.insert(0, str(PROJECT_ROOT / "Skills"))

from audit_logger import AuditLogger

# Directories
PENDING_APPROVAL = PROJECT_ROOT / "Pending_Approval"
APPROVED = PROJECT_ROOT / "Approved"
REJECTED = PROJECT_ROOT / "Rejected"
NEEDS_ACTIONS = PROJECT_ROOT / "Needs_Actions"
DONE = PROJECT_ROOT / "Done"
LOGS_DIR = PROJECT_ROOT / "Logs"

# Ensure directories exist
for d in [PENDING_APPROVAL, APPROVED, REJECTED, NEEDS_ACTIONS, DONE, LOGS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# Try to import voice libraries
try:
    import speech_recognition as sr
    SPEECH_RECOGNITION_AVAILABLE = True
except ImportError:
    SPEECH_RECOGNITION_AVAILABLE = False

try:
    import pyttsx3
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False


class VoiceInterface:
    """Voice interface for AI Employee Vault."""

    def __init__(self):
        self.audit_logger = AuditLogger("voice_interface")
        self.recognizer = None
        self.microphone = None
        self.tts_engine = None
        self._init_speech()

    def _init_speech(self):
        """Initialize speech recognition and synthesis."""
        # Speech recognition
        if SPEECH_RECOGNITION_AVAILABLE:
            self.recognizer = sr.Recognizer()
            self.microphone = sr.Microphone()
            print("[Voice] Speech recognition initialized")

        # Text-to-speech
        if TTS_AVAILABLE:
            try:
                self.tts_engine = pyttsx3.init()
                self.tts_engine.setProperty('rate', 150)  # Speed
                self.tts_engine.setProperty('volume', 0.9)  # Volume
                print("[Voice] Text-to-speech initialized")
            except Exception as e:
                print(f"[Voice] TTS init error: {e}")
                self.tts_engine = None

    def speak(self, text: str):
        """Speak text aloud."""
        print(f"\n  🗣️  {text}\n")

        if self.tts_engine:
            try:
                self.tts_engine.say(text)
                self.tts_engine.runAndWait()
            except Exception as e:
                print(f"[Voice] TTS error: {e}")

    def listen(self, timeout: int = 5, phrase_time_limit: int = 10) -> Optional[str]:
        """Listen for voice input."""
        if not self.recognizer or not self.microphone:
            print("[Voice] Speech recognition not available")
            return None

        try:
            with self.microphone as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=1)
                print("  🎤 Listening... (speak now)")

            with self.microphone as source:
                audio = self.recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)

            # Recognize speech using Google
            text = self.recognizer.recognize_google(audio)
            print(f"  👤 You said: {text}")
            return text.lower()

        except Exception as e:
            print(f"  [Voice] Could not understand: {e}")
            return None

    def _get_pending_items(self) -> List[Path]:
        """Get list of pending items."""
        return sorted(PENDING_APPROVAL.glob("*.md"), key=lambda x: x.stat().st_mtime)

    def _parse_frontmatter(self, filepath: Path) -> Dict[str, Any]:
        """Parse frontmatter from file."""
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read()
            match = re.search(r"^---\n(.*?)\n---", content, re.DOTALL)
            if match:
                data = {}
                for line in match.group(1).split("\n"):
                    if ":" in line:
                        key, value = line.split(":", 1)
                        data[key.strip()] = value.strip()
                return data
        except:
            pass
        return {}

    def process_command(self, command: str) -> str:
        """
        Process a voice/text command and return response.

        Args:
            command: The command text

        Returns:
            Response text
        """
        command = command.lower().strip()

        # Help
        if command in ["help", "what can you do", "commands"]:
            return self._cmd_help()

        # Status
        elif command in ["status", "system status", "how is the system"]:
            return self._cmd_status()

        # Queue
        elif command in ["queue", "show queue", "whats in the queue"]:
            return self._cmd_queue()

        # Pending count
        elif command in ["how many pending", "pending count", "how many items"]:
            pending = self._get_pending_items()
            count = len(pending)
            return f"There are {count} items pending approval."

        # List approvals
        elif command in ["list approvals", "list pending", "show approvals"]:
            return self._cmd_list_approvals()

        # Approve
        elif command.startswith("approve"):
            return self._cmd_approve(command)

        # Reject
        elif command.startswith("reject"):
            return self._cmd_reject(command)

        # Done count
        elif command in ["how many done", "completed count", "how many completed"]:
            done_count = len(list(DONE.glob("*.md")))
            return f"{done_count} items have been completed."

        # Exit
        elif command in ["exit", "quit", "stop", "goodbye"]:
            return "EXIT"

        # Unknown
        else:
            return f"I didn't understand that command. Say 'help' for available commands."

    def _cmd_help(self) -> str:
        """Show help."""
        return """Available commands:
- approve [number] - Approve item by number
- reject [number] - Reject item by number
- status - Show system status
- queue - Show queue contents
- how many pending - Count pending items
- list approvals - List pending approvals
- help - Show this help
- exit - Exit voice mode"""

    def _cmd_status(self) -> str:
        """Show system status."""
        needs = len(list(NEEDS_ACTIONS.glob("*.md")))
        pending = len(list(PENDING_APPROVAL.glob("*.md")))
        approved = len(list(APPROVED.glob("*.md")))
        done = len(list(DONE.glob("*.md")))

        return (
            f"System Status: "
            f"{needs} items in queue, "
            f"{pending} pending approval, "
            f"{approved} approved, "
            f"{done} completed."
        )

    def _cmd_queue(self) -> str:
        """Show queue contents."""
        items = list(NEEDS_ACTIONS.glob("*.md"))
        if not items:
            return "The queue is empty."

        response = f"Queue has {len(items)} items: "
        for i, item in enumerate(items[:5], 1):
            response += f"{i}. {item.name}, "
        if len(items) > 5:
            response += f"and {len(items) - 5} more."
        return response.rstrip(", ")

    def _cmd_list_approvals(self) -> str:
        """List pending approvals."""
        items = self._get_pending_items()
        if not items:
            return "No items pending approval."

        response = f"Pending approvals ({len(items)} items): "
        for i, item in enumerate(items[:5], 1):
            fm = self._parse_frontmatter(item)
            item_type = fm.get("type", fm.get("domain", "unknown"))
            response += f"{i}. {item_type} - {item.name[:30]}, "
        if len(items) > 5:
            response += f"and {len(items) - 5} more."
        return response.rstrip(", ")

    def _cmd_approve(self, command: str) -> str:
        """Approve an item by number."""
        # Extract number
        numbers = re.findall(r'\d+', command)
        if not numbers:
            return "Please specify a number. Say 'approve 1' for the first item."

        item_num = int(numbers[0])
        items = self._get_pending_items()

        if item_num < 1 or item_num > len(items):
            return f"Invalid number. There are {len(items)} pending items. Say 'approve' followed by a number from 1 to {len(items)}."

        item = items[item_num - 1]
        dest = APPROVED / item.name
        item.rename(dest)

        self.audit_logger.log(
            action_type="voice_approve",
            target=item.name,
            result="success"
        )

        return f"Approved: {item.name}. Moved to Approved folder."

    def _cmd_reject(self, command: str) -> str:
        """Reject an item by number."""
        numbers = re.findall(r'\d+', command)
        if not numbers:
            return "Please specify a number. Say 'reject 1' for the first item."

        item_num = int(numbers[0])
        items = self._get_pending_items()

        if item_num < 1 or item_num > len(items):
            return f"Invalid number. There are {len(items)} pending items."

        item = items[item_num - 1]
        dest = REJECTED / item.name
        item.rename(dest)

        self.audit_logger.log(
            action_type="voice_reject",
            target=item.name,
            result="success"
        )

        return f"Rejected: {item.name}. Moved to Rejected folder."

    def listen_and_respond(self):
        """Main voice interaction loop."""
        print("\n" + "=" * 60)
        print("  AI Employee Vault - Voice Interface")
        print("=" * 60)

        if not SPEECH_RECOGNITION_AVAILABLE:
            print("\n  ⚠️  Speech recognition not available.")
            print("  Install with: pip install SpeechRecognition")
            print("  Switching to text mode.\n")

        self.speak("Voice interface activated. Say help for available commands.")

        while True:
            if self.recognizer:
                command = self.listen()
            else:
                command = input("\n  Command: ").strip().lower()

            if not command:
                continue

            response = self.process_command(command)

            if response == "EXIT":
                self.speak("Goodbye!")
                break

            self.speak(response)


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for Voice Interface."""
    import argparse

    parser = argparse.ArgumentParser(description="Voice Interface - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Interactive mode
    subparsers.add_parser("listen", help="Start voice listening")

    # Text command mode
    cmd_parser = subparsers.add_parser("cmd", help="Run text command")
    cmd_parser.add_argument("text", help="Command text")

    args = parser.parse_args()

    voice = VoiceInterface()

    if args.command == "listen":
        voice.listen_and_respond()

    elif args.command == "cmd":
        response = voice.process_command(args.text)
        if response == "EXIT":
            print("  Goodbye!")
        else:
            print(f"\n  {response}")

    else:
        # Default: interactive mode
        voice.listen_and_respond()


if __name__ == "__main__":
    main()
