#!/usr/bin/env python3
"""
A2A (Agent-to-Agent) Protocol - Platinum Tier
==============================================
Direct agent-to-agent messaging as an alternative to file-based handoffs.
Keeps the vault as the audit record while enabling faster communication.

Protocol:
- Cloud → Local: Draft ready, health alert, sync request
- Local → Cloud: Approve draft, reject draft, pause, resume
- Messages are written to /Signals/ (lightweight JSON files)
- Each message has: sender, receiver, type, payload, timestamp, status

Usage:
------
python cloud_agent/a2a_protocol.py send --to local --type draft_ready --data '{"file": "email_draft_123.md"}'
python cloud_agent/a2a_protocol.py check --agent local
python cloud_agent/a2a_protocol.py list
python cloud_agent/a2a_protocol.py clear
"""

import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from enum import Enum

# Add project paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))

from audit_logger import AuditLogger

# Directories
SIGNALS_DIR = PROJECT_ROOT / "Signals"
SIGNALS_DIR.mkdir(parents=True, exist_ok=True)

# Message types
CLOUD_TO_LOCAL = ["draft_ready", "health_alert", "sync_request", "error_report", "status_update"]
LOCAL_TO_CLOUD = ["approve_draft", "reject_draft", "pause", "resume", "config_update", "shutdown"]


class MessageStatus(Enum):
    PENDING = "pending"
    READ = "read"
    ACKNOWLEDGED = "acknowledged"
    EXPIRED = "expired"


class A2AProtocol:
    """Agent-to-Agent messaging protocol."""

    def __init__(self, agent_name: str = "local"):
        self.agent_name = agent_name
        self.audit_logger = AuditLogger(f"a2a_{agent_name}")

    def send(self, to_agent: str, message_type: str, data: Dict[str, Any],
             ttl_seconds: int = 3600) -> str:
        """
        Send a message to another agent.

        Args:
            to_agent: Target agent name ("cloud" or "local")
            message_type: Type of message
            data: Message payload
            ttl_seconds: Time-to-live in seconds (default 1 hour)

        Returns:
            Message ID
        """
        # Validate message type
        valid_types = CLOUD_TO_LOCAL if self.agent_name == "cloud" else LOCAL_TO_CLOUD
        if message_type not in valid_types:
            raise ValueError(f"Invalid message type '{message_type}' for {self.agent_name} → {to_agent}")

        # Generate message ID
        timestamp = datetime.now()
        msg_id = f"a2a_{self.agent_name}_{to_agent}_{timestamp.strftime('%Y%m%d_%H%M%S')}_{hash(json.dumps(data)) % 10000:04d}"

        message = {
            "id": msg_id,
            "from": self.agent_name,
            "to": to_agent,
            "type": message_type,
            "data": data,
            "timestamp": timestamp.isoformat(),
            "expires": (timestamp.timestamp() + ttl_seconds),
            "status": MessageStatus.PENDING.value
        }

        # Write message file
        msg_file = SIGNALS_DIR / f"{msg_id}.json"
        with open(msg_file, "w") as f:
            json.dump(message, f, indent=2)

        # Audit log
        self.audit_logger.log(
            action_type="a2a_send",
            target=msg_id,
            parameters={"to": to_agent, "type": message_type},
            result="success"
        )

        print(f"  [A2A] Sent: {message_type} → {to_agent} (ID: {msg_id})")
        return msg_id

    def check(self, from_agent: str = None) -> List[Dict[str, Any]]:
        """
        Check for incoming messages.

        Args:
            from_agent: Filter by sender (optional)

        Returns:
            List of pending messages
        """
        messages = []
        now = datetime.now().timestamp()

        for msg_file in SIGNALS_DIR.glob("a2a_*_*.json"):
            try:
                with open(msg_file, "r") as f:
                    msg = json.load(f)

                # Filter: messages TO this agent
                if msg.get("to") != self.agent_name:
                    continue

                # Filter: by sender if specified
                if from_agent and msg.get("from") != from_agent:
                    continue

                # Check expiration
                if msg.get("expires", 0) < now:
                    if msg.get("status") != MessageStatus.EXPIRED.value:
                        msg["status"] = MessageStatus.EXPIRED.value
                        with open(msg_file, "w") as f:
                            json.dump(msg, f, indent=2)
                    continue

                # Only return pending/acknowledged messages
                if msg.get("status") in (MessageStatus.PENDING.value, MessageStatus.ACKNOWLEDGED.value):
                    messages.append(msg)

            except:
                continue

        return messages

    def acknowledge(self, message_id: str) -> bool:
        """Mark a message as acknowledged."""
        msg_file = SIGNALS_DIR / f"{message_id}.json"
        if not msg_file.exists():
            return False

        try:
            with open(msg_file, "r") as f:
                msg = json.load(f)

            msg["status"] = MessageStatus.ACKNOWLEDGED.value
            with open(msg_file, "w") as f:
                json.dump(msg, f, indent=2)

            self.audit_logger.log(
                action_type="a2a_acknowledge",
                target=message_id,
                result="success"
            )
            return True
        except:
            return False

    def clear_expired(self) -> int:
        """Remove expired messages. Returns count cleared."""
        now = datetime.now().timestamp()
        cleared = 0

        for msg_file in SIGNALS_DIR.glob("a2a_*_*.json"):
            try:
                with open(msg_file, "r") as f:
                    msg = json.load(f)

                if msg.get("expires", 0) < now:
                    msg_file.unlink()
                    cleared += 1
            except:
                continue

        if cleared > 0:
            print(f"  [A2A] Cleared {cleared} expired messages")
        return cleared

    def list_messages(self) -> Dict[str, Any]:
        """List all messages with summary."""
        all_messages = {
            "pending": [],
            "acknowledged": [],
            "expired": [],
            "total": 0
        }

        now = datetime.now().timestamp()

        for msg_file in SIGNALS_DIR.glob("a2a_*_*.json"):
            try:
                with open(msg_file, "r") as f:
                    msg = json.load(f)

                all_messages["total"] += 1

                if msg.get("expires", 0) < now:
                    all_messages["expired"].append(msg)
                elif msg.get("status") == MessageStatus.PENDING.value:
                    all_messages["pending"].append(msg)
                elif msg.get("status") == MessageStatus.ACKNOWLEDGED.value:
                    all_messages["acknowledged"].append(msg)

            except:
                continue

        return all_messages


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for A2A Protocol."""
    import argparse

    parser = argparse.ArgumentParser(description="A2A Protocol - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Send command
    send_parser = subparsers.add_parser("send", help="Send message")
    send_parser.add_argument("--from", dest="from_agent", default="local", help="Sender agent name")
    send_parser.add_argument("--to", required=True, help="Receiver agent name")
    send_parser.add_argument("--type", required=True, help="Message type")
    send_parser.add_argument("--data", required=True, help="JSON data payload")
    send_parser.add_argument("--ttl", type=int, default=3600, help="TTL in seconds")

    # Check command
    check_parser = subparsers.add_parser("check", help="Check messages")
    check_parser.add_argument("--agent", default="local", help="This agent name")
    check_parser.add_argument("--from", dest="from_agent", help="Filter by sender")

    # Acknowledge command
    ack_parser = subparsers.add_parser("ack", help="Acknowledge message")
    ack_parser.add_argument("--agent", default="local", help="This agent name")
    ack_parser.add_argument("--id", required=True, help="Message ID")

    # List command
    subparsers.add_parser("list", help="List all messages")

    # Clear command
    subparsers.add_parser("clear", help="Clear expired messages")

    args = parser.parse_args()

    if args.command == "send":
        a2a = A2AProtocol(args.from_agent)
        try:
            data = json.loads(args.data)
            a2a.send(args.to, args.type, data, args.ttl)
        except json.JSONDecodeError:
            print(f"  ERROR: Invalid JSON data: {args.data}")
        except ValueError as e:
            print(f"  ERROR: {e}")

    elif args.command == "check":
        a2a = A2AProtocol(args.agent)
        messages = a2a.check(getattr(args, 'from_agent', None))
        if messages:
            print(f"\n=== Pending Messages for {args.agent} ===")
            for msg in messages:
                print(f"  [{msg['type']}] From: {msg['from']} | {msg['timestamp'][:19]}")
                print(f"    Data: {json.dumps(msg['data'], indent=4)}")
                print()
        else:
            print(f"  No pending messages for {args.agent}")

    elif args.command == "ack":
        a2a = A2AProtocol(args.agent)
        if a2a.acknowledge(args.id):
            print(f"  Acknowledged: {args.id}")
        else:
            print(f"  Message not found: {args.id}")

    elif args.command == "list":
        a2a = A2AProtocol("local")
        summary = a2a.list_messages()
        print(f"\n=== A2A Message Summary ===")
        print(f"  Total: {summary['total']}")
        print(f"  Pending: {len(summary['pending'])}")
        print(f"  Acknowledged: {len(summary['acknowledged'])}")
        print(f"  Expired: {len(summary['expired'])}")

    elif args.command == "clear":
        a2a = A2AProtocol("local")
        cleared = a2a.clear_expired()
        print(f"  Cleared: {cleared} messages")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
