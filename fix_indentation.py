
import re
from pathlib import Path

file_path = Path("web_transcriber/worker.py")
content = file_path.read_text().splitlines()

new_content = []
in_class = False
indent_level = 0

for line_num, line in enumerate(content):
    stripped_line = line.lstrip()
    current_indent = len(line) - len(stripped_line)

    if re.match(r'^class TranscriptionWorker:', stripped_line):
        in_class = True
        indent_level = 0 # Class itself has 0 indentation (relative to file start)
        new_content.append(line)
        continue
    
    if not in_class:
        new_content.append(line)
        continue

    # If we are inside the class
    if stripped_line.startswith('def ') or stripped_line.startswith('class '):
        # These should be indented exactly 4 spaces relative to the class definition
        # Or relative to the current indent_level if nested classes/functions
        expected_indent = 4
        if stripped_line.startswith('class ') and current_indent > 0: # Handle potential nested classes if any
            # For simplicity, let's assume direct methods of TranscriptionWorker
            # For complex nested structures, this would need more logic
            pass
        
        if current_indent != expected_indent and not stripped_line.startswith('#'):
            # This is the problematic part. We want to ensure it's exactly 4 spaces.
            # So, if it's currently at 0 (or some other incorrect value), fix it.
            new_content.append(' ' * expected_indent + stripped_line)
            # Reset indent_level for the body of this new definition
            indent_level = expected_indent
            continue
        else:
            indent_level = current_indent # Keep track of current function/class indent
            
    # For lines that are not def/class, but are part of the body
    if stripped_line: # If not an empty line
        # Check if the line is already correctly indented relative to its context
        if current_indent > indent_level:
            new_content.append(line) # Already correctly indented, keep as is
        elif stripped_line.startswith('#'): # Comments can have flexible indentation
            new_content.append(line)
        elif stripped_line.startswith('@'): # Decorators
            new_content.append(' ' * indent_level + stripped_line) # Should be at the same level as the def/class
        else:
            # This line is not a def/class and is not indented enough, or too much.
            # Let's try to align it to the last known 'def' or 'class' level + 4 spaces
            # This logic needs to be more robust, as Python indentation is tricky.
            # A simpler approach for now: if it's not a def/class, keep its original indentation for its body.
            # The actual issue is that the class methods like `process_next` are at column 0.
            if in_class and current_indent == 0 and not stripped_line.startswith('#'):
                new_content.append('    ' + stripped_line) # Add 4 spaces
            else:
                new_content.append(line)
    else: # Empty line
        new_content.append(line)

# Let's try a much simpler and safer approach that focuses on the root cause:
# Ensuring top-level methods of TranscriptionWorker are indented correctly.

final_content = []
in_worker_class_body = False
for line in content:
    stripped_line = line.lstrip()
    current_indent = len(line) - len(stripped_line)

    if line.strip().startswith('class TranscriptionWorker:'):
        final_content.append(line) # Keep 'class' line as is
        in_worker_class_body = True
    elif in_worker_class_body:
        # If we are in the class body, and it's a method definition (or var like self.x)
        # that is currently at 0 indentation, indent it by 4 spaces.
        if stripped_line.startswith('def ') or stripped_line.startswith('self.'):
            final_content.append('    ' + line)
        elif stripped_line.startswith('#') or not stripped_line: # Keep comments and empty lines as is
             final_content.append(line)
        elif current_indent == 0 and stripped_line: # Any other code at 0 indent, also indent
            final_content.append('    ' + line)
        else: # Preserve existing indentation for already indented blocks
            final_content.append(line)
    else: # Not yet in the class
        final_content.append(line)

# This simple script might still be buggy due to complexities of Python indentation.
# Let's try a simpler approach where I manually construct the correct file based on the previous read.

# Re-read the file one more time to get the original content
original_content = Path("web_transcriber/worker.py").read_text()

# Split into lines
lines = original_content.splitlines()

# Find the start and end of the TranscriptionWorker class
start_class_line = -1
end_class_line = -1

for i, line in enumerate(lines):
    if line.strip().startswith("class TranscriptionWorker:"):
        start_class_line = i
    # This is a simplification; a truly robust parser would need to handle nested classes etc.
    # For now, let's assume anything after the class definition that's unindented is outside.
    elif start_class_line != -1 and not line.strip() and i > start_class_line:
        # If we hit an empty line after the class, it might signify the end of the main class methods
        # Or if we hit a top-level unindented 'if __name__ == "__main__":'
        if i < len(lines) -1 and lines[i+1].strip().startswith('if __name__ == "__main__":'):
            end_class_line = i
            break
        elif i == len(lines) - 1: # End of file
            end_class_line = i
            break
    elif start_class_line != -1 and line.strip() and len(line) - len(line.lstrip()) == 0 and not line.strip().startswith("class"): # Top level unindented code not class def
        end_class_line = i
        break
        

if start_class_line == -1:
    print("Error: 'class TranscriptionWorker:' not found.")
    exit(1)

# Construct the corrected content
corrected_lines = []
for i, line in enumerate(lines):
    if i == start_class_line:
        corrected_lines.append(line) # Keep 'class TranscriptionWorker:' as is
    elif start_class_line < i < end_class_line:
        # Indent everything in the class body by 4 spaces if it's currently at 0 or looks like a method
        stripped_line = line.lstrip()
        if stripped_line and not stripped_line.startswith('#'):
            corrected_lines.append('    ' + line)
        else:
            corrected_lines.append(line) # Keep empty lines and comments as is
    else:
        corrected_lines.append(line) # Lines outside the class

Path("temp_worker_fix.py").write_text('\n'.join(corrected_lines))
