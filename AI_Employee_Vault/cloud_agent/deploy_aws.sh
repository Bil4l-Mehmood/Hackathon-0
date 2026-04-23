#!/bin/bash
# ============================================================================
# AWS EC2 Deployment Script - Platinum Tier
# ============================================================================
# Deploys AI Employee Vault to AWS EC2
# Sets up 24/7 cloud agent with all Platinum features
#
# Prerequisites:
# - AWS CLI installed and configured
# - SSH key pair available
# - VPC and Security Group configured
#
# Usage:
#   chmod +x deploy_aws.sh
#   ./deploy_aws.sh
# ============================================================================

set -e  # Exit on error

echo "=========================================="
echo "  AI Employee Vault - AWS EC2 Deploy"
echo "=========================================="
echo ""

# Configuration
REGION="us-east-1"  # Change to your preferred region
AMI_ID="ami-0c02fb55956abaf1"  # Ubuntu 22.04 LTS (us-east-1)
INSTANCE_TYPE="t2.micro"  # Free tier eligible
KEY_NAME="ai-employee-key"  # AWS key pair name
SSH_KEY_PATH="$HOME/.ssh/id_rsa.pub"  # Path to your SSH public key
SECURITY_GROUP_NAME="ai-employee-sg"
INSTANCE_NAME="ai-employee-vault"

# Check if AWS CLI is installed
if ! command -v aws &> /dev/null; then
    echo "❌ ERROR: AWS CLI is not installed."
    echo "   Install it: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html"
    exit 1
fi

# Check if AWS CLI is configured
if ! aws sts get-caller-identity &> /dev/null; then
    echo "❌ ERROR: AWS CLI is not configured."
    echo "   Run: aws configure"
    exit 1
fi

echo "✓ AWS CLI is installed and configured"
echo ""

# Get VPC ID
VPC_ID=$(aws ec2 describe-vpcs \
    --region "$REGION" \
    --query 'Vpcs[0].VpcId' \
    --output text)

echo "✓ Using VPC: $VPC_ID"
echo ""

# Create Security Group if not exists
echo "Creating Security Group..."
SG_ID=$(aws ec2 describe-security-groups \
    --region "$REGION" \
    --group-names "$SECURITY_GROUP_NAME" \
    --query 'SecurityGroups[0].GroupId' \
    --output text 2>/dev/null || echo "not-found")

if [ "$SG_ID" = "not-found" ]; then
    SG_ID=$(aws ec2 create-security-group \
        --group-name "$SECURITY_GROUP_NAME" \
        --description "AI Employee Vault Security Group" \
        --vpc-id "$VPC_ID" \
        --region "$REGION" \
        --query 'GroupId' \
        --output text)
    
    echo "✓ Security Group created: $SG_ID"
    
    # Add SSH rule
    aws ec2 authorize-security-group-ingress \
        --group-id "$SG_ID" \
        --protocol tcp \
        --port 22 \
        --cidr 0.0.0.0/0 \
        --region "$REGION"
    
    # Add Dashboard rule (port 5000)
    aws ec2 authorize-security-group-ingress \
        --group-id "$SG_ID" \
        --protocol tcp \
        --port 5000 \
        --cidr 0.0.0.0/0 \
        --region "$REGION"
    
    # Add MCP Server rule (port 8080)
    aws ec2 authorize-security-group-ingress \
        --group-id "$SG_ID" \
        --protocol tcp \
        --port 8080 \
        --cidr 0.0.0.0/0 \
        --region "$REGION"
    
    echo "✓ Security Group rules added (SSH, Dashboard, MCP)"
else
    echo "✓ Using existing Security Group: $SG_ID"
fi

echo ""

# Check if SSH key pair exists
if ! aws ec2 describe-key-pairs --key-name "$KEY_NAME" --region "$REGION" &> /dev/null; then
    echo "Creating SSH key pair in AWS..."
    aws ec2 create-key-pair \
        --key-name "$KEY_NAME" \
        --region "$REGION" \
        --query 'KeyMaterial' \
        --output text > "$HOME/.ssh/ai-employee-key.pem"
    
    chmod 400 "$HOME/.ssh/ai-employee-key.pem"
    echo "✓ Key pair created: $HOME/.ssh/ai-employee-key.pem"
    echo ""
    echo "⚠️  IMPORTANT: Backup your private key securely!"
else
    echo "✓ Using existing key pair: $KEY_NAME"
fi

echo ""
echo "Launching EC2 instance..."
echo "  Region: $REGION"
echo "  AMI: $AMI_ID"
echo "  Instance Type: $INSTANCE_TYPE"
echo ""

# Launch instance
INSTANCE_ID=$(aws ec2 run-instances \
    --image-id "$AMI_ID" \
    --instance-type "$INSTANCE_TYPE" \
    --key-name "$KEY_NAME" \
    --security-group-ids "$SG_ID" \
    --region "$REGION" \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$INSTANCE_NAME}]" \
    --query 'Instances[0].InstanceId' \
    --output text)

echo "✓ Instance launched: $INSTANCE_ID"
echo ""

# Wait for instance to be running
echo "Waiting for instance to be in running state..."
aws ec2 wait instance-running --instance-ids "$INSTANCE_ID" --region "$REGION"
echo "✓ Instance is running"
echo ""

# Get public IP
echo "Getting public IP address..."
PUBLIC_IP=$(aws ec2 describe-instances \
    --instance-ids "$INSTANCE_ID" \
    --region "$REGION" \
    --query 'Reservations[0].Instances[0].PublicIpAddress' \
    --output text)

echo "✓ Public IP: $PUBLIC_IP"
echo ""

# Create deployment script for the VM
DEPLOY_SCRIPT="vm_setup.sh"
cat > "$DEPLOY_SCRIPT" << 'VMSCRIPT'
#!/bin/bash
# ============================================================================
# VM Setup Script - Runs on AWS EC2 VM
# ============================================================================

echo "Setting up AI Employee Vault on AWS EC2 VM..."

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
scp -i "$HOME/.ssh/ai-employee-key.pem" -o StrictHostKeyChecking=no "$DEPLOY_SCRIPT" "ubuntu@$PUBLIC_IP:~/vm_setup.sh"

if [ $? -ne 0 ]; then
    echo "❌ ERROR: Failed to upload setup script"
    echo "   Make sure SSH access is working"
    exit 1
fi

echo "✓ Setup script uploaded"
echo ""

# Run setup on VM
echo "Running setup on VM (this may take 10-15 minutes)..."
ssh -i "$HOME/.ssh/ai-employee-key.pem" -o StrictHostKeyChecking=no "ubuntu@$PUBLIC_IP" "chmod +x vm_setup.sh && ./vm_setup.sh"

if [ $? -ne 0 ]; then
    echo "❌ ERROR: Setup script failed"
    echo "   SSH into VM to debug: ssh -i $HOME/.ssh/ai-employee-key.pem ubuntu@$PUBLIC_IP"
    exit 1
fi

echo ""
echo "=========================================="
echo "  ✅ Deployment Complete!"
echo "=========================================="
echo ""
echo "VM Details:"
echo "  Instance ID: $INSTANCE_ID"
echo "  Public IP: $PUBLIC_IP"
echo "  SSH: ssh -i $HOME/.ssh/ai-employee-key.pem ubuntu@$PUBLIC_IP"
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
echo "AWS Commands:"
echo "  Stop instance: aws ec2 stop-instances --instance-ids $INSTANCE_ID --region $REGION"
echo "  Start instance: aws ec2 start-instances --instance-ids $INSTANCE_ID --region $REGION"
echo "  Terminate: aws ec2 terminate-instances --instance-ids $INSTANCE_ID --region $REGION"
echo ""
echo "Next Steps:"
echo "  1. Initialize Git sync: python cloud_agent/git_sync.py init-cloud"
echo "  2. Configure Google OAuth credentials"
echo "  3. Start local watchers with PM2"
echo "  4. Test A2A protocol: python cloud_agent/a2a_protocol.py"