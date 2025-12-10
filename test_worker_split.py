import unittest
from unittest.mock import MagicMock, patch, ANY
import sys
import os
from pathlib import Path
import shutil

# Ensure we can import web_transcriber
sys.path.append(os.path.join(os.getcwd(), 'web_transcriber'))

# We need to mock database module BEFORE importing worker because worker imports it at top level
sys.modules['database'] = MagicMock()
sys.modules['faster_whisper'] = MagicMock()

import worker
from worker import TranscriptionWorker

class TestSplitWorker(unittest.TestCase):
    def setUp(self):
        # Setup a dummy worker instance
        self.worker = TranscriptionWorker()
        
        # Setup a real temp base for testing directory creation
        self.worker.temp_split_base = Path("./test_temp_splits")
        if self.worker.temp_split_base.exists():
            shutil.rmtree(self.worker.temp_split_base)
        self.worker.temp_split_base.mkdir()
        
        # Mock database responses
        worker.database.get_setting.side_effect = self.mock_get_setting
        
        # Mock settings
        self.settings = {
            "max_split_seconds": "10", 
            "delete_original": "false",
            "model_size": "tiny",
            "device": "cpu",
            "compute_type": "int8"
        }

    def tearDown(self):
        if self.worker.temp_split_base.exists():
            shutil.rmtree(self.worker.temp_split_base)

    def mock_get_setting(self, key):
        return self.settings.get(key)

    @patch('worker.subprocess.run')
    def test_process_next_splits_files_to_temp_dir(self, mock_subprocess):
        # Create a dummy source file
        test_file = Path("test_audio.mp3")
        test_file.touch()
        
        try:
            # Mock get_queued to return our test file
            worker.database.get_queued.return_value = [{
                'id': 123,
                'file_path': str(test_file.absolute()),
                'status': 'queued',
                'split_total_parts': 0,
                'split_completed_parts': 0
            }]
            
            # Mock get_duration to return a large value (forcing split)
            self.worker.get_duration = MagicMock(return_value=100.0)
            
            # Mock split_media to simulate creating files in the output directory
            # We want to verify that 'output_dir' passed to it is indeed inside our temp_split_base
            def mock_split_media(file_path, segment_time, output_dir):
                print(f"DEBUG: split_media called with output_dir={output_dir}")
                # Create fake split files
                (output_dir / "test_audio_000.mp3").touch()
                (output_dir / "test_audio_001.mp3").touch()
                return [output_dir / "test_audio_000.mp3", output_dir / "test_audio_001.mp3"]
                
            self.worker.split_media = MagicMock(side_effect=mock_split_media)
            
            # Run process_next
            self.worker.process_next()
            
            # Verification
            expected_temp_dir = self.worker.temp_split_base / "123"
            
            # Check if split_media was called with the correct temp directory
            self.worker.split_media.assert_called_once()
            call_args = self.worker.split_media.call_args
            # output_dir is the 3rd argument
            actual_output_dir = call_args[0][2]
            
            self.assertEqual(actual_output_dir, expected_temp_dir)
            self.assertTrue(expected_temp_dir.exists())
            
        finally:
            if test_file.exists():
                test_file.unlink()

if __name__ == '__main__':
    unittest.main()
