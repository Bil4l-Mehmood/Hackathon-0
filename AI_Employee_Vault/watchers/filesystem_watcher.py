"""
File System Watcher for Bronze Tier AI Employee

Install: pip install watchdog
Run: python watchers/filesystem_watcher.py
Test: Drop any file in /Inbox folder

Monitors the /Inbox folder and copies new files to /Needs_Action with a FILE_ prefix.
Creates a .md metadata file with YAML frontmatter for each file.
"""

import os
import time
import shutil
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class InboxHandler(FileSystemEventHandler):
    def __init__(self, inbox_dir, needs_action_dir):
        self.inbox_dir = Path(inbox_dir)
        self.needs_action_dir = Path(needs_action_dir)
        
    def on_created(self, event):
        if event.is_directory:
            return
            
        file_path = Path(event.src_path)
        
        # Only process actual files, not temporary files
        if file_path.suffix != '.swp' and not file_path.name.startswith('.'):
            self.process_new_file(file_path)
    
    def process_new_file(self, file_path):
        try:
            print(f"[INFO] New file detected: {file_path.name}")
            
            # Copy file to Needs_Action with FILE_ prefix
            new_filename = f"FILE_{file_path.name}"
            new_file_path = self.needs_action_dir / new_filename
            
            # Copy the file
            shutil.copy2(file_path, new_file_path)
            print(f"[SUCCESS] Copied {file_path.name} to {new_file_path}")
            
            # Get file size
            file_size = file_path.stat().st_size
            
            # Create metadata .md file with YAML frontmatter
            metadata_filename = f"FILE_{file_path.stem}_metadata.md"
            metadata_path = self.needs_action_dir / metadata_filename
            
            metadata_content = f"""---
type: file_drop
original_name: {file_path.name}
size: {file_size}
status: pending
---
# Metadata for {file_path.name}

Original file: {file_path.name}
Size: {file_size} bytes
Status: pending
"""
            
            with open(metadata_path, 'w', encoding='utf-8') as meta_file:
                meta_file.write(metadata_content)
                
            print(f"[SUCCESS] Created metadata file: {metadata_path}")
            
            # Optionally remove the original file from Inbox after processing
            # Uncomment the next lines if you want to move instead of copy
            # os.remove(file_path)
            # print(f"[INFO] Removed original file from Inbox: {file_path.name}")
            
        except Exception as e:
            print(f"[ERROR] Failed to process file {file_path}: {str(e)}")


def main():
    # Define directory paths
    project_root = Path(__file__).parent.parent  # Go up from watchers/
    inbox_dir = project_root / "Inbox"
    needs_action_dir = project_root / "Needs_Actions"  # Note: Using the correct folder name
    
    # Ensure directories exist
    inbox_dir.mkdir(exist_ok=True)
    needs_action_dir.mkdir(exist_ok=True)
    
    print(f"[INFO] Starting file system watcher...")
    print(f"[INFO] Monitoring: {inbox_dir}")
    print(f"[INFO] Destination: {needs_action_dir}")
    print(f"[INFO] Press Ctrl+C to stop")
    
    # Create event handler and observer
    event_handler = InboxHandler(inbox_dir, needs_action_dir)
    observer = Observer()
    observer.schedule(event_handler, str(inbox_dir), recursive=False)
    
    # Start the observer
    observer.start()
    
    try:
        while True:
            time.sleep(5)  # Check every 5 seconds
    except KeyboardInterrupt:
        observer.stop()
        print("\n[INFO] Stopping file system watcher...")
    
    observer.join()
    print("[INFO] File system watcher stopped.")


if __name__ == "__main__":
    main()