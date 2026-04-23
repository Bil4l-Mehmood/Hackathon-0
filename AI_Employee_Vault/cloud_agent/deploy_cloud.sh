#!/bin/bash
# Cloud VM Deployment Script - Platinum Tier
# ===========================================
# Deploys the AI Employee cloud agent to a cloud VM (Oracle/AWS/GCP).
# Sets up 24/7 operation with health monitoring and auto-restart.
#
# Usage:
#   chmod +x deploy_cloud.sh
#   ./deploy_cloud.sh [vm_ip] [ssh_key_path]
#
# Prerequisites:
# - Cloud VM running (Oracle Free Tier, AWS EC2, etc.)
# - SSH access configured
# - Git repository initialized

set -e

VM_IP="${1:-}"
SSH_KEY="${2:-~/.ssh/id_rsa}"
VM_USER="ubuntu"
PROJECT_NAME="ai-employee-vault"

echo "============================================"
echo "  AI Employee Cloud VM Deployment"
echo "============================================"

if [ -z "$VM_IP" ]; then
    echo "Usage: $0 <vm_ip> [ssh_key_path]"
    echo "Example: $0 129.146.12.34 ~/.ssh/id_rsa"
    exit 1
fi

echo "Deploying to: $VM_USER@$VM_IP"
echo "SSH Key: $SSH_KEY"
echo ""

# Step 1: Verify SSH connectivity
echo "[1/6] Verifying SSH connectivity..."
ssh -i "$SSH_KEY" -o ConnectTimeout=10 "$VM_USER@$VM_IP" "echo 'SSH OK'" || {
    echo "ERROR: Cannot connect to VM. Check IP and SSH key."
    exit 1
}

# Step 2: Install dependencies on VM
echo "[2/6] Installing dependencies on VM..."
ssh -i "$SSH_KEY" "$VM_USER@$VM_IP" << 'EOF'
sudo apt update && sudo apt install -y python3 python3-pip git cron
pip3 install watchdog psutil google-auth google-auth-oauthlib google-api-python-client
pip3 install scikit-learn joblib flask
echo "Dependencies installed"
EOF

# Step 3: Create deployment directory
echo "[3/6] Creating deployment directory..."
ssh -i "$SSH_KEY" "$VM_USER@$VM_IP" << EOF
mkdir -p ~/$PROJECT_NAME
mkdir -p ~/$PROJECT_NAME/vault
mkdir -p ~/$PROJECT_NAME/logs
echo "Directory created"
EOF

# Step 4: Sync project files (excluding secrets)
echo "[4/6] Syncing project files (excluding secrets)..."
rsync -avz --exclude='*.pyc' \
    --exclude='__pycache__/' \
    --exclude='node_modules/' \
    --exclude='session/' \
    --exclude='*.json' \
    --exclude='.env' \
    --exclude='credentials.json' \
    --exclude='token.json' \
    -e "ssh -i $SSH_KEY" \
    ./ "$VM_USER@$VM_IP:~/$PROJECT_NAME/"

# Step 5: Set up systemd service for 24/7 operation
echo "[5/6] Setting up systemd service..."
ssh -i "$SSH_KEY" "$VM_USER@$VM_IP" << EOF
cat > ~/ai-employee.service << 'SERVICE'
[Unit]
Description=AI Employee Cloud Agent
After=network.target

[Service]
Type=simple
User=$VM_USER
WorkingDirectory=home/$VM_USER/$PROJECT_NAME
ExecStart=/usr/bin/python3 cloud_agent/agent.py run
Restart=always
RestartSec=30
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
SERVICE

sudo mv ~/ai-employee.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable ai-employee
sudo systemctl start ai-employee
echo "Service started"
EOF

# Step 6: Set up health monitoring cron job
echo "[6/6] Setting up health monitoring..."
ssh -i "$SSH_KEY" "$VM_USER@$VM_IP" << 'EOF'
(crontab -l 2>/dev/null; echo "*/5 * * * * python3 /home/ubuntu/ai-employee-vault/cloud_agent/agent.py health >> /home/ubuntu/ai-employee-vault/logs/health.log 2>&1") | crontab -
echo "Health monitoring configured"
EOF

echo ""
echo "============================================"
echo "  Deployment Complete!"
echo "============================================"
echo ""
echo "Check status: ssh $VM_USER@$VM_IP 'sudo systemctl status ai-employee'"
echo "View logs:    ssh $VM_USER@$VM_IP 'journalctl -u ai-employee -f'"
echo "Stop agent:   ssh $VM_USER@$VM_IP 'sudo systemctl stop ai-employee'"
echo "Start agent:  ssh $VM_USER@$VM_IP 'sudo systemctl start ai-employee'"
echo ""
