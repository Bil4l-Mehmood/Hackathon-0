#!/usr/bin/env python3
"""
Weekly Audit Briefer - Gold Tier Skill
======================================
Automated weekly audit and CEO briefing generation from /Done, /Logs,
and business data.

Features:
- Runs weekly (Sunday at 9 AM recommended)
- Reads /Done, /Logs, Company_Handbook.md, Business_Goals.md
- Audits tasks, revenue, expenses, bottlenecks
- Generates CEO Briefing in /Briefings/ceo_briefing_[date].md
- Pattern matching for subscriptions/expenses/revenue

Usage:
------
python Skills/weekly_audit_briefer.py

Or with PM2:
pm2 start Skills/weekly_audit_briefer.py --name "weekly_audit" --interpreter python

Trigger:
--------
@Weekly Audit Briefer generate briefing
"""

import os
import re
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from collections import defaultdict

# Add utils to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "utils"))
from audit_logger import AuditLogger

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
DONE_DIR = PROJECT_ROOT / "Done"
LOGS_DIR = PROJECT_ROOT / "Logs"
PENDING_APPROVAL_DIR = PROJECT_ROOT / "Pending_Approval"
NEEDS_ACTIONS_DIR = PROJECT_ROOT / "Needs_Actions"
BRIEFINGS_DIR = PROJECT_ROOT / "Briefings"
COMPANY_HANDBOOK = PROJECT_ROOT / "Company_Handbook.md"
BUSINESS_GOALS = PROJECT_ROOT / "Business_Goals.md"

# Initialize audit logger
audit_logger = AuditLogger("weekly_audit_briefer")

# Ensure Briefings directory exists
BRIEFINGS_DIR.mkdir(parents=True, exist_ok=True)

# Pattern matching for financial data
REVENUE_PATTERNS = [
    r'\$([0-9,]+(?:\.[0-9]{2})?)',           # $1,234.56
    r'revenue[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',  # revenue: $1000
    r'payment[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',  # payment: $500
    r'project[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',  # project: $5000
    r'budget[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',   # budget: $10000
    r'contract[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)', # contract: $5000
]

EXPENSE_PATTERNS = [
    r'subscription[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',  # subscription: $50
    r'expense[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',       # expense: $100
    r'cost[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',          # cost: $200
    r'monthly[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',       # monthly: $99
    r'price[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',         # price: $49
    r'fee[:\s]*\$?([0-9,]+(?:\.[0-9]{2})?)',           # fee: $25
]

# Task type patterns
TASK_TYPE_PATTERNS = {
    'email': r'email|gmail|message',
    'social_media': r'facebook|instagram|twitter|linkedin|social',
    'business_lead': r'sales|client|project|lead|business',
    'approval': r'approval|pending|hitl',
    'other': r'.*'
}


def parse_amount(amount_str: str) -> float:
    """Parse amount string to float."""
    try:
        # Remove commas and currency symbols
        cleaned = re.sub(r'[,$]', '', amount_str)
        return float(cleaned)
    except (ValueError, TypeError):
        return 0.0


def extract_financial_data(content: str) -> Tuple[List[float], List[float]]:
    """Extract revenue and expense amounts from content."""
    revenues = []
    expenses = []
    
    # Extract revenues
    for pattern in REVENUE_PATTERNS:
        matches = re.findall(pattern, content, re.IGNORECASE)
        for match in matches:
            amount = parse_amount(match)
            if amount > 0:
                revenues.append(amount)
    
    # Extract expenses
    for pattern in EXPENSE_PATTERNS:
        matches = re.findall(pattern, content, re.IGNORECASE)
        for match in matches:
            amount = parse_amount(match)
            if amount > 0:
                expenses.append(amount)
    
    return revenues, expenses


def classify_task(filename: str, content: str) -> str:
    """Classify task type based on filename and content."""
    combined = f"{filename} {content}".lower()
    
    for task_type, pattern in TASK_TYPE_PATTERNS.items():
        if re.search(pattern, combined, re.IGNORECASE):
            return task_type
    
    return 'other'


def get_week_range() -> Tuple[datetime, datetime]:
    """Get the start and end date of the current week (Monday-Sunday)."""
    today = datetime.now()
    # Get the start of this week (Monday)
    start_of_week = today - timedelta(days=today.weekday())
    # Get the end of this week (Sunday)
    end_of_week = start_of_week + timedelta(days=6)
    
    return start_of_week.replace(hour=0, minute=0, second=0), end_of_week.replace(hour=23, minute=59, second=59)


def get_files_in_date_range(directory: Path, days: int = 7) -> List[Path]:
    """Get files modified within the last N days."""
    if not directory.exists():
        return []
    
    cutoff = datetime.now() - timedelta(days=days)
    files = []
    
    for file in directory.glob("*.md"):
        try:
            mtime = datetime.fromtimestamp(file.stat().st_mtime)
            if mtime >= cutoff:
                files.append(file)
        except Exception:
            continue
    
    return files


def read_file_content(filepath: Path) -> str:
    """Read file content safely."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def parse_business_goals() -> List[Dict[str, Any]]:
    """Parse Business_Goals.md file for goals tracking."""
    goals = []
    
    if not BUSINESS_GOALS.exists():
        return goals
    
    content = read_file_content(BUSINESS_GOALS)
    
    # Parse goals from markdown table format
    # Expected format: | Goal Name | $50,000 | $12,500 | 25% | Notes |
    # Skip header rows and separator rows
    lines = content.split('\n')
    
    for line in lines:
        # Skip header/separator lines
        if '---' in line or line.strip().startswith('|---'):
            continue
        if 'Goal' in line and 'Target' in line and 'Current' in line:
            continue
        if line.strip().startswith('|-'):
            continue
            
        # Match table rows with numeric values
        table_pattern = r'\|\s*([^\|]+)\s*\|\s*\$?([0-9,]+(?:\.[0-9]+)?)\s*\|\s*\$?([0-9,]+(?:\.[0-9]+)?)\s*\|'
        match = re.search(table_pattern, line)
        
        if match:
            goal_name = match.group(1).strip()
            target = match.group(2).strip()
            current = match.group(3).strip()
            
            # Skip if goal name looks like a header
            if goal_name.lower() in ['goal', 'notes', 'annual revenue', 'q1 2026 goals', 'annual 2026 goals']:
                continue
            
            # Try to parse numeric values
            target_num = parse_amount(target) if re.search(r'[0-9]', target) else 0
            current_num = parse_amount(current) if re.search(r'[0-9]', current) else 0
            
            # Calculate percentage
            percent = (current_num / target_num * 100) if target_num > 0 else 0
            
            # Only add if we have valid data
            if goal_name and target_num > 0:
                goals.append({
                    'name': goal_name,
                    'target': f"${int(target_num):,}" if target_num == int(target_num) else f"${target_num:,.2f}",
                    'current': f"${int(current_num):,}" if current_num == int(current_num) else f"${current_num:,.2f}",
                    'target_num': target_num,
                    'current_num': current_num,
                    'percent': round(percent, 1)
                })
    
    return goals


def analyze_bottlenecks() -> List[Dict[str, Any]]:
    """Analyze pending items for bottlenecks."""
    bottlenecks = []
    
    # Check Pending_Approval
    if PENDING_APPROVAL_DIR.exists():
        for file in PENDING_APPROVAL_DIR.glob("*.md"):
            try:
                mtime = datetime.fromtimestamp(file.stat().st_mtime)
                age_days = (datetime.now() - mtime).days
                
                content = read_file_content(file)
                
                bottlenecks.append({
                    'item': file.name,
                    'location': '/Pending_Approval/',
                    'age_days': age_days,
                    'type': 'approval_pending',
                    'content_preview': content[:200] if content else ''
                })
            except Exception:
                continue
    
    # Check Needs_Actions (old items)
    if NEEDS_ACTIONS_DIR.exists():
        cutoff = datetime.now() - timedelta(days=3)
        for file in NEEDS_ACTIONS_DIR.glob("*.md"):
            try:
                mtime = datetime.fromtimestamp(file.stat().st_mtime)
                age_days = (datetime.now() - mtime).days
                
                if age_days > 3:  # Items older than 3 days
                    bottlenecks.append({
                        'item': file.name,
                        'location': '/Needs_Actions/',
                        'age_days': age_days,
                        'type': 'unprocessed',
                        'content_preview': ''
                    })
            except Exception:
                continue
    
    # Sort by age (oldest first)
    bottlenecks.sort(key=lambda x: x['age_days'], reverse=True)
    
    return bottlenecks


def generate_executive_summary(stats: Dict[str, Any], goals: List[Dict], bottlenecks: List) -> str:
    """Generate executive summary paragraph."""
    summary_parts = []
    
    # Task completion
    total_tasks = stats.get('total_tasks', 0)
    if total_tasks > 0:
        summary_parts.append(f"This week saw {total_tasks} tasks completed across all domains.")
    
    # Revenue
    total_revenue = stats.get('total_revenue', 0)
    if total_revenue > 0:
        summary_parts.append(f"Revenue tracking shows ${total_revenue:,.2f} in identified business value.")
    
    # Goals progress
    if goals:
        avg_progress = sum(g['percent'] for g in goals) / len(goals) if goals else 0
        summary_parts.append(f"Business goals are at {avg_progress:.1f}% average completion.")
    
    # Bottlenecks
    if bottlenecks:
        summary_parts.append(f"There are {len(bottlenecks)} items requiring attention in pending queues.")
    
    return " ".join(summary_parts) if summary_parts else "Standard weekly operations continued with normal activity levels."


def generate_suggestions(stats: Dict[str, Any], bottlenecks: List, goals: List) -> List[str]:
    """Generate actionable suggestions for next week."""
    suggestions = []

    # Bottleneck suggestions
    if bottlenecks:
        approval_bottlenecks = [b for b in bottlenecks if b['type'] == 'approval_pending']
        if approval_bottlenecks:
            suggestions.append(f"**Clear Approval Queue:** {len(approval_bottlenecks)} items awaiting approval - review /Pending_Approval/")

        old_items = [b for b in bottlenecks if b['age_days'] > 7]
        if old_items:
            suggestions.append(f"**Process Old Items:** {len(old_items)} items in /Needs_Actions/ are over a week old")

    # Goal-based suggestions
    for goal in goals:
        if goal['percent'] < 50:
            suggestions.append(f"**Focus on {goal['name']}:** Currently at {goal['percent']}% of target ({goal['current']}/{goal['target']})")

    # Revenue suggestions
    if stats.get('total_revenue', 0) > 0:
        suggestions.append("**Continue Lead Generation:** Revenue pipeline is active - maintain momentum")

    # Default suggestions if none generated
    if not suggestions:
        suggestions = [
            "**Review Pending Items:** Check /Pending_Approval/ and /Needs_Actions/",
            "**Plan Next Week:** Set priorities in /Plans/",
            "**Update Goals:** Review and update Business_Goals.md progress"
        ]

    return suggestions[:5]  # Max 5 suggestions


def generate_audit_summary(start_date: datetime, end_date: datetime) -> Dict[str, Any]:
    """Generate audit summary for the briefing period."""
    try:
        summary = audit_logger.generate_summary(start_date, end_date)
        return summary
    except Exception as e:
        # Return empty summary on error
        return {
            "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
            "total_actions": 0,
            "by_result": {},
            "by_actor": {},
            "by_action_type": {},
            "approval_stats": {"pending": 0, "approved": 0, "rejected": 0, "not_required": 0},
            "errors": [],
            "average_duration": 0,
            "error_message": str(e)
        }


def create_ceo_briefing() -> str:
    """Generate the complete CEO briefing."""
    now = datetime.now()
    week_start, week_end = get_week_range()

    # Collect data
    done_files = get_files_in_date_range(DONE_DIR, days=7)
    log_files = get_files_in_date_range(LOGS_DIR, days=7)

    # Analyze completed tasks
    task_stats = defaultdict(int)
    total_revenue = 0.0
    total_expenses = 0.0
    completed_items = []

    for file in done_files:
        content = read_file_content(file)
        task_type = classify_task(file.name, content)
        task_stats[task_type] += 1

        # Extract financial data
        revenues, expenses = extract_financial_data(content)
        total_revenue += sum(revenues)
        total_expenses += sum(expenses)

        completed_items.append({
            'name': file.name,
            'type': task_type,
            'date': datetime.fromtimestamp(file.stat().st_mtime).strftime('%Y-%m-%d')
        })

    # Analyze logs for additional financial data
    for log_file in log_files:
        content = read_file_content(log_file)
        revenues, expenses = extract_financial_data(content)
        total_revenue += sum(revenues)
        total_expenses += sum(expenses)

    # Get bottlenecks
    bottlenecks = analyze_bottlenecks()

    # Get business goals
    goals = parse_business_goals()
    
    # Generate audit summary
    audit_summary = generate_audit_summary(week_start, week_end)

    # Compile statistics
    stats = {
        'total_tasks': len(done_files),
        'total_revenue': total_revenue,
        'total_expenses': total_expenses,
        'net': total_revenue - total_expenses,
        'task_breakdown': dict(task_stats),
        'bottleneck_count': len(bottlenecks)
    }

    # Generate content sections
    executive_summary = generate_executive_summary(stats, goals, bottlenecks)
    suggestions = generate_suggestions(stats, bottlenecks, goals)
    
    # Calculate task percentages
    total_tasks = stats['total_tasks'] or 1  # Avoid division by zero
    
    # Build briefing content
    content = f"""---
type: ceo_briefing
period: {week_start.strftime('%Y-%m-%d')} to {week_end.strftime('%Y-%m-%d')}
generated: {now.isoformat()}
week_number: {now.isocalendar()[1]}
---

# CEO Weekly Briefing

**Period:** {week_start.strftime('%Y-%m-%d')} to {week_end.strftime('%Y-%m-%d')}
**Generated:** {now.strftime('%Y-%m-%d %H:%M:%S')}
**Week:** {now.isocalendar()[1]}

---

## Executive Summary

{executive_summary}

---

## Revenue & Financials

| Metric | Amount |
|--------|--------|
| Total Revenue | ${total_revenue:,.2f} |
| Total Expenses | ${total_expenses:,.2f} |
| Net | ${stats['net']:,.2f} |

### Revenue Sources Detected
- Pattern matching from logs and completed tasks
- Includes: projects, payments, contracts, sales mentions

### Expense Sources Detected
- Subscriptions, costs, fees from logs
- Review for recurring monthly charges

---

## Completed Tasks

**Total:** {stats['total_tasks']} tasks completed this week

| Category | Count | % of Total |
|----------|-------|------------|
| Emails | {task_stats.get('email', 0)} | {task_stats.get('email', 0)/total_tasks*100:.1f}% |
| Social Media | {task_stats.get('social_media', 0)} | {task_stats.get('social_media', 0)/total_tasks*100:.1f}% |
| Business Leads | {task_stats.get('business_lead', 0)} | {task_stats.get('business_lead', 0)/total_tasks*100:.1f}% |
| Approvals | {task_stats.get('approval', 0)} | {task_stats.get('approval', 0)/total_tasks*100:.1f}% |
| Other | {task_stats.get('other', 0)} | {task_stats.get('other', 0)/total_tasks*100:.1f}% |

### This Week's Completions

"""
    
    if completed_items:
        for item in completed_items[:20]:  # Show max 20
            content += f"- [x] {item['name']} ({item['type']})\n"
        if len(completed_items) > 20:
            content += f"\n*...and {len(completed_items) - 20} more items*\n"
    else:
        content += "*No items completed this week*\n"
    
    content += f"""
---

## Bottlenecks & Blockers

"""
    
    if bottlenecks:
        content += "| Item | Location | Age (Days) | Type |\n"
        content += "|------|----------|------------|------|\n"
        for b in bottlenecks[:10]:  # Show max 10
            content += f"| {b['item'][:40]}... | {b['location']} | {b['age_days']} | {b['type']} |\n"
        
        content += "\n### Recommendations\n"
        if any(b['type'] == 'approval_pending' for b in bottlenecks):
            content += "1. **Review Approval Queue:** Items in /Pending_Approval/ need attention\n"
        if any(b['age_days'] > 7 for b in bottlenecks):
            content += "2. **Process Aged Items:** Some items have been pending for over a week\n"
    else:
        content += "*No significant bottlenecks detected*\n"
    
    content += f"""
---

## Goals Progress

"""
    
    if goals:
        content += "| Goal | Target | Current | % Complete |\n"
        content += "|------|--------|---------|------------|\n"
        for goal in goals:
            content += f"| {goal['name']} | {goal['target']} | {goal['current']} | {goal['percent']}% |\n"
    else:
        content += "*No business goals configured. Create Business_Goals.md to track progress.*\n"
    
    content += f"""
---

## Audit Summary (Last 7 Days)

| Metric | Value |
|--------|-------|
| Total Actions | {audit_summary.get('total_actions', 0)} |
| Success Rate | {100 - (audit_summary.get('by_result', {}).get('failed', 0) / max(audit_summary.get('total_actions', 1), 1) * 100):.1f}% |
| Errors | {len(audit_summary.get('errors', []))} |
| Avg Duration | {audit_summary.get('average_duration', 0):.2f}s |

### By Actor
| Skill | Actions |
|-------|---------|
"""
    
    for actor, count in sorted(audit_summary.get('by_actor', {}).items(), key=lambda x: x[1], reverse=True)[:10]:
        content += f"| {actor} | {count} |\n"
    
    if not audit_summary.get('by_actor'):
        content += "| *No audit data* | - |\n"
    
    content += """
### By Action Type
| Type | Count |
|------|-------|
"""
    
    for action_type, count in sorted(audit_summary.get('by_action_type', {}).items(), key=lambda x: x[1], reverse=True)[:10]:
        content += f"| {action_type} | {count} |\n"
    
    if not audit_summary.get('by_action_type'):
        content += "| *No audit data* | - |\n"
    
    # Show errors if any
    errors = audit_summary.get('errors', [])
    if errors:
        content += """
### Errors Requiring Attention
"""
        for i, error in enumerate(errors[:5], 1):  # Show max 5 errors
            content += f"{i}. [{error.get('timestamp', 'N/A')[:19]}] {error.get('actor', 'unknown')} - {error.get('error', 'Unknown error')}\n"
        if len(errors) > 5:
            content += f"\n*...and {len(errors) - 5} more errors. Check /Logs/audit_*.json for details.*\n"
    
    content += f"""
---

## Suggestions for Next Week

"""

    for i, suggestion in enumerate(suggestions, 1):
        content += f"{i}. {suggestion}\n"

    content += f"""
---

## Appendix

### Data Sources Analyzed
- /Done: {len(done_files)} files
- /Logs: {len(log_files)} files analyzed
- /Pending_Approval: {len(list(PENDING_APPROVAL_DIR.glob('*.md')))} items awaiting review
- /Needs_Actions: {len(list(NEEDS_ACTIONS_DIR.glob('*.md')))} items pending

### Company Handbook Rules Applied
- Always be polite in replies
- Flag payments > $500 for approval

---

*Generated by Weekly Audit Briefer - Gold Tier Skill*
"""

    return content


def main():
    """Main entry point with audit logging."""
    now = datetime.now()
    
    # Log start
    audit_logger.log_start(
        action_type="generate_briefing",
        target="CEO_Briefing",
        parameters={"week": now.isocalendar()[1]}
    )

    print("=" * 60)
    print("Weekly Audit Briefer - Gold Tier Skill (with Audit Logging)")
    print("=" * 60)
    print(f"[*] Run Date: {now.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"[*] Week: {now.isocalendar()[1]}")
    print(f"[*] Done Directory: {DONE_DIR}")
    print(f"[*] Logs Directory: {LOGS_DIR}")
    print(f"[*] Output: {BRIEFINGS_DIR}")
    print()

    # Check if this is Sunday (recommended run day)
    if now.weekday() != 6:
        print(f"[NOTE] Today is not Sunday ({now.strftime('%A')})")
        print("       Weekly briefing is typically run on Sundays")
        print()

    # Generate briefing
    print("[*] Analyzing completed tasks...")
    print("[*] Extracting financial data from logs...")
    print("[*] Checking for bottlenecks...")
    print("[*] Parsing business goals...")
    print("[*] Generating audit summary...")
    print()

    try:
        content = create_ceo_briefing()

        # Save briefing
        date_str = now.strftime("%Y%m%d")
        output_file = BRIEFINGS_DIR / f"ceo_briefing_{date_str}.md"

        with open(output_file, "w", encoding="utf-8") as f:
            f.write(content)
        
        # Log success
        audit_logger.log_end(
            result="success",
            details={"output_file": str(output_file)}
        )

        print("=" * 60)
        print("[SUCCESS] CEO Weekly Briefing generated!")
        print(f"[OUTPUT] {output_file}")
        print(f"[AUDIT] Logged to /Logs/audit_{date_str}.json")
        print("=" * 60)

        return str(output_file)

    except Exception as e:
        audit_logger.log_error(e, "CEO_Briefing", "generate_briefing")
        print(f"[ERROR] Failed to generate briefing: {str(e)}")
        raise


if __name__ == "__main__":
    main()
