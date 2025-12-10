#!/usr/bin/env python3
import os
import sys
import time
import logging
import argparse
import subprocess
import smtplib
from pathlib import Path
from datetime import datetime
from email.mime.text import MIMEText

# --- MANAGER CONFIGURATION ---
FOLDERS_TO_PROCESS = [
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/Podcasts", "recursive": True},
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/FinishedAudio", "recursive": False},
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/YouTube", "recursive": True},
]
MAX_INSTANCES = 5
STALE_LOCK_TIMEOUT_SECONDS = 7200
SCRIPT_ROOT = Path(__file__).resolve().parent
LOCK_DIR = SCRIPT_ROOT / 'locks'
LOG_DIR = SCRIPT_ROOT / 'logs'
DOCKER_IMAGE_NAME = "whisper-transcriber:latest"
WHISPER_MODEL = "base"
USE_GPU = False
ENABLE_DIARIZATION = True
DELETE_ORIGINAL_AFTER_TRANSCRIPTION = True
SUPPORTED_EXTENSIONS = ('.mp3', '.mp4', '.wav', '.m4a', '.flac', '.mov', '.avi', '.mkv')
# --- END CONFIGURATION ---

class LockManager:
    def __init__(self, lock_dir: Path, stale_timeout: int, max_instances: int):
        self.lock_dir = lock_dir
        self.stale_timeout = stale_timeout
        self.max_instances = max_instances
        self.lock_dir.mkdir(exist_ok=True)
        self.lock_file_path = None

    def _cleanup_stale_locks(self):
        for lock_file in self.lock_dir.glob('*.lock'):
            if (time.time() - lock_file.stat().st_mtime) > self.stale_timeout:
                logging.warning(f"Removing stale lock file: {lock_file.name}")
                lock_file.unlink(missing_ok=True)

    def acquire(self, job_info: str) -> bool:
        self._cleanup_stale_locks()
        active_locks = list(self.lock_dir.glob('*.lock'))
        if len(active_locks) >= self.max_instances:
            logging.info(f"Concurrency limit reached ({len(active_locks)}/{self.max_instances}). Waiting.")
            return False
        pid = os.getpid()
        self.lock_file_path = self.lock_dir / f"instance_{pid}.lock"
        with open(self.lock_file_path, 'w') as f:
            f.write(f"PID: {pid}\nTimestamp: {datetime.now().isoformat()}\nJob: {job_info}\n")
        logging.info(f"Acquired main lock: {self.lock_file_path.name} for job: {job_info}")
        return True

    def release(self):
        if self.lock_file_path:
            logging.info(f"Releasing main lock: {self.lock_file_path.name}")
            self.lock_file_path.unlink(missing_ok=True)
            self.lock_file_path = None

def setup_logging():
    LOG_DIR.mkdir(exist_ok=True)
    log_filename = datetime.now().strftime("manager_%Y-%m-%d.log")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] - %(message)s",
                        handlers=[logging.FileHandler(LOG_DIR / log_filename), logging.StreamHandler(sys.stdout)])
    logging.info("="*50 + "\nTranscription Manager Started\n" + "="*50)

def find_next_file():
    for folder_config in FOLDERS_TO_PROCESS:
        folder_path = Path(folder_config["path"])
        if not folder_path.exists():
            logging.warning(f"Configured folder does not exist, skipping: {folder_path}")
            continue
        search_pattern = "**/*" if folder_config["recursive"] else "*"
        for file_path in sorted(folder_path.glob(search_pattern)):
            if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
                job_lock_path = file_path.parent / f".{file_path.name}.lock"
                failed_marker = file_path.parent / f".{file_path.name}.failed"
                transcript_file_txt = file_path.with_suffix('.txt')
                transcript_file_srt = file_path.with_suffix('.srt')
                if not transcript_file_txt.exists() and not transcript_file_srt.exists() and not job_lock_path.exists() and not failed_marker.exists():
                    logging.info(f"Found untranscribed file: {file_path}")
                    return file_path
    return None

def run_single_transcription(file_path: Path):
    output_dir = file_path.parent
    job_lock_path = output_dir / f".{file_path.name}.lock"
    failed_marker = output_dir / f".{file_path.name}.failed"
    worker_script = str(SCRIPT_ROOT / "transcribe_audio.py")

    command = [
        "python3", worker_script, "--input", str(file_path), "--output-dir", str(output_dir),
        "--image-name", DOCKER_IMAGE_NAME, "--model", WHISPER_MODEL
    ]
    if USE_GPU: command.append("--gpu")
    if ENABLE_DIARIZATION: command.append("--diarization")
    if DELETE_ORIGINAL_AFTER_TRANSCRIPTION: command.append("--delete-original")

    try:
        # Clear previous failure if any
        failed_marker.unlink(missing_ok=True)
        job_lock_path.touch()
        logging.info(f"Calling worker for: {file_path.name}")
        process = subprocess.run(command, check=True, capture_output=True, text=True)
        logging.info(f"Worker finished successfully for {file_path.name}.")
        return True
    except subprocess.CalledProcessError as e:
        logging.error(f"Worker script failed for {file_path.name} with exit code {e.returncode}.")
        logging.error(f"--- Worker Stderr ---\n{e.stderr.strip()}\n--- End Worker Stderr ---")
        failed_marker.touch()
        return False
    finally:
        job_lock_path.unlink(missing_ok=True)

def main():
    setup_logging()
    lock_manager = LockManager(LOCK_DIR, STALE_LOCK_TIMEOUT_SECONDS, MAX_INSTANCES)
    try:
        while True:
            file_to_process = find_next_file()
            if file_to_process:
                if lock_manager.acquire(str(file_to_process)):
                    try:
                        run_single_transcription(file_to_process)
                    finally:
                        lock_manager.release()
                else:
                    time.sleep(30)
            else:
                logging.info("No new files to process. Waiting for 60 seconds...")
                time.sleep(60)
    except KeyboardInterrupt:
        logging.info("Manager interrupted by user. Shutting down.")
    finally:
        lock_manager.release()

if __name__ == "__main__":
    main()
