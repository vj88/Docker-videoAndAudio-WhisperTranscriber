

import os
import sys
import argparse
from pathlib import Path

# --- CONFIGURATION ---
# This is the prompt that will be used to generate the summary.
# It is designed to be detailed to get the best possible output.
ANALYSIS_PROMPT = """
Analyze the following podcast transcript and provide a deep, well-structured summary. The summary should be comprehensive and act as a detailed guide to the episode's content.

Your output should be a text file, organized into the following sections:

1.  **High-Level Summary:**
    A one-paragraph overview of the entire episode, including the main purpose and key takeaways.

2.  **Main Topics Discussed:**
    List the primary topics and sub-topics. For each topic, provide a detailed breakdown of what was discussed, including the key arguments, viewpoints, and any conclusions reached. Structure this as a nested list.
    Example:
    *   **Topic A:**
        *   Detailed summary of the discussion around Topic A.
        *   **Sub-topic A.1:** Further details and nuances.

3.  **Key Facts and Statements:**
    Extract a bullet-point list of the most important factual statements, data points, or definitive claims made during the episode. Each point should be concise and clear.

4.  **Significant Questions and Answers:**
    Identify any direct questions that were asked and provide the corresponding answers that were given. If a question wasn't answered directly, note that.
    Format:
    *   **Q:** [The question that was asked?]
        **A:** [The answer that was provided.]

5.  **Actionable Advice or Key Takeaways:**
    List any actionable advice, recommendations, or key principles that the listener is encouraged to apply.

6.  **Notable Quotes:**
    Pull out 3-5 of the most impactful or representative quotes from the transcript. Include who said it, if possible.
    Format:
    *   "[The full quote.]" - Speaker Name

Please ensure the analysis is thorough. The goal is to create a document that is more useful than the raw transcript for someone who wants to understand the episode's content without listening to it.
"""

def analyze_transcript(transcript_content: str) -> str:
    """
    This function performs the core analysis of the transcript.
    In this version, it structures the content for a manual copy-paste into an LLM.
    A more advanced version could replace this with a direct API call to a service like Gemini.
    """
    # This is where the magic happens. For now, we are preparing a package
    # for the user to manually give to an LLM.
    request_package = f"""
--------------------------------------------------------------------------------
--- START OF ANALYSIS REQUEST ---
--------------------------------------------------------------------------------

**PROMPT:**
{ANALYSIS_PROMPT}

**TRANSCRIPT TO ANALYZE:**
```
{transcript_content}
```

--------------------------------------------------------------------------------
--- END OF ANALYSIS REQUEST ---
--------------------------------------------------------------------------------

**ACTION REQUIRED:**
Copy the complete text above (from "START OF ANALYSIS REQUEST" to "END OF ANALYSIS REQUEST") and paste it into a large language model (like the one you are interacting with now) to get the summary.

"""
    return request_package


def main():
    parser = argparse.ArgumentParser(
        description="Analyzes podcast transcripts and generates detailed summaries.",
        formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("podcast_dir", help="The root directory containing podcast transcripts.")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing summary files.")
    
    args = parser.parse_args()

    podcast_root = Path(args.podcast_dir)
    if not podcast_root.is_dir():
        print(f"Error: Directory not found at '{args.podcast_dir}'")
        sys.exit(1)

    print(f"Starting transcript analysis for: {podcast_root}")

    transcript_files = list(podcast_root.rglob("*.txt"))
    files_to_process = []

    for file in transcript_files:
        if file.name.startswith("_Summary_"):
            continue # Skip already summarized files
        
        summary_filename = f"_Summary_{file.name}"
        summary_path = file.parent / summary_filename
        
        if summary_path.exists() and not args.overwrite:
            print(f"Skipping (summary already exists): {file.name}")
            continue
            
        files_to_process.append(file)

    if not files_to_process:
        print("No new transcripts to summarize.")
        return

    print(f"Found {len(files_to_process)} transcripts to process.")
    
    for transcript_path in files_to_process:
        print(f"\n--- Processing: {transcript_path.name} ---")
        try:
            content = transcript_path.read_text(encoding='utf-8')
            
            # Here, we generate the text that the user will copy-paste.
            analysis_request = analyze_transcript(content)
            
            summary_filename = f"_Summary_{transcript_path.name}"
            summary_path = transcript_path.parent / summary_filename

            print(analysis_request)
            print(f"ACTION: A prompt has been generated based on the content of '{transcript_path.name}'.")
            print("Please copy the text block above and paste it into your LLM to get the analysis.")
            print(f"After you receive the summary, save it as: {summary_path}")
            
            # In a real-world, automated scenario, you'd have an API call here.
            # For this interactive session, we stop and let the user handle the AI part.
            user_input = input("\nPress Enter to continue to the next file, or 'q' to quit... ")
            if user_input.lower() == 'q':
                print("Quitting.")
                break

        except Exception as e:
            print(f"Error processing file {transcript_path}: {e}")
            continue

if __name__ == "__main__":
    main()
