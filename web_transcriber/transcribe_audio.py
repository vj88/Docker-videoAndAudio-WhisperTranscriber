#!/usr/bin/env python3
import argparse
import subprocess
import os
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="Transcribe a single audio or video file using a Dockerized Whisper.")
    parser.add_argument("--input", required=True, help="Path to the input media file.")
    parser.add_argument("--output-dir", required=True, help="Directory to save the transcript.")
    parser.add_argument("--image-name", default="whisper-transcriber:latest", help="Name of the Docker image to use.")
    parser.add_argument("--model", default="base", help="Whisper model to use.")
    parser.add_argument("--gpu", action="store_true", help="Enable GPU support in Docker.")
    parser.add_argument("--diarization", action="store_true", help="Enable diarization.")
    parser.add_argument("--delete-original", action="store_true", help="Delete the original media file after successful transcription.")
    
    args = parser.parse_args()

    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    
    # The container needs to access the input file and the output directory.
    # We mount the parent directory of the input file and the output directory.
    input_mount = Path(input_path.parent).resolve()
    output_mount = output_dir.resolve()
    
    # Path inside the container
    container_input_path = f"/media/{input_path.name}"
    container_output_dir = "/media/output"

    docker_command = [
        "docker", "run", "--rm",
        "-v", f"{input_mount}:/media",
        "-v", f"{output_mount}:{container_output_dir}",
    ]

    if args.gpu:
        docker_command.append("--gpus=all")

    docker_command.extend([args.image_name])

    command_args = [
        "--input", container_input_path,
        "--output_dir", container_output_dir,
        "--model", args.model,
    ]

    if args.diarization:
        # This is a placeholder for how diarization might be enabled.
        # The actual implementation inside the docker container would need to handle this.
        # For now, we assume the whisper script inside docker takes this flag.
        command_args.append("--diarization")

    docker_command.extend(command_args)
        
    print(f"Running command: {' '.join(docker_command)}")

    try:
        subprocess.run(docker_command, check=True, capture_output=True, text=True)
        print(f"Transcription successful for {input_path.name}")
        if args.delete_original:
            os.remove(input_path)
            print(f"Deleted original file: {input_path}")
    except subprocess.CalledProcessError as e:
        print(f"Transcription failed for {input_path.name}")
        print(f"Stderr: {e.stderr}")
        raise

if __name__ == "__main__":
    main()
