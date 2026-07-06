import sys
from pathlib import Path
import pytest
from unittest.mock import patch, MagicMock

from backend.cli import main

def test_cli_help(capsys):
    """
    Test that running the CLI with no args prints help and exits.
    """
    with patch.object(sys, "argv", ["sortify"]):
        with pytest.raises(SystemExit) as exc_info:
            main()
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert "Available subcommands" in captured.out


def test_cli_doctor_output(capsys):
    """
    Test that the doctor command prints version, local paths, and dependencies correctly.
    """
    with patch.object(sys, "argv", ["sortify", "doctor"]), \
         patch("backend.llm_reasoner._get_ollama_model", return_value="llama3.2"):
        
        main()
        
        captured = capsys.readouterr()
        # Verify doctor output checks
        assert "SORTIFY SYSTEM DIAGNOSTIC REPORT" in captured.out
        assert "Sortify CLI Version: 1.0.0" in captured.out
        assert "Ollama Service" in captured.out
        assert "llama3.2" in captured.out
        assert "Current directory" in captured.out
        assert "Write permission" in captured.out
        assert "FastMCP framework" in captured.out


def test_cli_scan_invalid_folder():
    """
    Test that scanning an invalid directory returns an error.
    """
    with patch.object(sys, "argv", ["sortify", "scan", "nonexistent_folder_path_12345"]):
        with pytest.raises(SystemExit) as exc_info:
            main()
        assert exc_info.value.code == 1
