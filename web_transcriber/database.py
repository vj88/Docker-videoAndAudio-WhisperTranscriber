import sqlite3
import os
import json
from pathlib import Path

DB_FILE = "transcripts.db"

# Default configuration
DEFAULT_FOLDERS = [
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/Podcasts", "recursive": True},
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/FinishedAudio", "recursive": False},
    {"path": "/mnt/nas/Podcast-Transcript/media_downloads/YouTube", "recursive": True},
    {"path": "/mnt/nas/Video-Transcript/", "recursive": True},
]

DEFAULT_SETTINGS = {
    "model_size": "base",
    "device": "cpu",
    "compute_type": "int8",
    "folders": json.dumps(DEFAULT_FOLDERS),
    "delete_original": "true",
    "log_timezone": "UTC",
    "log_retention_days": "7",
    "log_rotation_hours": "24",
    "max_split_seconds": "3600",
    "pushover_enabled": "true",
    "scan_interval": "60",
    "missing_file_action": "tag_missing",
    "pushover_notify_on_start": "true",
    "pushover_notify_on_complete": "true",
    "pushover_notify_on_error": "true",
    "pushover_notify_on_add": "true",
    "pushover_summary_interval": "0"
}

SUPPORTED_EXTENSIONS = ('.mp3', '.mp4', '.wav', '.m4a', '.flac', '.mov', '.avi', '.mkv')

def get_db_connection():
    """Establishes a connection to the database."""
    conn = sqlite3.connect(DB_FILE, timeout=30.0) # Increased timeout for concurrency
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000") # 30 seconds
    return conn

def create_schema():
    """Creates the database schema if it doesn't exist."""
    conn = get_db_connection()
    
    # Enable WAL mode for better concurrency
    conn.execute("PRAGMA journal_mode=WAL")
    
    # Transcripts Table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS transcripts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_path TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL,
            progress INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            priority INTEGER DEFAULT 0
        )
    ''')

    # Ensure progress column exists (migration for existing DBs)
    try:
        conn.execute("ALTER TABLE transcripts ADD COLUMN progress INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass # Column likely already exists

    # Ensure split-related columns exist (migration for existing DBs)
    try:
        conn.execute("ALTER TABLE transcripts ADD COLUMN split_total_parts INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    try:
        conn.execute("ALTER TABLE transcripts ADD COLUMN split_completed_parts INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    try:
        conn.execute("ALTER TABLE transcripts ADD COLUMN split_current_part_path TEXT DEFAULT NULL")
    except sqlite3.OperationalError:
        pass

    # Settings Table
    conn.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    
    # Insert defaults if not exist
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))
        
    conn.commit()
    conn.close()

def get_setting(key):
    conn = get_db_connection()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row['value'] if row else None

def update_setting(key, value):
    conn = get_db_connection()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()

def get_all_settings():
    conn = get_db_connection()
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    conn.close()
    return {row['key']: row['value'] for row in rows}

def add_file(file_path, status="queued", priority=0):
    conn = get_db_connection()
    try:
        conn.execute("INSERT INTO transcripts (file_path, status, priority) VALUES (?, ?, ?)", (str(file_path), status, priority))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False # Already exists
    finally:
        conn.close()

def update_status(transcript_id, status):
    conn = get_db_connection()
    conn.execute('UPDATE transcripts SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (status, transcript_id))
    conn.commit()
    conn.close()

def update_progress(transcript_id, progress):
    conn = get_db_connection()
    conn.execute('UPDATE transcripts SET progress = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (progress, transcript_id))
    conn.commit()
    conn.close()

def update_split_total_parts(transcript_id, count):
    conn = get_db_connection()
    conn.execute('UPDATE transcripts SET split_total_parts = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (count, transcript_id))
    conn.commit()
    conn.close()

def update_split_completed_parts(transcript_id, count):
    conn = get_db_connection()
    conn.execute('UPDATE transcripts SET split_completed_parts = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (count, transcript_id))
    conn.commit()
    conn.close()

def update_split_current_part_path(transcript_id, path):
    conn = get_db_connection()
    conn.execute('UPDATE transcripts SET split_current_part_path = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (path, transcript_id))
    conn.commit()
    conn.close()

def update_split_progress(transcript_id, total_parts, completed_parts, current_part_path, overall_progress):
    conn = get_db_connection()
    conn.execute(
        'UPDATE transcripts SET split_total_parts = ?, split_completed_parts = ?, split_current_part_path = ?, progress = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
        (total_parts, completed_parts, current_part_path, overall_progress, transcript_id)
    )
    conn.commit()
    conn.close()

def delete_transcript(transcript_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM transcripts WHERE id = ?', (transcript_id,))
    conn.commit()
    conn.close()

def get_queued():
    conn = get_db_connection()
    queued = conn.execute('SELECT * FROM transcripts WHERE status = "queued" ORDER BY priority DESC, created_at ASC').fetchall()
    conn.close()
    return queued

def get_transcript_by_id(t_id):
    conn = get_db_connection()
    t = conn.execute('SELECT * FROM transcripts WHERE id = ?', (t_id,)).fetchone()
    conn.close()
    return t

def count_transcripts(status=None, search_query=None):
    """
    Count function for transcripts matching criteria.
    """
    conn = get_db_connection()
    query = "SELECT COUNT(*) as count FROM transcripts WHERE 1=1"
    params = []

    if status:
        query += " AND status = ?"
        params.append(status)
    
    if search_query:
        query += " AND file_path LIKE ?"
        params.append(f"%{search_query}%")
        
    result = conn.execute(query, params).fetchone()
    conn.close()
    return result['count'] if result else 0

def search_transcripts(status=None, search_query=None, limit=None, offset=None):
    """
    Generic search function for transcripts.
    """
    conn = get_db_connection()
    query = "SELECT * FROM transcripts WHERE 1=1"
    params = []

    if status:
        query += " AND status = ?"
        params.append(status)
    
    if search_query:
        query += " AND file_path LIKE ?"
        params.append(f"%{search_query}%")
    
    # Sorting
    if status == 'queued':
        query += " ORDER BY priority DESC, created_at ASC"
    else:
        query += " ORDER BY updated_at DESC"
        
    if limit:
        query += " LIMIT ?"
        params.append(limit)
    
    if offset:
        query += " OFFSET ?"
        params.append(offset)

    results = conn.execute(query, params).fetchall()
    conn.close()
    return results

def search_transcripts_with_status_list(status_list=None, search_query=None, limit=None, offset=None):
    """
    Generic search function for transcripts, supporting multiple statuses.
    """
    conn = get_db_connection()
    query = "SELECT * FROM transcripts WHERE 1=1"
    params = []

    if status_list:
        placeholders = ','.join('?' for _ in status_list)
        query += f" AND status IN ({placeholders})"
        params.extend(status_list)
    
    if search_query:
        query += " AND file_path LIKE ?"
        params.append(f"%{search_query}%")
    
    # Sorting: Prioritize processing and then by priority/creation time
    query += " ORDER BY CASE WHEN status = 'processing_split_parts' THEN 1 WHEN status = 'processing' THEN 2 WHEN status = 'queued' THEN 3 ELSE 4 END, priority DESC, created_at ASC"
        
    if limit:
        query += " LIMIT ?"
        params.append(limit)
    
    if offset:
        query += " OFFSET ?"
        params.append(offset)

    results = conn.execute(query, params).fetchall()
    conn.close()
    return results

def get_recent_stats(hours):
    """Get stats for the last N hours."""
    conn = get_db_connection()
    try:
        # SQLite modifiers: '-X hours'
        time_modifier = f"-{hours} hours"
        
        completed = conn.execute(
            "SELECT COUNT(*) as count FROM transcripts WHERE status = 'completed' AND updated_at >= datetime('now', ?)", 
            (time_modifier,)
        ).fetchone()['count']
        
        errors = conn.execute(
            "SELECT COUNT(*) as count FROM transcripts WHERE status = 'error' AND updated_at >= datetime('now', ?)", 
            (time_modifier,)
        ).fetchone()['count']
        
        return {"completed": completed, "errors": errors}
    finally:
        conn.close()
