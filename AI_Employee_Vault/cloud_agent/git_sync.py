# Git Sync Setup - Platinum Tier
# ===============================
# Initializes git repository for vault sync between Cloud and Local agents.
# Security rule: Vault sync includes only markdown/state. Secrets never sync.
#
# Usage:
#   1. On Local machine:
#      python cloud_agent/git_sync.py init-local
#
#   2. On Cloud VM:
#      python cloud_agent/git_sync.py init-cloud
#
#   3. Both agents sync via:
#      python cloud_agent/git_sync.py sync

import os
import sys
import subprocess
import shutil
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent.parent
VAULT_ROOT = PROJECT_ROOT

# Files/directories that should NEVER be synced (secrets, sessions, etc.)
GITIGNORE_CONTENT = """# AI Employee Vault - Git Ignore
# Security rule: Secrets never sync between Cloud and Local

# Credentials and tokens
credentials.json
.env
*.key
*.pem
token.json
watchers/token.json
watchers/*.json

# Browser sessions (contain login cookies)
session/
session/*/
session/*/Default/
session/*/Default/Sessions/

# Node modules
node_modules/
*/node_modules/

# Python cache
__pycache__/
*.pyc
*.pyo
*.egg-info/

# OS files
.DS_Store
Thumbs.db
*.swp
*.swo

# IDE files
.vscode/
.idea/

# Logs (optional - can sync if needed for debugging)
# Logs/
# *.log

# ML model (large file, optional)
# ml_model/classifier_model.pkl

# Temporary files
tmp/
*.tmp
"""


def init_local():
    """Initialize git repo on Local machine."""
    print("\n=== Initializing Local Git Repo ===")

    os.chdir(str(VAULT_ROOT))

    # Initialize git
    subprocess.run(["git", "init"], check=True)

    # Create .gitignore
    gitignore = VAULT_ROOT / ".gitignore"
    gitignore.write_text(GITIGNORE_CONTENT)
    print(f"  Created .gitignore")

    # Initial commit
    subprocess.run(["git", "add", "."], check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit - AI Employee Vault"], check=True)

    print("\n  Local git repo initialized.")
    print("  Next steps:")
    print("  1. Create a remote repo (GitHub/GitLab/Oracle Cloud)")
    print("  2. git remote add origin <remote_url>")
    print("  3. git push -u origin main")
    print("  4. On Cloud VM: python cloud_agent/git_sync.py init-cloud")


def init_cloud(remote_url: str = None):
    """Initialize git repo on Cloud VM by cloning from remote."""
    print("\n=== Initializing Cloud Git Repo ===")

    if remote_url:
        cloud_dir = VAULT_ROOT.parent / "ai-employee-vault"
        print(f"  Cloning from: {remote_url}")
        subprocess.run(["git", "clone", remote_url, str(cloud_dir)], check=True)
        os.chdir(str(cloud_dir))
    else:
        os.chdir(str(VAULT_ROOT))
        print("  Using existing vault directory")

    # Ensure .gitignore exists
    gitignore = VAULT_ROOT / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(GITIGNORE_CONTENT)
        subprocess.run(["git", "add", ".gitignore"], check=True)
        subprocess.run(["git", "commit", "-m", "Add .gitignore"], check=True)

    print("\n  Cloud git repo initialized.")
    print("  Secrets are excluded from sync.")


def sync():
    """Sync vault changes via git."""
    print("\n=== Syncing Vault ===")

    os.chdir(str(VAULT_ROOT))

    # Check if git repo exists
    if not (VAULT_ROOT / ".git").exists():
        print("  ERROR: Git repo not initialized. Run init-local or init-cloud first.")
        return

    # Status
    result = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    changes = result.stdout.strip()

    if changes:
        print(f"  Changes detected:")
        for line in changes.split("\n"):
            print(f"    {line}")

        # Add and commit
        subprocess.run(["git", "add", "."], check=True)
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        subprocess.run(["git", "commit", "-m", f"Auto-sync: {timestamp}"], check=True)

        # Push
        subprocess.run(["git", "push"], check=True)
        print("  Changes pushed")
    else:
        print("  No changes to sync")

    # Pull latest
    subprocess.run(["git", "pull"], check=True)
    print("  Latest changes pulled")


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Git Sync for Vault - Platinum Tier")
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    subparsers.add_parser("init-local", help="Initialize local git repo")
    subparsers.add_parser("init-cloud", help="Initialize cloud git repo")
    subparsers.add_parser("sync", help="Sync vault changes")

    args = parser.parse_args()

    if args.command == "init-local":
        init_local()
    elif args.command == "init-cloud":
        init_cloud()
    elif args.command == "sync":
        sync()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
