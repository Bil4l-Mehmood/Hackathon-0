#!/bin/bash
# Weekly Audit Briefer Scheduler - Gold Tier (Bash)
# ==================================================
# Runs weekly on Sunday at 9:00 AM to generate CEO briefing
# Writes briefing to /Briefings/ceo_briefing_[date].md
#
# Setup (Linux/Mac cron):
# ------------------------
# 1. Make script executable:
#    chmod +x schedulers/weekly_audit_briefer.sh
#
# 2. Edit crontab:
#    crontab -e
#
# 3. Add entry (runs every Sunday at 9 AM):
#    0 9 * * 0 /path/to/AI_Employee_Vault/schedulers/weekly_audit_briefer.sh
#
# 4. Verify:
#    crontab -l
#
# Test manually:
# --------------
# ./schedulers/weekly_audit_briefer.sh
# or
# python Skills/weekly_audit_briefer.py

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
SKILLS_DIR="$PROJECT_ROOT/Skills"
BRIEFINGS_DIR="$PROJECT_ROOT/Briefings"
PYTHON_CMD="python3"  # Or use "python" depending on your system

# Ensure Briefings directory exists
mkdir -p "$BRIEFINGS_DIR"

echo "=============================================="
echo "Weekly Audit Briefer Scheduler - Gold Tier"
echo "=============================================="
echo "Date: $(date)"
echo "Project Root: $PROJECT_ROOT"
echo

# Check if today is Sunday (0 = Sunday in date command)
DAY_OF_WEEK=$(date +%u)
if [ "$DAY_OF_WEEK" -eq 7 ]; then
    echo "[INFO] Today is Sunday - running weekly briefing"
else
    echo "[NOTE] Today is not Sunday (day $DAY_OF_WEEK)"
    echo "       Weekly briefing is typically run on Sundays"
fi
echo

# Run the briefing generator
SCRIPT_PATH="$SKILLS_DIR/weekly_audit_briefer.py"

if [ -f "$SCRIPT_PATH" ]; then
    echo "[*] Running Weekly Audit Briefer..."
    echo "[*] Script: $SCRIPT_PATH"
    echo
    
    cd "$PROJECT_ROOT"
    $PYTHON_CMD "$SCRIPT_PATH"
    EXIT_CODE=$?
    
    echo
    echo "[*] Checking for generated briefing..."
    
    # Find today's briefing file
    DATE_STR=$(date +%Y%m%d)
    BRIEFING_FILE="$BRIEFINGS_DIR/ceo_briefing_${DATE_STR}.md"
    
    if [ -f "$BRIEFING_FILE" ]; then
        echo "[SUCCESS] Briefing generated: $BRIEFING_FILE"
    else
        echo "[WARN] Briefing file not found at expected location"
        # List recent briefings
        echo "Recent briefings:"
        ls -lt "$BRIEFINGS_DIR"/ceo_briefing_*.md 2>/dev/null | head -3
    fi
else
    echo "[ERROR] Script not found: $SCRIPT_PATH"
    EXIT_CODE=1
fi

echo
echo "=============================================="

exit $EXIT_CODE
