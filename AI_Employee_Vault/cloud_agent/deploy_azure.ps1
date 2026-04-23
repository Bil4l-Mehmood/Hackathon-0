# ============================================================================
# Azure Cloud VM Deployment Script - Platinum Tier
# ============================================================================
# Deploys AI Employee Vault to Azure Virtual Machine
# Sets up 24/7 cloud agent with all Platinum features
#
# Prerequisites:
# - Azure CLI installed and configured
# - Active Azure subscription
#
# Usage:
#   .\deploy_azure.ps1
# ============================================================================

$ErrorActionPreference = "Stop"

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  AI Employee Vault - Azure Deploy" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host ""

# Configuration
$ResourceGroup = "ai-employee-rg"
$Location = "eastus"  # Change to your preferred region
$VMName = "ai-employee-vault"
$VMSize = "Standard_B1s"  # Free tier eligible
$Image = "Ubuntu2204"  # Ubuntu 22.04 LTS
$AdminUsername = "azureuser"
$VNetName = "ai-employee-vnet"
$SubnetName = "ai-employee-subnet"
$NSGName = "ai-employee-nsg"
$PublicIpName = "ai-employee-publicip"

# Check if Azure CLI is installed
if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
    Write-Host "❌ ERROR: Azure CLI is not installed." -ForegroundColor Red
    Write-Host "   Install it: https://docs.microsoft.com/en-us/cli/azure/install-azure-cli"
    exit 1
}

# Check if logged in
try {
    az account show | Out-Null
    Write-Host "✓ Azure CLI is installed and configured"
} catch {
    Write-Host "❌ ERROR: Azure CLI is not configured." -ForegroundColor Red
    Write-Host "   Run: az login"
    exit 1
}

Write-Host ""

# Create Resource Group
Write-Host "Creating Resource Group..."
az group create --name $ResourceGroup --location $Location | Out-Null
Write-Host "✓ Resource Group created: $ResourceGroup"
Write-Host ""

# Create Virtual Network
Write-Host "Creating Virtual Network..."
az network vnet create `
    --resource-group $ResourceGroup `
    --name $VNetName `
    --address-prefix 10.0.0.0/16 `
    --subnet-prefix 10.0.1.0/24 `
    --subnet-name $SubnetName | Out-Null
Write-Host "✓ Virtual Network created"
Write-Host ""

# Create Network Security Group
Write-Host "Creating Network Security Group..."
az network nsg create `
    --resource-group $ResourceGroup `
    --name $NSGName | Out-Null

# Add security rules
az network nsg rule create `
    --resource-group $ResourceGroup `
    --nsg-name $NSGName `
    --name AllowSSH `
    --priority 1000 `
    --access Allow `
    --protocol Tcp `
    --direction Inbound `
    --source-address-prefixes "*" `
    --source-port-ranges "*" `
    --destination-address-prefixes "*" `
    --destination-port-ranges 22 | Out-Null

az network nsg rule create `
    --resource-group $ResourceGroup `
    --nsg-name $NSGName `
    --name AllowDashboard `
    --priority 1001 `
    --access Allow `
    --protocol Tcp `
    --direction Inbound `
    --source-address-prefixes "*" `
    --source-port-ranges "*" `
    --destination-address-prefixes "*" `
    --destination-port-ranges 5000 | Out-Null

az network nsg rule create `
    --resource-group $ResourceGroup `
    --nsg-name $NSGName `
    --name AllowMCP `
    --priority 1002 `
    --access Allow `
    --protocol Tcp `
    --direction Inbound `
    --source-address-prefixes "*" `
    --source-port-ranges "*" `
    --destination-address-prefixes "*" `
    --destination-port-ranges 8080 | Out-Null

Write-Host "✓ Network Security Group configured"
Write-Host ""

# Create Public IP
Write-Host "Creating Public IP..."
az network public-ip create `
    --resource-group $ResourceGroup `
    --name $PublicIpName `
    --allocation-method Static | Out-Null
Write-Host "✓ Public IP created"
Write-Host ""

# Generate SSH key
Write-Host "Generating SSH key pair..."
$SSHKeyPath = "$env:USERPROFILE\.ssh\id_rsa"
if (-not (Test-Path $SSHKeyPath)) {
    ssh-keygen -t rsa -b 2048 -f $SSHKeyPath -N '""' | Out-Null
    Write-Host "✓ SSH key pair created at $SSHKeyPath"
} else {
    Write-Host "✓ Using existing SSH key"
}
Write-Host ""

# Create VM
Write-Host "Creating Virtual Machine..."
Write-Host "  Location: $Location"
Write-Host "  Size: $VMSize"
Write-Host "  Name: $VMName"
Write-Host ""

az vm create `
    --resource-group $ResourceGroup `
    --name $VMName `
    --image $Image `
    --size $VMSize `
    --admin-username $AdminUsername `
    --ssh-key-values "$SSHKeyPath.pub" `
    --vnet-name $VNetName `
    --subnet $SubnetName `
    --nsg $NSGName `
    --public-ip-address $PublicIpName | Out-Null

Write-Host "✓ Virtual Machine created"
Write-Host ""

# Get Public IP
$PublicIP = az vm show `
    --resource-group $ResourceGroup `
    --name $VMName `
    --show-details `
    --query publicIps `
    --output tsv

Write-Host "✓ Public IP: $PublicIP"
Write-Host ""

# Create deployment script for the VM
$DeployScript = "vm_setup.ps1"
$VMSetupContent = @'
#!/bin/bash
# ============================================================================
# VM Setup Script - Runs on Azure VM
# ============================================================================

echo "Setting up AI Employee Vault on Azure VM..."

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
'@

Set-Content -Path $DeployScript -Value $VMSetupContent
Write-Host "✓ Deployment script created: $DeployScript"
Write-Host ""

# Upload and run setup script
Write-Host "Uploading setup script to VM..."
scp -i $SSHKeyPath -o StrictHostKeyChecking=no $DeployScript "${AdminUsername}@${PublicIP}:~/vm_setup.sh"

if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ ERROR: Failed to upload setup script" -ForegroundColor Red
    exit 1
}

Write-Host "✓ Setup script uploaded"
Write-Host ""

Write-Host "Running setup on VM (this may take 10-15 minutes)..."
ssh -i $SSHKeyPath -o StrictHostKeyChecking=no "${AdminUsername}@${PublicIP}" "chmod +x vm_setup.sh && ./vm_setup.sh"

if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ ERROR: Setup script failed" -ForegroundColor Red
    Write-Host "   SSH into VM to debug: ssh -i $SSHKeyPath ${AdminUsername}@${PublicIP}"
    exit 1
}

Write-Host ""
Write-Host "==========================================" -ForegroundColor Green
Write-Host "  ✅ Deployment Complete!" -ForegroundColor Green
Write-Host "==========================================" -ForegroundColor Green
Write-Host ""
Write-Host "VM Details:" -ForegroundColor Yellow
Write-Host "  Name: $VMName"
Write-Host "  Public IP: $PublicIP"
Write-Host "  SSH: ssh -i $SSHKeyPath ${AdminUsername}@${PublicIP}"
Write-Host ""
Write-Host "Services:" -ForegroundColor Yellow
Write-Host "  Cloud Agent: http://${PublicIP}:5000"
Write-Host "  Dashboard: http://${PublicIP}:5000"
Write-Host ""
Write-Host "Management:" -ForegroundColor Yellow
Write-Host "  View logs: ssh ${AdminUsername}@${PublicIP} 'pm2 logs'"
Write-Host "  Restart: ssh ${AdminUsername}@${PublicIP} 'pm2 restart all'"
Write-Host "  Status: ssh ${AdminUsername}@${PublicIP} 'pm2 status'"
Write-Host ""
Write-Host "Azure Commands:" -ForegroundColor Yellow
Write-Host "  Stop VM: az vm stop --resource-group $ResourceGroup --name $VMName"
Write-Host "  Start VM: az vm start --resource-group $ResourceGroup --name $VMName"
Write-Host "  Delete VM: az vm delete --resource-group $ResourceGroup --name $VMName --yes --no-wait"
Write-Host ""
Write-Host "Next Steps:" -ForegroundColor Yellow
Write-Host "  1. Initialize Git sync: python cloud_agent/git_sync.py init-cloud"
Write-Host "  2. Configure Google OAuth credentials"
Write-Host "  3. Start local watchers with PM2"
Write-Host "  4. Test A2A protocol: python cloud_agent/a2a_protocol.py"
