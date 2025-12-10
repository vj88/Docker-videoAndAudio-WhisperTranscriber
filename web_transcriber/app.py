from flask import Flask, render_template, redirect, url_for, flash, request, Response, jsonify
import database
from pathlib import Path
import json
import os
import math
import collections
import pytz
import re

app = Flask(__name__)
app.secret_key = "super_secret_key_change_this_in_prod"

# Helper to read logs
def get_log_content(log_type="worker", lines=100):
    log_file = Path(f"/app/logs/{log_type}.log")
    if not log_file.exists():
        return ["Log file not found."]
    
    try:
        # Efficiently read last N lines
        with open(log_file, "r", encoding="utf-8", errors="replace") as f:
            # This is a simple implementation, for very large files consider 'deque' or seeking
            return collections.deque(f, maxlen=lines)
    except Exception as e:
        return [f"Error reading log: {e}"]

@app.route('/')
def index():
    search_query = request.args.get('q', '').strip()
    view_mode = request.args.get('view', 'list')
    try:
        page = int(request.args.get('page', 1))
        per_page = int(request.args.get('per_page', 20))
    except ValueError:
        page = 1
        per_page = 20

    # Queued items logic
    # Fetch ALL queued items
    # Status can be 'queued', 'processing_split_parts', 'processing'
    all_queued = database.search_transcripts_with_status_list(
        status_list=['queued', 'processing_split_parts', 'processing'], 
        search_query=search_query
    )
    
    # Filter processing items to only those that aren't split parents
    # The 'processing_split_parts' status will handle its own progress.
    # We want to show normal 'processing' separately if it exists.
    # No, all_queued should contain all these statuses.
    
    # Calculate stats for pagination
    total_queued_items = len(all_queued)
    total_pages = math.ceil(total_queued_items / per_page) if per_page > 0 else 1
    
    queued = []
    queued_by_folder = {}

    if view_mode == 'folder':
        for item in all_queued:
            folder = os.path.dirname(item['file_path'])
            if folder not in queued_by_folder:
                queued_by_folder[folder] = []
            queued_by_folder[folder].append(item)
        queued_by_folder = dict(sorted(queued_by_folder.items()))
    else:
        # List view pagination
        start = (page - 1) * per_page
        end = start + per_page
        queued = all_queued[start:end]

    processing = database.search_transcripts(status='processing', search_query=search_query)
    # Filter out items that are actually processing_split_parts from 'processing' list
    # Because processing_split_parts will be in 'queued' now.
    processing = [item for item in processing if item['split_total_parts'] == 0]

    error = database.search_transcripts(status='error', search_query=search_query)
    
    # Completed (recent)
    completed_recent = database.search_transcripts(status='completed', search_query=search_query, limit=5)

    return render_template('index.html', 
                           queued=queued, 
                           queued_by_folder=queued_by_folder,
                           view_mode=view_mode,
                           page=page,
                           per_page=per_page,
                           total_pages=total_pages,
                           total_queued=total_queued_items,
                           processing=processing, 
                           completed=completed_recent, 
                           error=error, 
                           search_query=search_query)

@app.route('/history')
def history():
    search_query = request.args.get('q', '').strip()
    completed = database.search_transcripts(status='completed', search_query=search_query)
    return render_template('history.html', completed=completed, search_query=search_query)

@app.route('/logs')
def logs():
    return render_template('logs.html')

@app.route('/api/logs')
def api_logs():
    log_type = request.args.get('type', 'worker')
    try:
        lines = int(request.args.get('lines', 100))
    except ValueError:
        lines = 100
    content = get_log_content(log_type, lines=lines)
    return jsonify({"content": "".join(content)})

@app.route('/api/status')
def api_status():
    processing = database.search_transcripts_with_status_list(status_list=['processing', 'processing_split_parts'])
    # Optimization: Just get the count for queued items
    queued_count = database.count_transcripts(status='queued')
    
    # Convert Row objects to dicts
    processing_list = [dict(row) for row in processing]
    
    return jsonify({
        "processing": processing_list,
        "queued_count": queued_count
    })

@app.route('/promote/<int:transcript_id>')
def promote(transcript_id):
    conn = database.get_db_connection()
    max_priority = conn.execute('SELECT MAX(priority) as max_p FROM transcripts').fetchone()['max_p'] or 0
    conn.execute('UPDATE transcripts SET priority = ? WHERE id = ?', (max_priority + 1, transcript_id))
    conn.commit()
    conn.close()
    flash('Transcript promoted to top of queue.', 'success')
    return redirect(url_for('index'))

@app.route('/delete/<int:transcript_id>')
def delete(transcript_id):
    database.delete_transcript(transcript_id)
    flash('Transcript deleted from database.', 'success')
    # Return to the page we came from if possible
    if "history" in request.referrer:
        return redirect(url_for('history'))
    return redirect(url_for('index'))

@app.route('/retry/<int:transcript_id>')
def retry(transcript_id):
    database.update_status(transcript_id, 'queued')
    flash('Transcript re-queued.', 'success')
    return redirect(url_for('index'))

@app.route('/view/<int:transcript_id>')
def view_transcript(transcript_id):
    transcript = database.get_transcript_by_id(transcript_id)
    if transcript:
        transcript_path = Path(transcript['file_path']).with_suffix('.txt')
        if transcript_path.exists():
            content = transcript_path.read_text(encoding='utf-8')
            return render_template('view_transcript.html', transcript=transcript, content=content)
        else:
            flash('Transcript file not found on disk.', 'error')
    else:
        flash('Transcript entry not found.', 'error')
    return redirect(url_for('history'))

@app.route('/settings', methods=['GET', 'POST'])
def settings():
    if request.method == 'POST':
        database.update_setting('model_size', request.form['model_size'])
        database.update_setting('device', request.form['device'])
        database.update_setting('compute_type', request.form['compute_type'])
        database.update_setting('max_split_seconds', request.form['max_split_seconds'])
        database.update_setting('delete_original', request.form.get('delete_original', 'false'))
        
        # Logging settings
        database.update_setting('log_timezone', request.form['log_timezone'])
        database.update_setting('log_retention_days', request.form['log_retention_days'])
        database.update_setting('log_rotation_hours', request.form['log_rotation_hours'])
        
        # Pushover setting
        database.update_setting('pushover_enabled', request.form.get('pushover_enabled', 'false'))
        database.update_setting('pushover_notify_on_add', request.form.get('pushover_notify_on_add', 'false'))
        database.update_setting('pushover_notify_on_start', request.form.get('pushover_notify_on_start', 'false'))
        database.update_setting('pushover_notify_on_complete', request.form.get('pushover_notify_on_complete', 'false'))
        database.update_setting('pushover_notify_on_error', request.form.get('pushover_notify_on_error', 'false'))
        database.update_setting('pushover_summary_interval', request.form['pushover_summary_interval'])
        
        # Scanner settings
        database.update_setting('scan_interval', request.form['scan_interval'])
        database.update_setting('missing_file_action', request.form['missing_file_action'])
        
        folders = request.form['folders']
        try:
            json.loads(folders) # Validate JSON
            database.update_setting('folders', folders)
            flash('Settings updated successfully.', 'success')
        except json.JSONDecodeError:
            flash('Invalid JSON for folders.', 'error')
            
        return redirect(url_for('settings'))

    all_settings = database.get_all_settings()
    # Pass common timezones to the template
    common_timezones = pytz.common_timezones
    return render_template('settings.html', settings=all_settings, timezones=common_timezones)

if __name__ == '__main__':
    database.create_schema()
    app.run(host='0.0.0.0', port=5000)
