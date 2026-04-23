# Cloud Deployment Guide - Platinum Tier
# =======================================
# Complete guide for deploying AI Employee Vault to cloud infrastructure
# Covers Oracle Cloud, AWS EC2, and Azure VM deployment

---

## Table of Contents

1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Oracle Cloud Deployment](#oracle-cloud-deployment)
4. [AWS EC2 Deployment](#aws-ec2-deployment)
5. [Azure VM Deployment](#azure-vm-deployment)
6. [Post-Deployment Setup](#post-deployment-setup)
7. [Git Sync Configuration](#git-sync-configuration)
8. [A2A Protocol Setup](#a2a-protocol-setup)
9. [Monitoring & Management](#monitoring--management)
10. [Troubleshooting](#troubleshooting)
11. [Security Best Practices](#security-best-practices)

---

## Overview

The Platinum tier deploys your AI Employee to a cloud VM for 24/7 operation. The cloud agent handles:

- **Email triage and draft replies** (requires local approval before sending)
- **Social media post drafting** (requires local approval before posting)
- **Health monitoring and auto-scaling**
- **A2A communication with local agent**
- **Vault synchronization via Git**

**Architecture:**
```
┌─────────────────────────────────────────────────────┐
│                   CLOUD VM (24/7)                   │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────┐ │
│  │ Cloud Agent  │  │  Watchers    │  │ Dashboard │ │
│  │ (Email, Soc) │  │ (Gmail, LI)  │  │ (Flask)   │ │
│  └──────┬───────┘  └──────┬───────┘  └─────┬─────┘ │
│         │                 │                 │       │
│         └─────────────────┼─────────────────┘       │
│                           │                         │
│                    ┌──────▼──────┐                  │
│                    │   Git/Sync  │                  │
│                    └──────┬──────┘                  │
└───────────────────────────┼─────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────┐
│                   LOCAL MACHINE                     │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────┐ │
│  │ Local Agent  │  │  WhatsApp    │  │ Payments  │ │
│  │ (Approvals)  │  │  Session     │  │ Banking   │ │
│  └──────────────┘  └──────────────┘  └───────────┘ │
└─────────────────────────────────────────────────────┘
```

---

## Prerequisites

### Required Software

| Component | Purpose | Installation |
|-----------|---------|-------------|
| Cloud CLI | Deploy and manage VM | Oracle OCI, AWS CLI, or Azure CLI |
| SSH Keys | Secure VM access | `ssh-keygen -t rsa -b 2048` |
| Git | Vault synchronization | `git --version` |
| Python 3.13+ | Run deployment scripts | https://www.python.org/downloads/ |

### Cloud Provider Selection

| Provider | Free Tier | Best For | Script |
|----------|-----------|----------|--------|
| Oracle Cloud | Always Free (1 VM, 4 ARM cores) | Long-running, cost-effective | `deploy_oracle_cloud.sh` |
| AWS EC2 | 12 months free (t2.micro) | AWS ecosystem integration | `deploy_aws.sh` |
| Azure | 12 months free (B1s) | Microsoft ecosystem | `deploy_azure.ps1` |

---

## Oracle Cloud Deployment

### Step 1: Install OCI CLI

```bash
# Linux/Mac
bash -c "$(curl -L https://raw.githubusercontent.com/oracle/oci-cli/master/scripts/install/install.sh)"

# Windows (PowerShell)
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ((New-Object System.Net.WebClient).DownloadString('https://raw.githubusercontent.com/oracle/oci-cli/master/scripts/install/install.ps1'))"
```

### Step 2: Configure OCI CLI

```bash
oci setup config
# Follow prompts to enter:
# - User OCID
# - Tenancy OCID
# - Region (e.g., us-ashburn-1)
# - API key pair location
```

### Step 3: Deploy VM

```bash
cd AI_Employee_Vault/cloud_agent
chmod +x deploy_oracle_cloud.sh
./deploy_oracle_cloud.sh
```

The script will:
1. Create SSH key pair (if not exists)
2. Launch VM instance (Always Free tier)
3. Upload setup script
4. Install all dependencies
5. Configure systemd services
6. Start cloud agent and dashboard

**Expected output:**
```
==========================================
  AI Employee Vault - Oracle Cloud Deploy
==========================================

✓ OCI CLI is installed and configured
✓ VM instance created: ocid1.instance.oc1...
✓ Public IP: 129.146.123.45
✓ Setup script uploaded
✓ VM Setup Complete!

==========================================
  ✅ Deployment Complete!
==========================================
```

---

## AWS EC2 Deployment

### Step 1: Install AWS CLI

```bash
# Linux
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o "awscliv2.zip"
unzip awscliv2.zip
sudo ./aws/install

# Windows (MSI Installer)
# Download from: https://aws.amazon.com/cli/
```

### Step 2: Configure AWS CLI

```bash
aws configure
# Enter:
# - AWS Access Key ID
# - AWS Secret Access Key
# - Default region name (e.g., us-east-1)
# - Default output format (json)
```

### Step 3: Deploy VM

```bash
cd AI_Employee_Vault/cloud_agent
chmod +x deploy_aws.sh
./deploy_aws.sh
```

The script will:
1. Create Security Group with required ports (22, 5000, 8080)
2. Create SSH key pair in AWS
3. Launch t2.micro instance (free tier eligible)
4. Upload and run setup script
5. Configure systemd services

**AWS Free Tier Limits:**
- 750 hours/month of t2.micro (enough for one VM running 24/7)
- Valid for 12 months from account creation

---

## Azure VM Deployment

### Step 1: Install Azure CLI

```bash
# Windows (PowerShell)
Invoke-WebRequest -Uri https://aka.ms/installazurecliwindows -OutFile .\AzureCLI.msi; Start-Process msiexec.exe -Wait -ArgumentList '/I AzureCLI.msi /quiet'

# Linux
curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash
```

### Step 2: Login to Azure

```bash
az login
# Browser will open for authentication
```

### Step 3: Deploy VM

```powershell
cd AI_Employee_Vault\cloud_agent
.\deploy_azure.ps1
```

The script will:
1. Create Resource Group
2. Create Virtual Network and Subnet
3. Create Network Security Group (ports 22, 5000, 8080)
4. Create Public IP (static)
5. Launch Ubuntu VM (B1s size)
6. Upload and run setup script

**Azure Free Tier:**
- 750 hours/month of B1S VM (Windows or Linux)
- Valid for 12 months

---

## Post-Deployment Setup

### 1. Verify Services are Running

SSH into your VM:

```bash
# Oracle Cloud / AWS
ssh -i ~/.ssh/id_rsa ubuntu@<PUBLIC_IP>

# Azure
ssh -i ~/.ssh/id_rsa azureuser@<PUBLIC_IP>
```

Check services:

```bash
# Check systemd services
sudo systemctl status ai-employee-cloud
sudo systemctl status ai-employee-dashboard

# Check PM2 processes (if watchers are running)
pm2 status
pm2 logs
```

### 2. Access Web Dashboard

Open browser to: `http://<PUBLIC_IP>:5000`

Available pages:
- `/` - Main dashboard
- `/queue` - Needs Actions queue
- `/approvals` - Approve/reject workflow
- `/logs` - Audit log viewer
- `/ml` - ML classifier management
- `/llm` - LLM content generator

### 3. Configure Credentials

Upload credentials to the VM (NEVER commit these to Git):

```bash
# From your local machine
scp -i ~/.ssh/id_rsa credentials.json ubuntu@<PUBLIC_IP>:/opt/ai-employee-vault/
scp -i ~/.ssh/id_rsa .env ubuntu@<PUBLIC_IP>:/opt/ai-employee-vault/
```

On the VM, verify credentials are in place:

```bash
ls -la /opt/ai-employee-vault/credentials.json
ls -la /opt/ai-employee-vault/.env
```

### 4. Initialize Git Repository (Local)

```bash
cd AI_Employee_Vault
python cloud_agent/git_sync.py init-local
```

This will:
1. Initialize Git repository
2. Create `.gitignore` (excluding secrets)
3. Make initial commit

### 5. Create Remote Git Repository

Create a private repository on GitHub/GitLab:

```bash
# Example: GitHub
gh repo create ai-employee-vault --private
git remote add origin git@github.com:yourusername/ai-employee-vault.git
git push -u origin main
```

### 6. Initialize Cloud Git Sync

SSH into the VM and run:

```bash
ssh ubuntu@<PUBLIC_IP>
cd /opt/ai-employee-vault
python cloud_agent/git_sync.py init-cloud git@github.com:yourusername/ai-employee-vault.git
```

---

## Git Sync Configuration

### How Git Sync Works

The vault synchronizes between local and cloud via Git:

```
Local Machine                    Remote Git Repo                   Cloud VM
     │                                │                               │
     ├── git push ───────────────────►│                               │
     │                                ├─── git pull ─────────────────►│
     │                                │                               │
     │                                │◄────────── git push ──────────┤
     │◄───────── git pull ────────────┤                               │
```

### What Syncs

| File Type | Syncs? | Reason |
|-----------|--------|--------|
| Markdown files | ✅ Yes | Core vault data |
| Dashboard.md | ✅ Yes | Status updates |
| Business_Goals.md | ✅ Yes | Goals tracking |
| Plans/*.md | ✅ Yes | Draft content |
| Logs/*.log | ⚠️ Optional | Large files |
| credentials.json | ❌ No | Security risk |
| .env | ❌ No | Contains secrets |
| session/ | ❌ No | Browser cookies |
| node_modules/ | ❌ No | Large, regenerable |
| ml_model/*.pkl | ⚠️ Optional | Large file |

### Manual Sync

```bash
# From local or cloud
python cloud_agent/git_sync.py sync
```

### Automated Sync (Cron Job)

Set up automatic sync every 5 minutes:

```bash
# Add to crontab (crontab -e)
*/5 * * * * cd /opt/ai-employee-vault && python cloud_agent/git_sync.py sync >> /var/log/vault-sync.log 2>&1
```

---

## A2A Protocol Setup

The Agent-to-Agent (A2A) protocol enables direct communication between cloud and local agents without file-based handoffs.

### How A2A Works

```
Cloud Agent                          Local Agent
     │                                    │
     ├── draft_ready ────────────────────►│
     │    (Writes to /Signals/)           │
     │                                    │
     │◄──── approve_draft ────────────────┤
     │    (Local approves)                │
     │                                    │
     ├── health_alert ───────────────────►│
     │    (System warning)                │
```

### Message Types

**Cloud → Local:**
- `draft_ready` - Email/social draft ready for approval
- `health_alert` - System health warning
- `sync_request` - Request vault sync
- `error_report` - Error occurred
- `status_update` - Status change

**Local → Cloud:**
- `approve_draft` - Approve a draft
- `reject_draft` - Reject a draft
- `pause` - Pause cloud agent
- `resume` - Resume cloud agent
- `config_update` - Configuration change
- `shutdown` - Shutdown cloud agent

### Testing A2A

```bash
# From local machine
python cloud_agent/a2a_protocol.py send --from local --to cloud --type resume --data '{"reason": "Manual resume"}'

# Check messages
python cloud_agent/a2a_protocol.py check --agent local

# List all messages
python cloud_agent/a2a_protocol.py list

# Clear expired messages
python cloud_agent/a2a_protocol.py clear
```

### A2A Signal Directory

Messages are stored in `/Signals/` as JSON files:

```json
{
  "id": "a2a_local_cloud_20260405_120000_1234",
  "from": "local",
  "to": "cloud",
  "type": "approve_draft",
  "data": {
    "draft_file": "Plans/email_draft_123.md",
    "approved": true
  },
  "timestamp": "2026-04-05T12:00:00",
  "expires": "2026-04-05T13:00:00",
  "status": "pending"
}
```

---

## Monitoring & Management

### PM2 Process Management

All services run via PM2 for automatic restarts and monitoring:

```bash
# View all processes
pm2 status

# View logs
pm2 logs

# Restart all
pm2 restart all

# Restart specific watcher
pm2 restart gmail_watcher

# Monitor resource usage
pm2 monit
```

### Systemd Services

Core services run as systemd services:

```bash
# Check cloud agent
sudo systemctl status ai-employee-cloud

# Check dashboard
sudo systemctl status ai-employee-dashboard

# View logs
sudo journalctl -u ai-employee-cloud -f
sudo journalctl -u ai-employee-dashboard -f

# Restart services
sudo systemctl restart ai-employee-cloud
sudo systemctl restart ai-employee-dashboard
```

### Log Files

All logs are stored in `/opt/ai-employee-vault/Logs/`:

| Log File | Content |
|----------|---------|
| `audit_YYYYMMDD.json` | All agent actions |
| `error_*.log` | Error logs with stack traces |
| `auto_scale_log.json` | Auto-scaling events |
| `publish_log_*.json` | Publishing history |

### Health Check Endpoint

The cloud agent exposes a health check endpoint:

```bash
# From VM
curl http://localhost:5000/health

# Response
{
  "agent": "cloud",
  "status": "healthy",
  "timestamp": "2026-04-05T12:00:00",
  "checks": {
    "disk_space": true,
    "memory": true,
    "network": true,
    "processed_items": 42
  }
}
```

---

## Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| VM won't start | Check cloud provider console for errors |
| Can't SSH into VM | Verify security group/NSG allows port 22 |
| Dashboard not accessible | Check firewall allows port 5000 |
| Git sync fails | Verify SSH key has repo access |
| Credentials not working | Re-upload credentials.json and .env |
| Agent stops unexpectedly | Check logs: `pm2 logs` or `journalctl -u ai-employee-cloud` |

### Debug Commands

```bash
# Check if services are running
sudo systemctl status ai-employee-cloud
sudo systemctl status ai-employee-dashboard

# Check PM2 processes
pm2 status
pm2 logs

# Check disk space
df -h

# Check memory usage
free -h

# Check network connectivity
ping 8.8.8.8

# Check Python virtual environment
source /opt/ai-employee-vault/venv/bin/activate
python --version
pip list
```

### Reset Cloud Agent

If the cloud agent gets into a bad state:

```bash
# Stop services
sudo systemctl stop ai-employee-cloud
sudo systemctl stop ai-employee-dashboard

# Clear agent state
rm /opt/ai-employee-vault/Logs/cloud_state.json

# Restart services
sudo systemctl start ai-employee-cloud
sudo systemctl start ai-employee-dashboard
```

---

## Security Best Practices

### Credential Management

1. **NEVER commit secrets to Git**
   - `.gitignore` excludes: credentials.json, .env, session/, token.json
   - Use environment variables for API keys

2. **Rotate credentials regularly**
   - Google OAuth tokens: Every 30 days
   - API keys: Every 90 days

3. **Use separate credentials for cloud**
   - Don't share local OAuth tokens with cloud
   - Cloud should use service accounts where possible

### Network Security

1. **Restrict SSH access**
   - Oracle Cloud: Use SSH key only, disable password auth
   - AWS: Restrict SSH to your IP in Security Group
   - Azure: Use Network Security Group rules

2. **Use HTTPS in production**
   - Set up Let's Encrypt for dashboard
   - `sudo certbot --nginx -d yourdomain.com`

3. **Enable cloud provider firewalls**
   - Oracle Cloud: Virtual Cloud Network (VCN) security lists
   - AWS: Security Groups
   - Azure: Network Security Groups (NSG)

### Access Control

1. **Principle of least privilege**
   - Cloud agent: Draft-only, no final send
   - Local agent: Approvals and sensitive operations
   - Separate IAM roles for cloud vs local

2. **Audit all actions**
   - All actions logged to `/Logs/audit_*.json`
   - 90-day retention with auto-cleanup
   - Review logs weekly

---

## Cost Estimates

### Oracle Cloud (Always Free)

| Resource | Cost |
|----------|------|
| 1 VM (4 ARM cores, 24GB RAM) | $0 |
| 200 GB Block Volume | $0 |
| 10 TB/month outbound transfer | $0 |
| **Total** | **$0/month** |

### AWS EC2 (12 months free)

| Resource | Free Tier | After Free Tier |
|----------|-----------|-----------------|
| t2.micro (750 hrs/month) | $0 | ~$8.50/month |
| 30 GB EBS | $0 | ~$3/month |
| 100 GB outbound | $0 | ~$9/month |
| **Total** | **$0 (first year)** | **~$20.50/month** |

### Azure VM (12 months free)

| Resource | Free Tier | After Free Tier |
|----------|-----------|-----------------|
| B1S VM (750 hrs/month) | $0 | ~$11/month |
| 64 GB Managed Disk | $0 | ~$7/month |
| 100 GB outbound | $0 | ~$8.70/month |
| **Total** | **$0 (first year)** | **~$26.70/month** |

---

## Next Steps After Deployment

1. ✅ **Deploy VM** - Choose cloud provider and run deployment script
2. ✅ **Configure Git sync** - Initialize local and cloud git repos
3. ✅ **Test A2A protocol** - Send test messages between agents
4. ✅ **Verify services** - Check systemd and PM2 processes
5. ✅ **Access dashboard** - Open http://<PUBLIC_IP>:5000
6. ✅ **Start watchers** - PM2 start all watchers
7. ✅ **Monitor for 24 hours** - Ensure stability
8. ✅ **Document issues** - Update troubleshooting guide

---

**Version:** 1.0
**Last Updated:** April 5, 2026
**Tier:** Platinum (Cloud Deployment Complete)
