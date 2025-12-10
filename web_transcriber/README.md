# Transcription Manager

This is a unified Transcription Manager that runs in a Docker container. It includes:
1.  **Web Interface**: Manage queue, view transcripts, configure settings.
2.  **Worker**: Background process that scans for files and transcribes them using `faster-whisper`.

## Features
- **Faster Transcription**: Uses `faster-whisper` (CTranslate2) for up to 4x speedup over standard Whisper.
- **Web Management**:
    - View Queue, In Progress, and Completed files.
    - "Promote to Top" to prioritize urgent files.
    - Delete files/entries.
    - Configure Model Size (Tiny -> Large-v3), Device (CPU/GPU), and Watch Folders via UI.
- **Automatic Scanning**: Watches configured folders for new media files.

## Installation & Usage

1.  **Build the Container**:
    ```bash
    docker-compose up -d --build
    ```

2.  **Access the Interface**:
    Open `http://localhost:5000` (or your server's IP).

3.  **Configuration**:
    Go to the **Settings** page to:
    - Add/Remove folders to watch.
    - Change the Model Size (default: `base`).
    - Enable "Delete Original" (default: `true`).

## Migration from Old System
- **Disable Cron**: If you had a cronjob running `transcription_manager.py`, **disable it**. This container runs its own continuous worker.
- **Files**: The container expects access to `/mnt/nas/...`. The `docker-compose.yml` mounts this path. Ensure your user has permissions.

## Troubleshooting
- **Logs**: Check logs with `docker-compose logs -f`.
- **Database**: The state is stored in `transcripts.db` in this directory.
