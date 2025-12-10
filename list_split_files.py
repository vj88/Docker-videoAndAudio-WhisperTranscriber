import os
from pathlib import Path
import re

DEFAULT_FOLDERS = [
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/Podcasts", "recursive": True},
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/FinishedAudio", "recursive": False},
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/YouTube", "recursive": True},
    {"path": "/mnt/nas/Video-Transcript/", "recursive": True},
]

SUPPORTED_EXTENSIONS = ('.mp3', '.mp4', '.wav', '.m4a', '.flac', '.mov', '.avi', '.mkv')

# Build a more specific regex pattern for split files
# Matches any stem_NNN.ext where NNN are digits and ext is one of the supported ones
ext_pattern = "|".join([ext.replace('.', '') for ext in SUPPORTED_EXTENSIONS])
split_file_pattern = re.compile(rf"^(.*)_(\\d{{3}})\\.({ext_pattern})$", re.IGNORECASE)

files_to_delete = []

for folder_config in DEFAULT_FOLDERS:
    base_path = Path(folder_config["path"])
    if not base_path.exists():
        print(f"Warning: Configured path does not exist: {base_path}")
        continue

    if folder_config.get("recursive"):
        for root, _, files in os.walk(base_path):
            for file_name in files:
                if split_file_pattern.match(file_name):
                    files_to_delete.append(Path(root) / file_name)
    else:
        for file_name in os.listdir(base_path):
            file_path = base_path / file_name
            if file_path.is_file() and split_file_pattern.match(file_name):
                files_to_delete.append(file_path)

if files_to_delete:
    print("\nFound the following split files:")
    for f in files_to_delete:
        print(f)
    print(f"\nTotal split files found: {len(files_to_delete)}")
else:
    print("\nNo split files found matching the pattern *_XXX.ext in configured folders.")
