#!/usr/bin/env python3
"""
Work-Zone Specialization Manager - Platinum Tier
=================================================
Manages the routing logic between Cloud and Local agents based on domain ownership.
Ensures proper separation of concerns:

Cloud Zone (Draft-Only, 24/7 monitoring):
- Email triage and draft replies
- Social media post drafting (LinkedIn, Twitter, Facebook, Instagram)
- Initial lead classification and scoring
- Data aggregation and analytics

Local Zone (Final execution, Human-in-the-Loop):
- Approve/reject cloud drafts
- WhatsApp messaging (requires active browser session)
- Payments and banking (requires secure credentials)
- Final send/post actions
- Vault management

This module provides:
1. Domain classification (cloud vs local)
2. Routing logic (where should each action go)
3. Permission checking (can this agent perform this action)
4. Cross-zone handoff (how to transfer work between zones)
"""

import os
import sys
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from enum import Enum

# Add project paths
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "utils"))

from audit_logger import AuditLogger

# ============================================================
# Domain Definitions
# ============================================================

class Zone(Enum):
    CLOUD = "cloud"
    LOCAL = "local"
    SHARED = "shared"

class ActionPermission(Enum):
    DRAFT_ONLY = "draft_only"      # Can create drafts, needs approval
    FULL_EXECUTE = "full_execute"  # Can execute fully
    READ_ONLY = "read_only"        # Can only read
    NO_ACCESS = "no_access"        # No access

# Cloud-owned domains (draft-only)
CLOUD_DOMAINS = {
    "email": {
        "permission": ActionPermission.DRAFT_ONLY,
        "description": "Email triage and draft replies",
        "requires_approval": True,
        "indicators": ["gmail", "email", "@", "reply", "inbox"],
        "output_dir": "Plans/email/"
    },
    "linkedin": {
        "permission": ActionPermission.DRAFT_ONLY,
        "description": "LinkedIn post drafting",
        "requires_approval": True,
        "indicators": ["linkedin", "connection", "message"],
        "output_dir": "Plans/linkedin/"
    },
    "twitter": {
        "permission": ActionPermission.DRAFT_ONLY,
        "description": "Twitter/X post drafting",
        "requires_approval": True,
        "indicators": ["twitter", "tweet", "x.com"],
        "output_dir": "Plans/twitter/"
    },
    "facebook": {
        "permission": ActionPermission.DRAFT_ONLY,
        "description": "Facebook post drafting",
        "requires_approval": True,
        "indicators": ["facebook", "fb", "meta"],
        "output_dir": "Plans/facebook/"
    },
    "instagram": {
        "permission": ActionPermission.DRAFT_ONLY,
        "description": "Instagram post drafting",
        "requires_approval": True,
        "indicators": ["instagram", "ig", "reel"],
        "output_dir": "Plans/instagram/"
    },
    "analytics": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Data analytics and reporting",
        "requires_approval": False,
        "indicators": ["analytics", "report", "metrics"],
        "output_dir": "Updates/analytics/"
    },
    "lead_scoring": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Lead classification and scoring",
        "requires_approval": False,
        "indicators": ["lead", "score", "classification"],
        "output_dir": "Updates/leads/"
    }
}

# Local-owned domains (requires local execution)
LOCAL_DOMAINS = {
    "whatsapp": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "WhatsApp messaging (browser session)",
        "requires_browser": True,
        "indicators": ["whatsapp", "wa", "chat"],
        "output_dir": "Plans/whatsapp/"
    },
    "payments": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Payment processing",
        "requires_credentials": True,
        "indicators": ["payment", "pay", "transfer", "invoice"],
        "output_dir": "Plans/payments/"
    },
    "banking": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Banking operations",
        "requires_credentials": True,
        "indicators": ["bank", "balance", "transaction"],
        "output_dir": "Plans/banking/"
    },
    "approvals": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Approval/rejection workflow",
        "requires_human": True,
        "indicators": ["approve", "reject", "approval"],
        "output_dir": "Pending_Approval/"
    },
    "vault_management": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Vault file management",
        "indicators": ["vault", "dashboard", "config"],
        "output_dir": ""
    }
}

# Shared domains (both agents can access)
SHARED_DOMAINS = {
    "logging": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Audit logging",
        "indicators": ["log", "audit"],
        "output_dir": "Logs/"
    },
    "health": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Health monitoring",
        "indicators": ["health", "status", "monitor"],
        "output_dir": "Updates/health/"
    },
    "sync": {
        "permission": ActionPermission.FULL_EXECUTE,
        "description": "Vault synchronization",
        "indicators": ["sync", "git", "update"],
        "output_dir": "Updates/sync/"
    }
}


class WorkZoneManager:
    """Manages work-zone specialization and routing."""

    def __init__(self, agent_name: str = "local"):
        self.agent_name = agent_name
        self.audit_logger = AuditLogger(f"workzone_{agent_name}")
        self.routing_rules = self._build_routing_rules()

    def _build_routing_rules(self) -> Dict[str, Dict]:
        """Build complete routing rules from domain definitions."""
        rules = {}

        # Add cloud domains
        for domain, config in CLOUD_DOMAINS.items():
            rules[domain] = {
                **config,
                "zone": Zone.CLOUD if config["permission"] == ActionPermission.DRAFT_ONLY else Zone.SHARED
            }

        # Add local domains
        for domain, config in LOCAL_DOMAINS.items():
            rules[domain] = {
                **config,
                "zone": Zone.LOCAL
            }

        # Add shared domains
        for domain, config in SHARED_DOMAINS.items():
            rules[domain] = {
                **config,
                "zone": Zone.SHARED
            }

        return rules

    def classify_domain(self, filepath: Path, content: str = "") -> Tuple[str, Dict]:
        """
        Classify a file into its domain and determine routing.

        Args:
            filepath: Path to the file
            content: File content for keyword matching

        Returns:
            Tuple of (domain_name, domain_config)
        """
        filename = filepath.name.lower()
        content_lower = content[:1000].lower()  # Check first 1000 chars

        # Score each domain
        scores = {}
        for domain, config in self.routing_rules.items():
            score = 0
            for indicator in config.get("indicators", []):
                if indicator in filename:
                    score += 2
                if indicator in content_lower:
                    score += 1
            if score > 0:
                scores[domain] = score

        if not scores:
            # Default to shared if no clear match
            return "shared", self.routing_rules.get("shared", {})

        # Return highest scoring domain
        best_domain = max(scores, key=scores.get)
        return best_domain, self.routing_rules.get(best_domain, {})

    def can_agent_act(self, domain: str, action: str) -> Tuple[bool, str]:
        """
        Check if the current agent can perform an action in a domain.

        Args:
            domain: Domain name
            action: Action to perform (draft, execute, read)

        Returns:
            Tuple of (can_act, reason)
        """
        if domain not in self.routing_rules:
            return False, f"Unknown domain: {domain}"

        config = self.routing_rules[domain]
        permission = config["permission"]
        zone = config.get("zone", Zone.SHARED)

        # Cloud agent checks
        if self.agent_name == "cloud":
            if permission == ActionPermission.DRAFT_ONLY:
                if action == "draft":
                    return True, "Cloud can draft (requires local approval)"
                else:
                    return False, "Cloud cannot execute - requires local approval"

            elif permission == ActionPermission.FULL_EXECUTE and zone == Zone.SHARED:
                return True, "Cloud can execute in shared domain"

            elif permission == ActionPermission.READ_ONLY:
                if action == "read":
                    return True, "Cloud can read"
                else:
                    return False, "Cloud is read-only in this domain"

            else:
                return False, f"Cloud has no access to {domain}"

        # Local agent checks
        elif self.agent_name == "local":
            if permission == ActionPermission.FULL_EXECUTE:
                return True, "Local can fully execute"

            elif permission == ActionPermission.DRAFT_ONLY:
                if action in ["draft", "approve", "reject"]:
                    return True, "Local can manage drafts"
                else:
                    return False, "Local manages all draft approvals"

            elif permission == ActionPermission.READ_ONLY:
                if action == "read":
                    return True, "Local can read"
                else:
                    return False, "Local is read-only in this domain"

            else:
                return False, f"Local has no access to {domain}"

        return False, "Unknown agent"

    def route_action(self, filepath: Path, content: str = "", action: str = "draft") -> Dict:
        """
        Route an action to the appropriate zone and agent.

        Args:
            filepath: File path
            content: File content
            action: Action type (draft, execute, approve, etc.)

        Returns:
            Routing decision with details
        """
        domain, config = self.classify_domain(filepath, content)
        zone = config.get("zone", Zone.SHARED)
        can_act, reason = self.can_agent_act(domain, action)

        # Determine target agent
        if can_act:
            target_agent = self.agent_name
        else:
            # Route to appropriate agent based on domain
            if zone == Zone.CLOUD:
                target_agent = "cloud"
            elif zone == Zone.LOCAL:
                target_agent = "local"
            else:
                target_agent = "cloud" if action == "draft" else "local"

        # Determine output path
        output_dir = PROJECT_ROOT / config.get("output_dir", "Plans/")
        output_dir.mkdir(parents=True, exist_ok=True)

        decision = {
            "domain": domain,
            "zone": zone.value,
            "can_act": can_act,
            "reason": reason,
            "target_agent": target_agent,
            "requires_approval": config.get("requires_approval", False),
            "output_dir": str(output_dir),
            "timestamp": datetime.now().isoformat()
        }

        # Audit log
        self.audit_logger.log(
            action_type="route_action",
            target=str(filepath),
            parameters=decision,
            result="routed"
        )

        return decision

    def create_cross_zone_handoff(self, source_file: Path, target_agent: str,
                                   action_type: str, data: Dict = None) -> Path:
        """
        Create a handoff file for transferring work between zones.

        Args:
            source_file: Original file being handed off
            target_agent: Agent to receive the work
            action_type: Type of action (approve, execute, draft, etc.)
            data: Additional data

        Returns:
            Path to handoff file
        """
        handoff_dir = PROJECT_ROOT / "Handoffs"
        handoff_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        handoff_file = handoff_dir / f"{source_file.stem}_{target_agent}_{timestamp}.json"

        handoff_data = {
            "source_file": str(source_file),
            "target_agent": target_agent,
            "action_type": action_type,
            "data": data or {},
            "created_by": self.agent_name,
            "created_at": datetime.now().isoformat(),
            "status": "pending",
            "zone_from": "cloud" if self.agent_name == "cloud" else "local",
            "zone_to": "local" if target_agent == "local" else "cloud"
        }

        with open(handoff_file, "w") as f:
            json.dump(handoff_data, f, indent=2)

        # Audit log
        self.audit_logger.log(
            action_type="cross_zone_handoff",
            target=str(handoff_file),
            parameters={
                "source": str(source_file),
                "target_agent": target_agent,
                "action": action_type
            },
            result="created"
        )

        print(f"  [Handoff] {source_file.name} → {target_agent} ({action_type})")
        return handoff_file

    def get_zone_summary(self) -> Dict:
        """Get summary of all zones and their domains."""
        return {
            "cloud_zones": {
                domain: config["description"]
                for domain, config in self.routing_rules.items()
                if config.get("zone") == Zone.CLOUD
            },
            "local_zones": {
                domain: config["description"]
                for domain, config in self.routing_rules.items()
                if config.get("zone") == Zone.LOCAL
            },
            "shared_zones": {
                domain: config["description"]
                for domain, config in self.routing_rules.items()
                if config.get("zone") == Zone.SHARED
            },
            "current_agent": self.agent_name,
            "total_domains": len(self.routing_rules)
        }


# ============================================================
# CLI Interface
# ============================================================

def main():
    """CLI for Work-Zone Manager."""
    import argparse

    parser = argparse.ArgumentParser(description="Work-Zone Specialization Manager - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # Classify command
    classify_parser = subparsers.add_parser("classify", help="Classify a file's domain")
    classify_parser.add_argument("file", help="File to classify")

    # Check permission command
    check_parser = subparsers.add_parser("check", help="Check agent permissions")
    check_parser.add_argument("--agent", default="local", help="Agent name")
    check_parser.add_argument("--domain", required=True, help="Domain to check")
    check_parser.add_argument("--action", default="draft", help="Action type")

    # Route command
    route_parser = subparsers.add_parser("route", help="Route an action")
    route_parser.add_argument("file", help="File to route")
    route_parser.add_argument("--agent", default="local", help="Current agent")
    route_parser.add_argument("--action", default="draft", help="Action type")

    # Summary command
    subparsers.add_parser("summary", help="Show zone summary")

    # Handoff command
    handoff_parser = subparsers.add_parser("handoff", help="Create cross-zone handoff")
    handoff_parser.add_argument("file", help="Source file")
    handoff_parser.add_argument("--to", required=True, help="Target agent")
    handoff_parser.add_argument("--action", required=True, help="Action type")

    args = parser.parse_args()

    if args.command == "classify":
        manager = WorkZoneManager()
        filepath = Path(args.file)
        domain, config = manager.classify_domain(filepath)
        print(f"\n=== Domain Classification ===")
        print(f"  File: {filepath.name}")
        print(f"  Domain: {domain}")
        print(f"  Zone: {config.get('zone', 'unknown').value}")
        print(f"  Permission: {config['permission'].value}")
        print(f"  Description: {config.get('description', 'N/A')}")

    elif args.command == "check":
        manager = WorkZoneManager(args.agent)
        can_act, reason = manager.can_agent_act(args.domain, args.action)
        print(f"\n=== Permission Check ===")
        print(f"  Agent: {args.agent}")
        print(f"  Domain: {args.domain}")
        print(f"  Action: {args.action}")
        print(f"  Can Act: {'✅ Yes' if can_act else '❌ No'}")
        print(f"  Reason: {reason}")

    elif args.command == "route":
        manager = WorkZoneManager(args.agent)
        filepath = Path(args.file)
        decision = manager.route_action(filepath, action=args.action)
        print(f"\n=== Routing Decision ===")
        print(json.dumps(decision, indent=2))

    elif args.command == "summary":
        manager = WorkZoneManager()
        summary = manager.get_zone_summary()
        print(f"\n=== Work-Zone Summary ===")
        print(f"  Current Agent: {summary['current_agent']}")
        print(f"  Total Domains: {summary['total_domains']}")
        print(f"\n  Cloud Zones (Draft-Only):")
        for domain, desc in summary['cloud_zones'].items():
            print(f"    - {domain}: {desc}")
        print(f"\n  Local Zones (Full Execute):")
        for domain, desc in summary['local_zones'].items():
            print(f"    - {domain}: {desc}")
        print(f"\n  Shared Zones:")
        for domain, desc in summary['shared_zones'].items():
            print(f"    - {domain}: {desc}")

    elif args.command == "handoff":
        manager = WorkZoneManager()
        filepath = Path(args.file)
        handoff = manager.create_cross_zone_handoff(filepath, args.to, args.action)
        print(f"\n=== Handoff Created ===")
        print(f"  File: {handoff}")

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
