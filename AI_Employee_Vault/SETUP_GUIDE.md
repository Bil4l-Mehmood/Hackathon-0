# AI Employee Vault - Complete Setup & Usage Guide

**Tier:** Silver  
**Last Updated:** February 27, 2026

---

## 📋 Table of Contents

1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Installation](#installation)
4. [Watchers Setup](#watchers-setup)
5. [Skills Setup](#skills-setup)
6. [MCP Server Setup](#mcp-server-setup)
7. [Folder Structure](#folder-structure)
8. [Workflow Diagram](#workflow-diagram)
9. [Testing](#testing)
10. [Production Deployment (PM2)](#production-deployment-pm2)
11. [Troubleshooting](#troubleshooting)

---

## Overview

AI Employee Vault is a local-first personal AI employee system that monitors multiple channels (Gmail, LinkedIn, WhatsApp, File System) and automatically processes business leads with Human-In-The-Loop (HITL) approval workflow.

### Components

| Component | Purpose | Interval |
|-----------|---------|----------|
| **File System Watcher** | Monitors Inbox folder for new files | Real-time |
| **Gmail Watcher** | Monitors Gmail for important emails | 120 seconds |
| **LinkedIn Watcher** | Monitors LinkedIn for business leads | 60 seconds |
| **WhatsApp Watcher** | Monitors WhatsApp for important messages | 30 seconds |
| **Auto LinkedIn Poster** | Creates LinkedIn posts from leads | On-demand / 300 seconds |
| **Email MCP Server** | Draft and send emails with HITL approval | On-demand |

---

## Prerequisites

### Software Required

- **Python 3.10+** - [Download](https://www.python.org/downloads/)
- **Node.js 18+** - [Download](https://nodejs.org/)
- **Git** (optional) - [Download](https://git-scm.com/)

### Google API Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select existing
3. Enable APIs:
   - Gmail API
   - Google Drive API (optional)
4. Create OAuth 2.0 credentials
5. Download `credentials.json`
6. Place in project root: `C:\Users\LEnovo\Desktop\Hackathona 0\credentials.json`

---

## Installation

### Step 1: Install Python Dependencies

```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"

# Install Python packages
pip install watchdog playwright google-auth google-auth-oauthlib google-api-python-client

# Install Playwright browsers
playwright install
```

### Step 2: Install Node.js Dependencies

```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault\mcp_servers\email-mcp"
npm install
```

### Step 3: Verify Installation

```bash
# Check Python packages
pip list | findstr watchdog
pip list | findstr playwright
pip list | findstr google

# Check Node.js
node --version
npm --version
```

---

## Watchers Setup

### 1. File System Watcher

**Purpose:** Monitors `/Inbox` folder and copies new files to `/Needs_Actions` with metadata.

**Run:**
```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"
python watchers\filesystem_watcher.py
```

**Test:**
1. Drop any file in `Inbox/` folder
2. Check `Needs_Actions/` for copied file with `FILE_` prefix
3. Metadata `.md` file will be auto-created

**Output:**
- File copied to: `Needs_Actions/FILE_<filename>`
- Metadata created: `Needs_Actions/FILE_<filename>_metadata.md`

---

### 2. Gmail Watcher

**Purpose:** Monitors Gmail for unread emails with keywords: `urgent`, `invoice`, `payment`, `sales`

**Run:**
```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"
python watchers\gmail_watcher.py
```

**First Run:**
1. Browser will open automatically
2. Login with Google account
3. Grant permissions
4. `token.json` will be saved for future runs

**Test:**
1. Send yourself an email with subject containing "urgent" or "invoice"
2. Mark email as unread
3. Wait 120 seconds (or restart watcher)
4. Check `Needs_Actions/` folder for generated `.md` file

**Configuration:**
- Check interval: 120 seconds
- Keywords: `urgent`, `invoice`, `payment`, `sales`
- Priority: Auto-assigned based on keywords

---

### 3. LinkedIn Watcher

**Purpose:** Monitors LinkedIn notifications and messages for business leads

**Run:**
```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"
python watchers\linkedin_watcher.py
```

**First Run:**
1. Browser opens with LinkedIn
2. Login to LinkedIn
3. Session saved to `session/linkedin/`

**Test:**
1. Have someone send a LinkedIn message with "project" or "client"
2. Wait 60 seconds
3. Check `Needs_Actions/` folder

**Configuration:**
- Check interval: 60 seconds
- Keywords: `sales`, `client`, `project`

---

### 4. WhatsApp Watcher

**Purpose:** Monitors WhatsApp Web for important messages

**Run:**
```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"
python watchers\whatsapp_watcher.py
```

**First Run:**
1. Browser opens with WhatsApp Web
2. Scan QR code to login
3. Session saved to `session/whatsapp/`

**Test:**
1. Receive a WhatsApp message with "urgent" or "invoice"
2. Wait 30 seconds
3. Check `Needs_Actions/` folder

**Configuration:**
- Check interval: 30 seconds
- Keywords: `urgent`, `invoice`, `payment`, `sales`

---

## Skills Setup

### Auto LinkedIn Poster

**Purpose:** Automatically creates LinkedIn post drafts from sales/business leads

**Run Manually:**
```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"
python skills\auto_linkedin_poster.py
```

**How It Works:**
1. Scans `Needs_Actions/` for files with keywords
2. Extracts service/benefit information
3. Generates professional LinkedIn post
4. Saves draft to `Pending_Approval/` for HITL review

**Test:**
1. Create a file in `Needs_Actions/` with sales content
2. Run the script
3. Check `Pending_Approval/` for draft post

**Output Format:**
```markdown
---
type: linkedin_post_draft
source: [original_file]
created: [timestamp]
status: pending_approval
keywords: [matched keywords]
---

# LinkedIn Post Draft

## Draft Content
Excited to offer our services for your business needs! DM for more.

#Business #Services #Professional
```

---

## MCP Server Setup

### Email MCP Server

**Purpose:** Draft and send emails with HITL approval workflow

**Run:**
```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault\mcp_servers\email-mcp"
node index.js
```

**Capabilities:**

| Function | Description |
|----------|-------------|
| `draft_email` | Create email draft, save to `/Plans/` |
| `send_email` | Send email (requires HITL approval) |
| `list_drafts` | List all pending drafts |
| `approve_draft` | Move draft to `/Pending_Approval/` |

**Test:**
1. Place `credentials.json` in project root
2. Run the server
3. Use MCP client to call functions
4. Check `/Plans/` for drafts

---

## Folder Structure

```
AI_Employee_Vault/
├── Inbox/                  # Drop files here for processing
├── Needs_Actions/          # Auto-processed items with metadata
├── Plans/                  # Draft content (emails, posts)
├── Pending_Approval/       # Awaiting HITL review
├── Approved/               # Approved content
├── Rejected/               # Rejected content with reasons
├── Done/                   # Completed tasks
├── Logs/                   # System logs
├── session/                # Saved browser sessions
│   ├── linkedin/
│   └── whatsapp/
├── watchers/               # Monitoring scripts
│   ├── filesystem_watcher.py
│   ├── gmail_watcher.py
│   ├── linkedin_watcher.py
│   └── whatsapp_watcher.py
├── skills/                 # AI skills
│   ├── auto_linkedin_poster.py
│   └── hitl_approval_handler.py
├── mcp_servers/            # MCP servers
│   └── email-mcp/
├── credentials.json        # Google OAuth credentials
└── Company_Handbook.md     # Company rules & guidelines
```

---

## Workflow Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                        INPUT CHANNELS                           │
├─────────────┬─────────────┬─────────────┬─────────────────────┤
│   Gmail     │  LinkedIn   │  WhatsApp   │    File System      │
│  Watcher    │   Watcher   │   Watcher   │      Watcher        │
└──────┬──────┴──────┬──────┴──────┬──────┴──────────┬──────────┘
       │             │             │                 │
       ▼             ▼             ▼                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                   NEEDS_ACTIONS/ (Processing Queue)             │
│   - Auto-generated .md files with YAML frontmatter              │
│   - Priority assigned (high/medium/normal)                      │
│   - Keywords tagged                                             │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                      AUTO LINKEDIN POSTER                       │
│   - Scans Needs_Actions for sales/business leads                │
│   - Generates professional LinkedIn posts                       │
│   - Saves to Pending_Approval/ for HITL                         │
└─────────────────────────────────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                  PENDING_APPROVAL/ (HITL Queue)                 │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │  Human Review Required:                                  │   │
│   │  ✓ Review content for accuracy                           │   │
│   │  ✓ Verify tone (Company Handbook)                        │   │
│   │  ✓ Approve → Move to Approved/                           │   │
│   │  ✓ Reject → Move to Rejected/ with reason                │   │
│   └─────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                               │
               ┌───────────────┴───────────────┐
               ▼                               ▼
        ┌─────────────┐                 ┌─────────────┐
        │  Approved/  │                 │  Rejected/  │
        │  Publish    │                 │  Archive    │
        └─────────────┘                 └─────────────┘
```

---

## Testing

### Quick Test Commands

```bash
# 1. Test File System Watcher
echo "Test content" > "Inbox\test_file.txt"
# Check: Needs_Actions/FILE_test_file.txt

# 2. Test Gmail Watcher
# Send email with subject "URGENT: Invoice Payment"
# Mark as unread, wait 120 seconds
# Check: Needs_Actions/gmail_*.md

# 3. Test LinkedIn Poster
python skills\auto_linkedin_poster.py
# Check: Pending_Approval/linkedin_post_*.md

# 4. Test Email MCP
node mcp_servers\email-mcp\index.js
# Use MCP client to call draft_email function
```

### Test Data Generator

Create test file in `Needs_Actions/`:

```markdown
---
type: email
from: client@example.com
subject: Sales Opportunity - New Project
priority: high
---

# Sales Lead

Client is interested in our services for their upcoming project.
Budget: $5000
Timeline: 2 weeks

Action required: Schedule meeting
```

---

## Production Deployment (PM2)

### Install PM2

```bash
npm install -g pm2
```

### Start All Watchers

```bash
cd "C:\Users\LEnovo\Desktop\Hackathona 0\AI_Employee_Vault"

# File System Watcher
pm2 start watchers\filesystem_watcher.py --name "fs_watcher" --interpreter python

# Gmail Watcher (120s interval)
pm2 start watchers\gmail_watcher.py --name "gmail_watcher" --interpreter python

# LinkedIn Watcher (60s interval)
pm2 start watchers\linkedin_watcher.py --name "linkedin_watcher" --interpreter python

# WhatsApp Watcher (30s interval)
pm2 start watchers\whatsapp_watcher.py --name "whatsapp_watcher" --interpreter python

# Auto LinkedIn Poster (every 5 minutes)
pm2 start skills\auto_linkedin_poster.py --name "linkedin_poster" --interpreter python --cron "*/5 * * * *"
```

### PM2 Commands

```bash
# Check status
pm2 status

# View logs
pm2 logs

# View specific logs
pm2 logs gmail_watcher

# Restart a watcher
pm2 restart gmail_watcher

# Stop all
pm2 stop all

# Delete all
pm2 delete all

# Save process list
pm2 save

# Restart on reboot
pm2 startup
```

---

## Troubleshooting

### Common Issues

#### 1. Gmail Watcher - Authentication Failed

**Error:** `credentials.json not found`

**Solution:**
```bash
# Copy client secret to credentials.json
copy "AI_Employee_Vault\client_secret_*.json" "credentials.json"
```

#### 2. Playwright Browser Issues

**Error:** `Browser not found` or `Executable doesn't exist`

**Solution:**
```bash
playwright install
playwright install chromium
```

#### 3. LinkedIn/WhatsApp Selectors Not Working

**Issue:** Website structure changed

**Solution:** Update CSS selectors in watcher scripts:
- Check browser console for correct selectors
- Update `query_selector` calls in watcher files

#### 4. Permission Denied Errors

**Error:** `PermissionError: [WinError 5]`

**Solution:**
- Run terminal as Administrator
- Check folder permissions
- Ensure no other process is locking files

#### 5. Token Expired (Gmail)

**Error:** `Token expired` or `Invalid grant`

**Solution:**
```bash
# Delete old token
del "watchers\token.json"

# Re-run Gmail watcher to re-authenticate
python watchers\gmail_watcher.py
```

#### 6. Watcher Not Detecting New Files

**Issue:** File system watcher not triggering

**Solution:**
- Ensure file is fully written before dropping
- Check if `.swp` or temp files are being created
- Restart watcher: `Ctrl+C` then run again

---

## Quick Reference

### Start All Watchers (Development)

```bash
# Terminal 1
python watchers\filesystem_watcher.py

# Terminal 2
python watchers\gmail_watcher.py

# Terminal 3
python watchers\linkedin_watcher.py

# Terminal 4
python watchers\whatsapp_watcher.py

# Terminal 5 (for LinkedIn Poster - manual)
python skills\auto_linkedin_poster.py
```

### Start All Watchers (Production with PM2)

```bash
pm2 start watchers\filesystem_watcher.py --name "fs_watcher" --interpreter python
pm2 start watchers\gmail_watcher.py --name "gmail_watcher" --interpreter python
pm2 start watchers\linkedin_watcher.py --name "linkedin_watcher" --interpreter python
pm2 start watchers\whatsapp_watcher.py --name "whatsapp_watcher" --interpreter python
pm2 start skills\auto_linkedin_poster.py --name "linkedin_poster" --interpreter python --cron "*/5 * * * *"
```

### Check Status

```bash
pm2 status
pm2 logs
```

---

## Company Handbook Rules

1. **Always be polite in replies**
2. **Flag payments > $500 for approval**

---

## Support

For issues or questions:
1. Check `Logs/` folder for error messages
2. Review this guide's Troubleshooting section
3. Check watcher-specific comments in source files

---

**Version:** 1.0  
**Tier:** Silver  
**License:** Internal Use Only
