import time
import json
import os
import logging
import sys
import requests
import datetime
import pytz
import threading
import re
import subprocess
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from faster_whisper import WhisperModel
import database

# Pushover Configuration
PUSHOVER_USER_KEY = "u531yr2bh1q6er6ia5rf5fffom51z9"
PUSHOVER_APP_TOKEN = "ansqqrmb5nk49emmeukdg3vok6zpve"
PUSHOVER_API_URL = "https://api.pushover.net/1/messages.json"

# Global logger
logger = logging.getLogger("TranscriptionWorker")
logger.setLevel(logging.INFO)

# State to track settings changes
current_log_settings = {
    "timezone": None,
    "retention": None,
    "rotation": None
}

class TimezoneFormatter(logging.Formatter):
    """Custom formatter to handle timezones."""
    def __init__(self, fmt=None, datefmt=None, tz_name='UTC'):
        super().__init__(fmt, datefmt)
        self.tz_name = tz_name
        try:
            self.tz = pytz.timezone(tz_name)
        except:
            self.tz = pytz.UTC

    def converter(self, timestamp):
        dt = datetime.datetime.fromtimestamp(timestamp)
        return dt.astimezone(self.tz)

    def formatTime(self, record, datefmt=None):
        dt = self.converter(record.created)
        if datefmt:
            s = dt.strftime(datefmt)
        else:
            s = dt.isoformat()
        return s

def setup_logging():
    """Configures logging based on database settings."""
    global current_log_settings
    
    # Get settings from DB
    tz_name = database.get_setting("log_timezone") or "UTC"
    try:
        retention_days = int(database.get_setting("log_retention_days") or 7)
        rotation_hours = int(database.get_setting("log_rotation_hours") or 24)
    except ValueError:
        retention_days = 7
        rotation_hours = 24

    # Check if anything changed
    new_settings = {"timezone": tz_name, "retention": retention_days, "rotation": rotation_hours}
    if new_settings == current_log_settings:
        return

    # If timezone changed, log it BEFORE re-configuring
    if current_log_settings["timezone"] and current_log_settings["timezone"] != tz_name:
        logger.info(f"Time zone was changed from {current_log_settings['timezone']} to {tz_name}")

    current_log_settings.update(new_settings)

    # Clear existing handlers
    if logger.hasHandlers():
        logger.handlers.clear()

    # Formatter
    formatter = TimezoneFormatter(
        fmt="%(asctime)s [%(levelname)s] - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S %Z",
        tz_name=tz_name
    )

    # 1. Console Handler (for Docker/Supervisor)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 2. Rotating File Handler
    log_dir = Path("/app/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "worker.log"

    # Calculate backup count based on retention
    # retention_days * 24h / rotation_hours
    backup_count = int((retention_days * 24) / rotation_hours)
    if backup_count < 1: backup_count = 1

    file_handler = TimedRotatingFileHandler(
        log_file,
        when="h",
        interval=rotation_hours,
        backupCount=backup_count,
        encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    logger.info(f"Logging configured: TZ={tz_name}, Rotate={rotation_hours}h, Retain={retention_days}d")

def send_pushover_notification(title: str, message: str, priority: int = 0):
    if database.get_setting("pushover_enabled") == "true":
        if not PUSHOVER_USER_KEY or not PUSHOVER_APP_TOKEN:
            return
        try:
            data = {
                "token": PUSHOVER_APP_TOKEN,
                "user": PUSHOVER_USER_KEY,
                "title": title,
                "message": message,
                "priority": priority,
                "timestamp": int(time.time())
            }
            requests.post(PUSHOVER_API_URL, data=data, timeout=10)
        except Exception as e:
            logger.error(f"Error sending Pushover notification: {e}")

class TranscriptionWorker:
            def __init__(self):
                self.current_model = None
                self.current_model_config = {}
                self.scan_interval = 60 # seconds
                self.part_pattern = re.compile(r"^(.*)_(\d{3})\.txt$")
            
            def get_duration(self, file_path):
                """Get the duration of a media file using ffprobe."""
                try:
                    command = [
                        'ffprobe', 
                        '-v', 'error', 
                        '-show_entries', 'format=duration', 
                        '-of', 'default=noprint_wrappers=1:nokey=1', 
                        str(file_path)
                    ]
                    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    return float(result.stdout.strip())
                except Exception as e:
                    logger.error(f"Failed to get duration for {file_path}: {e}")
                    return 0.0
    
            def load_model(self):
                size = database.get_setting("model_size") or "base"
                device = database.get_setting("device") or "cpu"
                compute_type = database.get_setting("compute_type") or "int8"
            
                config = {"size": size, "device": device, "compute_type": compute_type}
            
                if self.current_model and config == self.current_model_config:
                    return self.current_model
                
                logger.info(f"Loading Whisper Model: {size} on {device} ({compute_type})...")
                try:
                    self.current_model = WhisperModel(size, device=device, compute_type=compute_type)
                    self.current_model_config = config
                    logger.info("Model loaded successfully.")
                except Exception as e:
                    logger.error(f"Failed to load model: {e}")
                    self.current_model = None
                
                return self.current_model
    
            def _find_split_parts_on_disk(self, file_dir: Path, file_stem: str, file_ext: str):
                """
                Helper to find split audio parts on disk based on a stem and extension.
                Returns a sorted list of Path objects.
                """
                generated_files = []
                for i in range(1000): # Limit to 1000 parts to be safe
                    part_name = f"{file_stem}_{i:03d}{file_ext}"
                    part_path = file_dir / part_name
                    if part_path.exists():
                        generated_files.append(part_path)
                    else:
                    # If we hit a gap, assume we are done
                        if i > 0 or len(generated_files) > 0: # If we found at least one part, and this one is missing, then we're done.
                            break
                generated_files.sort()
                return generated_files
    
            def process_next(self):
    
            def scan_folders(self):
            # Scan folders without internal rate limiting (handled by thread loop)
                setup_logging() # Refresh logs settings occasionally
    
            # logger.info("Scanning folders for new files...") # Reduce noise
                folders_json = database.get_setting("folders")
                if not folders_json:
                    logger.warning("No folders configured.")
                    return
    
                try:
                    folders = json.loads(folders_json)
                except json.JSONDecodeError:
                    logger.error("Invalid JSON in folders setting.")
                    return
    
                for folder_config in folders:
                    folder_path = Path(folder_config["path"])
                    if not folder_path.exists():
                        continue
                
                # 2. Scan for new files
                    search_pattern = "**/*" if folder_config.get("recursive") else "*"
                    for file_path in folder_path.glob(search_pattern):
                        if file_path.is_file() and file_path.suffix.lower() in database.SUPPORTED_EXTENSIONS:
                        # Skip files that look like chunks (handled internally by process_next)
                            if re.match(r"^(.*)_(\d{3})(\.[a-zA-Z0-9]+)$", file_path.name):
                                continue
                        
                            txt_path = file_path.with_suffix('.txt')
                            if txt_path.exists():
                                database.add_file(str(file_path), "completed")
                            else:
                                if database.add_file(str(file_path), "queued"):
                                    logger.info(f"Added new file to queue: {file_path.name}")
                                    send_pushover_notification(
                                        "📝 New File Queued", 
                                        f"File: {file_path.name}\nAdded to transcription queue."
                                    )
    
            def split_media(self, file_path, segment_time):
                """Splits a media file into chunks using ffmpeg and returns the new file paths."""
                try:
                # Output pattern: filename_000.ext
                    file_dir = file_path.parent
                    file_stem = file_path.stem
                    file_ext = file_path.suffix
                    output_pattern = file_dir / f"{file_stem}_%03d{file_ext}"
                
                    logger.info(f"Splitting {file_path.name} into {segment_time}s chunks...")
                
                    command = [
                        'ffmpeg',
                        '-i', str(file_path),
                        '-f', 'segment',
                        '-segment_time', str(segment_time),
                        '-c', 'copy',
                        '-reset_timestamps', '1',
                        '-map', '0',
                        str(output_pattern)
                    ]
                
                    subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    logger.info(f"Successfully split {file_path.name}")
                
                # Allow NFS/NAS to catch up
                    time.sleep(3)
                
                # Find the generated files
                    generated_files = []
                
                # Retry loop for the first file (000) to handle NAS latency
                    first_part_name = f"{file_stem}_000{file_ext}"
                    first_part_path = file_dir / first_part_name
                
                    for attempt in range(10):
                        if first_part_path.exists():
                            break
                        logger.warning(f"Waiting for {first_part_name} to appear (Attempt {attempt+1}/10)...")
                        time.sleep(1)
                
                # Collect all parts
                    for i in range(1000): # Limit to 1000 parts to be safe
                        part_name = f"{file_stem}_{i:03d}{file_ext}"
                        part_path = file_dir / part_name
                        if part_path.exists():
                            generated_files.append(part_path)
                        else:
                        # If we hit a gap, assume we are done
                        # But check one more ahead just in case of weirdness? 
                        # No, sequential is expected.
                            if i > 0:
                                break
                
                    logger.info(f"Found {len(generated_files)} split parts.")
                    return generated_files
                
                except subprocess.CalledProcessError as e:
                    logger.error(f"FFmpeg split failed: {e}")
                    return []
    
            def _find_split_parts_on_disk(self, file_dir: Path, file_stem: str, file_ext: str):
                """
                Helper to find split audio parts on disk based on a stem and extension.
                Returns a sorted list of Path objects.
                """
                generated_files = []
                for i in range(1000): # Limit to 1000 parts to be safe
                    part_name = f"{file_stem}_{i:03d}{file_ext}"
                    part_path = file_dir / part_name
                    if part_path.exists():
                        generated_files.append(part_path)
                    else:
                    # If we hit a gap, assume we are done
                        if i > 0 or len(generated_files) > 0: # If we found at least one part, and this one is missing, then we're done.
                            break
                generated_files.sort()
                return generated_files
    
            def process_next(self):
                queued = database.get_queued()
                if not queued:
                    return False
                
                transcript = queued[0]
                t_id = transcript['id']
                file_path = Path(transcript['file_path']) # This is the ORIGINAL file path.
    
            # --- Crash Recovery Check ---
            # If the original file_path (the parent) does not exist but it's marked as a split job,
            # it means the splitting occurred, but the worker crashed before fully processing or marking it.
                if not file_path.exists():
                    if transcript['split_total_parts'] > 0: # It's a split job that needs to resume parts
                        logger.warning(f"Original file {file_path.name} not found, but DB entry {t_id} indicates split job. Attempting to resume.")
                    # Ensure status is correct for resumption. If worker just started, status might be 'queued' or 'processing'.
                        if transcript['status'] == 'queued' or transcript['status'] == 'processing':
                            database.update_status(t_id, "processing_split_parts")
                            transcript = database.get_transcript_by_id(t_id) # Refresh transcript data with new status
                    else: # It's a non-split job, and the file is genuinely missing
                        logger.error(f"File not found: {file_path}. Marking as error.")
                        database.update_status(t_id, "error")
                        return True
    
                logger.info(f"Processing: {file_path.name}")
            # Mark as processing (single file) or splitting (if it needs to be split)
                database.update_status(t_id, "processing") 
            
            # Get duration beforehand for progress tracking and splitting
                total_duration = self.get_duration(file_path)
            
                try:
                    max_split_seconds = int(database.get_setting("max_split_seconds") or 3600)
                except ValueError:
                    max_split_seconds = 3600
                
            # List to store paths of text files for merging
                text_parts_to_merge = []
    
            # --- Handle Splitting or Resume Split Processing ---
                if total_duration > max_split_seconds or transcript['split_total_parts'] > 0:
                    if total_duration > max_split_seconds: # Initial split
                        logger.info(f"File {file_path.name} ({total_duration}s) exceeds limit ({max_split_seconds}s). Initiating split.")
                    
                    # Use a safety buffer (30s) for the split segment size to ensure 
                    # resulting chunks are definitely smaller than the threshold, 
                    # preventing infinite re-split loops due to keyframe alignment.
                        safe_segment_time = max(60, max_split_seconds - 30)
                    
                        audio_parts = self.split_media(file_path, safe_segment_time)
                    
                        if not audio_parts:
                            logger.error(f"Failed to split {file_path.name}. Marking as error.")
                            database.update_status(t_id, "error")
                            return True
                    
                    # Update DB for splitting
                        database.update_split_progress(t_id, len(audio_parts), 0, str(audio_parts[0]), 0)
                        database.update_status(t_id, "processing_split_parts")
                    
                    # Delete original
                        try:
                            file_path.unlink()
                            logger.info(f"Deleted original large file: {file_path.name}")
                            send_pushover_notification(
                                "✂️ File Split",
                                f"File: {file_path.name}\nSplit into {len(audio_parts)} parts."
                            )
                        except Exception as e:
                            logger.error(f"Failed to delete original file {file_path.name} after split: {e}")
                            database.update_status(t_id, "error")
                            return True
                    else: # Resuming split processing
                        logger.info(f"Resuming split processing for {file_path.name}. Part {transcript['split_completed_parts']}/{transcript['split_total_parts']}")
                    # Re-discover audio parts from disk
                        file_stem = file_path.stem # original stem, not part stem
                        file_ext = file_path.suffix
                        file_dir = file_path.parent
                        audio_parts = self._find_split_parts_on_disk(file_dir, file_stem, file_ext)
    
                        if not audio_parts:
                            logger.error(f"Could not find any split parts for {file_path.name} to resume. Marking as error.")
                            database.update_status(t_id, "error")
                            return True
    
                    model = self.load_model()
                    if not model:
                        logger.error("Model not initialized. Re-queuing parent file.")
                        database.update_status(t_id, "queued") # Requeue parent
                        time.sleep(10)
                        return True
                    
                # Process each part
                    start_part_index = transcript['split_completed_parts']
                    for i in range(start_part_index, len(audio_parts)):
                        part_path = audio_parts[i]
                        part_txt_path = part_path.with_suffix('.txt')
                    
                        if not part_path.exists():
                            logger.warning(f"Audio part {part_path.name} not found. Skipping.")
                            database.update_split_completed_parts(t_id, i + 1) # Mark as completed to avoid getting stuck
                            continue
    
                        logger.info(f"Transcribing part {i+1}/{len(audio_parts)}: {part_path.name}")
                        database.update_split_current_part_path(t_id, str(part_path))
                    
                    # Send notification for first part or significant part
                        if i == 0 or (i % (len(audio_parts) // 4 + 1)) == 0: # Notify on first, 25%, 50%, 75%
                            send_pushover_notification(
                                f"🎬 Transcribing Part {i+1}/{len(audio_parts)}",
                                f"File: {file_path.name}\nPart: {part_path.name}\nModel: {self.current_model_config.get('size', 'unknown')}"
                            )
    
                        try:
                            segments, info = model.transcribe(str(part_path), beam_size=5)
                            with open(part_txt_path, "w", encoding="utf-8") as f:
                                for segment in segments:
                                    f.write(f"[{segment.start:.2f}s -> {segment.end:.2f}s] {segment.text}\n")
                        
                            logger.info(f"Finished part {i+1}: {part_path.name}")
                            text_parts_to_merge.append(part_txt_path)
                        
                        # Update DB
                            completed_count = i + 1
                            overall_progress = int((completed_count / len(audio_parts)) * 100)
                            database.update_split_progress(t_id, len(audio_parts), completed_count, str(part_path), overall_progress)
                        
                            if database.get_setting("delete_original") == "true":
                                try:
                                    part_path.unlink()
                                    logger.info(f"Deleted audio part: {part_path.name}")
                                except Exception as e:
                                    logger.error(f"Failed to delete audio part {part_path.name}: {e}")
    
                        except Exception as e:
                            logger.error(f"Transcription failed for part {part_path.name}: {e}")
                            database.update_status(t_id, "error")
                            send_pushover_notification(
                                "❌ Transcription Failed (Part)",
                                f"File: {file_path.name}\nPart: {part_path.name}\nError: {str(e)}",
                                priority=1
                            )
                            return True # Move to next job
    
                # --- All parts transcribed, now merge ---
                    logger.info(f"All parts transcribed for {file_path.name}. Merging...")
                    final_txt_path = file_path.with_suffix('.txt')
                    try:
                        with open(final_txt_path, "w", encoding="utf-8") as outfile:
                            for txt_part in sorted(text_parts_to_merge): # Ensure correct order
                                outfile.write(f"--- Part {txt_part.stem.split('_')[-1]} ---\n")
                                outfile.write(txt_part.read_text(encoding="utf-8"))
                                outfile.write("\n\n")
                    
                    # Delete individual text parts
                        for txt_part in text_parts_to_merge:
                            try:
                                txt_part.unlink()
                            except Exception as e:
                                logger.error(f"Failed to delete text part {txt_part.name}: {e}")
    
                        database.update_status(t_id, "completed")
                        database.update_split_progress(t_id, 0, 0, None, 100) # Clear split columns
                        logger.info(f"Successfully merged all parts for {file_path.name}")
                        send_pushover_notification(
                            "✅ Transcription Complete",
                            f"File: {file_path.name}\nMerged all parts."
                        )
                    except Exception as e:
                        logger.error(f"Failed to merge parts for {file_path.name}: {e}")
                        database.update_status(t_id, "error")
                        send_pushover_notification(
                            "❌ Merge Failed",
                            f"File: {file_path.name}\nError: {str(e)}",
                            priority=1
                        )
                    return True # Split file processing complete
    
            # --- Normal single file transcription ---
                send_pushover_notification(
                    "🎬 Starting Transcription",
                    f"File: {file_path.name}\nModel: {self.current_model_config.get('size', 'unknown')}"
                )
            
                model = self.load_model()
                if not model:
                    logger.error("Model not initialized. Re-queuing.")
                    database.update_status(t_id, "queued")
                    time.sleep(10)
                    return True
    
                try:
                    start_time = time.time()
                    segments, info = model.transcribe(str(file_path), beam_size=5)
                
                # Fallback if ffprobe failed but whisper succeeded getting duration
                    if total_duration == 0 and info.duration > 0:
                        total_duration = info.duration
                
                    output_txt = file_path.with_suffix('.txt')
                
                    with open(output_txt, "w", encoding="utf-8") as f:
                        for segment in segments:
                            f.write(f"[{segment.start:.2f}s -> {segment.end:.2f}s] {segment.text}\n")
                        # Update progress
                            if total_duration > 0:
                                progress = int((segment.end / total_duration) * 100)
                                database.update_progress(t_id, progress)
                
                # Ensure 100% at the end
                    database.update_progress(t_id, 100)
                
                    duration = time.time() - start_time
                    logger.info(f"Finished: {file_path.name} in {duration:.2f}s")
                    database.update_status(t_id, "completed")
                
                    send_pushover_notification(
                        "✅ Transcription Complete",
                        f"File: {file_path.name}\nDuration: {duration:.1f}s"
                    )
                
                    if database.get_setting("delete_original") == "true":
                        try:
                            file_path.unlink()
                            logger.info(f"Deleted original file: {file_path.name}")
                        except Exception as e:
                            logger.error(f"Failed to delete original: {e}")
                        
                except Exception as e:
                    logger.error(f"Transcription failed: {e}")
                    database.update_status(t_id, "error")
                    send_pushover_notification(
                        "❌ Transcription Failed",
                        f"File: {file_path.name}\nError: {str(e)}",
                        priority=1
                    )
                
                return True
    
            def scanner_loop(self):
                """Background loop for scanning folders."""
                logger.info("Scanner thread started.")
                while True:
                    try:
                        self.scan_folders()
                    except Exception as e:
                        logger.error(f"Error in scanner loop: {e}")
                    time.sleep(self.scan_interval)
    
            def run(self):
                setup_logging() # Initial setup
            
                conn = database.get_db_connection()
            # Mark jobs that were interrupted (stuck in processing) as 'error' so they don't cause infinite crash loops.
                conn.execute("UPDATE transcripts SET status = 'error' WHERE status = 'processing'")
                conn.commit()
                conn.close()
            
                send_pushover_notification("🚀 Transcription Manager Started", "Unified worker is now running.")
            
            # Start scanner in separate thread
                scanner_thread = threading.Thread(target=self.scanner_loop, daemon=True)
                scanner_thread.start()
            
                logger.info("Worker processing loop started.")
                while True:
                # Processing loop blocks here while working, but scanner thread keeps running
                    did_work = self.process_next()
                    if not did_work:
                        time.sleep(2) # Short sleep if queue empty
    
    if __name__ == "__main__":
        database.create_schema()
        worker = TranscriptionWorker()
        worker.run()