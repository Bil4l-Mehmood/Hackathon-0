#!/bin/bash
# ============================================================================
# Oracle Cloud VM Deployment Script - Platinum Tier
# ============================================================================
# Deploys AI Employee Vault to Oracle Cloud Infrastructure (OCI)
# Sets up 24/7 cloud agent with all Platinum features
#
# Prerequisites:
# - OCI CLI installed and configured
# - SSH key pair generated
# - Compartment OCID available
#
# Usage:
#   chmod +x deploy_oracle_cloud.sh
#   ./deploy_oracle_cloud.sh
# ============================================================================

set -e  # Exit on error

echo "=========================================="
echo "  AI Employee Vault - Oracle Cloud Deploy"
echo "=========================================="
echo ""

# Configuration
REGION="us-ashburn-1"  # Change to your preferred region
COMPARTMENT_OCID=""    # Fill in your compartment OCID
IMAGE_OCID="ocid1.image.oc1.us-ashburn-1.aaaaaaaaubjt7n6s2q3yq"  # Ubuntu 22.04
SHAPE="VM.Standard.E2.1.Micro"  # Always Free tier
SSH_KEY_PATH="$HOME/.ssh/id_rsa.pub"  # Path to your SSH public key
VM_DISPLAY_NAME="ai-employee-vault"

# Check if OCI CLI is installed
if ! command -v oci &> /dev/null; then
    echo "❌ ERROR: OCI CLI is not installed."
    echo "   Install it: https://docs.oracle.com/en-us/iaas/Content/API/SDKDocs/cliinstall.htm"
    exit 1
fi

# Check if OCI CLI is configured
if ! oci os ns get &> /dev/null; then
    echo "❌ ERROR: OCI CLI is not configured."
    echo "   Run: oci setup config"
    exit 1
fi

echo "✓ OCI CLI is installed and configured"
echo ""

# Prompt for compartment OCID if not set
if [ -z "$COMPARTMENT_OCID" ]; then
    echo "Please enter your Compartment OCID:"
    echo "  (Find it in OCI Console > Identity & Security > Compartments)"
    read -p "Compartment OCID: " COMPARTMENT_OCID
fi

# Create SSH key pair if not exists
if [ ! -f "$SSH_KEY_PATH" ]; then
    echo "Creating SSH key pair..."
    mkdir -p "$HOME/.ssh"
    ssh-keygen -t rsa -b 2048 -f "$HOME/.ssh/id_rsa" -N ""
    echo "✓ SSH key pair created at $SSH_KEY_PATH"
    echo ""
    echo "⚠️  IMPORTANT: Backup your private key securely!"
    echo "   $HOME/.ssh/id_rsa"
fi

echo ""
echo "Creating VM instance..."
echo "  Region: $REGION"
echo "  Shape: $SHAPE"
echo "  Display Name: $VM_DISPLAY_NAME"
echo ""

# Create compute instance
INSTANCE=$(oci compute instance launch \
    --compartment-id "$COMPARTMENT_OCID" \
    --availability-domain "$REGION-AD-1" \
    --image-id "$IMAGE_OCID" \
    --shape "$SHAPE" \
    --display-name "$VM_DISPLAY_NAME" \
    --ssh-authorized-keys-file "$SSH_KEY_PATH" \
    --subnet-id "" \
    --wait-for-state RUNNING \
    --query 'data.id' \
    --raw-output 2>&1)

if [ $? -ne 0 ]; then
    echo "❌ ERROR: Failed to create VM instance"
    echo "$INSTANCE"
    exit 1
fi

echo "✓ VM instance created: $INSTANCE"
echo ""

# Get public IP
echo "Getting public IP address..."
PUBLIC_IP=$(oci compute instance list-vnics \
    --compartment-id "$COMPARTMENT_OCID" \
    --instance-id "$INSTANCE" \
    --query 'data[0]."public-ip"' \
    --raw-output)

echo "✓ Public IP: $PUBLIC_IP"
echo ""

# Create deployment script for the VM
DEPLOY_SCRIPT="vm_setup.sh"
cat > "$DEPLOY_SCRIPT" << 'VMSCRIPT'
#!/bin/bash
# ============================================================================
# VM Setup Script - Runs on Oracle Cloud VM
# ============================================================================

echo "Setting up AI Employee Vault on Oracle Cloud VM..."

# Update system
sudo apt update && sudo apt upgrade -y

# Install Python 3.13
sudo apt install -y software-properties-common
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt install -y python3.13 python3.13-venv python3.13-dev python3-pip

# Install Node.js v24 LTS
curl -fsSL https://deb.nodesource.com/setup_24.x | sudo -E bash -
sudo apt install -y nodejs

# Install PM2 for process management
sudo npm install -g pm2

# Install Git
sudo apt install -y git

# Create application directory
APP_DIR="/opt/ai-employee-vault"
sudo mkdir -p "$APP_DIR"
sudo chown $USER:$USER "$APP_DIR"

# Clone repository (from your remote)
# cd "$APP_DIR"
# git clone <your-repo-url> .
# Or use rsync/syncthing to sync from local machine

# Create virtual environment
cd "$APP_DIR"
python3.13 -m venv venv
source venv/bin/activate

# Install Python dependencies
pip install --upgrade pip
pip install watchdog google-auth google-auth-oauthlib google-api-python-client
pip install scikit-learn joblib flask psutil

# Install Playwright
pip install playwright
playwright install chromium

# Configure firewall
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 5000/tcp  # Dashboard
sudo ufw allow 8080/tcp  # MCP Server
sudo ufw --force enable

# Create systemd service for cloud agent
sudo tee /etc/systemd/system/ai-employee-cloud.service > /dev/null << EOF
[Unit]
Description=AI Employee Cloud Agent
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/venv/bin/python cloud_agent/agent.py run
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# Create systemd service for dashboard
sudo tee /etc/systemd/system/ai-employee-dashboard.service > /dev/null << EOF
[Unit]
Description=AI Employee Web Dashboard
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/venv/bin/python dashboard/app.py --host 0.0.0.0
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# Enable and start services
sudo systemctl daemon-reload
sudo systemctl enable ai-employee-cloud
sudo systemctl enable ai-employee-dashboard
sudo systemctl start ai-employee-cloud
sudo systemctl start ai-employee-dashboard

# Setup log rotation
sudo tee /etc/logrotate.d/ai-employee > /dev/null << EOF
$APP_DIR/Logs/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    create 0644 $USER $USER
}
EOF

echo ""
echo "=========================================="
echo "  VM Setup Complete!"
echo "=========================================="
echo ""
echo "Services running:"
echo "  - Cloud Agent: systemctl status ai-employee-cloud"
echo "  - Dashboard: systemctl status ai-employee-dashboard"
echo ""
echo "Access dashboard at: http://$PUBLIC_IP:5000"
echo ""
echo "Next steps:"
echo "  1. Sync vault via Git: python cloud_agent/git_sync.py init-cloud"
echo "  2. Configure credentials (credentials.json, .env)"
echo "  3. Start watchers: pm2 start watchers/*.py --interpreter python"
echo "  4. Monitor logs: pm2 logs"
VMSCRIPT

chmod +x "$DEPLOY_SCRIPT"

echo "✓ Deployment script created: $DEPLOY_SCRIPT"
echo ""

# Upload setup script to VM
echo "Uploading setup script to VM..."
scp -i "$HOME/.ssh/id_rsa" -o StrictHostKeyChecking=no "$DEPLOY_SCRIPT" "ubuntu@$PUBLIC_IP:~/vm_setup.sh"

if [ $? -ne 0 ]; then
    echo "❌ ERROR: Failed to upload setup script"
    echo "   Make sure SSH access is working"
    exit 1
fi

echo "✓ Setup script uploaded"
echo ""

# Run setup on VM
echo "Running setup on VM (this may take 10-15 minutes)..."
ssh -i "$HOME/.ssh/id_rsa" -o StrictHostKeyChecking=no "ubuntu@$PUBLIC_IP" "chmod +x vm_setup.sh && ./vm_setup.sh"

if [ $? -ne 0 ]; then
    echo "❌ ERROR: Setup script failed"
    echo "   SSH into VM to debug: ssh ubuntu@$PUBLIC_IP"
    exit 1
fi

echo ""
echo "=========================================="
echo "  ✅ Deployment Complete!"
echo "=========================================="
echo ""
echo "VM Details:"
echo "  Public IP: $PUBLIC_IP"
echo "  SSH: ssh -i $HOME/.ssh/id_rsa ubuntu@$PUBLIC_IP"
echo ""
echo "Services:"
echo "  Cloud Agent: http://$PUBLIC_IP:5000"
echo "  Dashboard: http://$PUBLIC_IP:5000"
echo ""
echo "Management:"
echo "  View logs: ssh ubuntu@$PUBLIC_IP 'pm2 logs'"
echo "  Restart: ssh ubuntu@$PUBLIC_IP 'pm2 restart all'"
echo "  Status: ssh ubuntu@$PUBLIC_IP 'pm2 status'"
echo ""
echo "Next Steps:"
echo "  1. Initialize Git sync: python cloud_agent/git_sync.py init-cloud"
echo "  2. Configure Google OAuth credentials"
echo "  3. Start local watchers with PM2"
echo "  4. Test A2A protocol: python cloud_agent/a2a_protocol.py"
echo ""
echo "IMPORTANT: Update your firewall rules in OCI Console to allow traffic on ports 5000, 8080"
