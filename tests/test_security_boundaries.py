import os
import tempfile
import re
from pathlib import Path
import pytest

from backend.mcp_server import (
    is_safe_path,
    is_protected_path,
    validate_move_plan,
    check_path_collision,
    sanitize_folder_name,
    simulate_move_plan,
    analyze_semantic_clusters,
)
from backend.models import FileRecord

# 1. Test is_safe_path (Root Sandboxing & Traversal Rejection)
def test_is_safe_path():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir).resolve()
        
        # Safe nested paths
        safe_file = root / "file.txt"
        safe_nested = root / "subdir" / "another.txt"
        assert is_safe_path(str(root), str(safe_file)) is True
        assert is_safe_path(str(root), str(safe_nested)) is True
        assert is_safe_path(str(root), str(root)) is True
        
        # Unsafe sibling path
        sibling = root.parent / "escaped_sibling"
        assert is_safe_path(str(root), str(sibling)) is False
        
        # Unsafe directory traversal
        traversal = root / "subdir" / ".." / ".." / "escaped"
        assert is_safe_path(str(root), str(traversal)) is False
        
        # Symlink escape prevention check
        with tempfile.TemporaryDirectory() as external_dir:
            ext_path = Path(external_dir).resolve()
            ext_file = ext_path / "outside.txt"
            ext_file.write_text("secret outside root")
            
            # Symlink inside root pointing to file outside root
            link_path = root / "inside_symlink.txt"
            try:
                os.symlink(str(ext_file), str(link_path))
                # The resolved symlink targets outside root, so is_safe_path should return False
                assert is_safe_path(str(root), str(link_path)) is False
            except OSError:
                # Symlink creation may fail on Windows without Admin privileges, skip symlink assertion
                pass


# 2. Test is_protected_path (Protected Directories & System Folders)
def test_is_protected_path():
    # Hidden system/dev folders
    assert is_protected_path("/users/project/.git/config") is True
    assert is_protected_path("C:\\Users\\User\\.venv\\Lib\\site-packages") is True
    assert is_protected_path("/home/project/node_modules/pkg") is True
    assert is_protected_path("/home/project/__pycache__/main.pyc") is True
    assert is_protected_path("C:\\Windows\\System32\\cmd.exe") is True
    
    # App source directories (mcp_server.py is located under backend/)
    # Resolving Path(__file__).parent.parent is the root of the app.
    app_root = Path(__file__).parent.parent.resolve()
    assert is_protected_path(str(app_root / "backend" / "mcp_server.py")) is True
    assert is_protected_path(str(app_root / "frontend" / "app.js")) is True
    
    # Exception: demo_folder should NOT be protected (it's safe for testing)
    assert is_protected_path(str(app_root / "demo_folder" / "project_brief.md")) is False
    
    # Safe path example (outside system/app paths)
    with tempfile.TemporaryDirectory() as temp_dir:
        assert is_protected_path(temp_dir) is False


# 3. Test validate_move_plan (Plan Constraints)
def test_validate_move_plan():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        # Valid plan
        safe_plan = {
            "moves": [
                {"src": os.path.join(root, "file1.txt"), "dest": os.path.join(root, "Project1", "file1.txt")},
                {"src": os.path.join(root, "file2.txt"), "dest": os.path.join(root, "Project1", "file2.txt")}
            ]
        }
        res = validate_move_plan(safe_plan, root)
        assert res["risk_status"] == "SAFE"
        assert len(res["blocked_actions"]) == 0
        
        # Invalid plan: root escape in dest
        unsafe_dest_plan = {
            "moves": [
                {"src": os.path.join(root, "file1.txt"), "dest": os.path.join(Path(root).parent, "file1.txt")}
            ]
        }
        res_dest = validate_move_plan(unsafe_dest_plan, root)
        assert res_dest["risk_status"] == "BLOCKED"
        assert any("outside approved root" in act for act in res_dest["blocked_actions"])

        # Invalid plan: protected path
        protected_plan = {
            "moves": [
                {"src": os.path.join(root, ".git", "config"), "dest": os.path.join(root, "backup", "config")}
            ]
        }
        res_protected = validate_move_plan(protected_plan, root)
        assert res_protected["risk_status"] == "BLOCKED"
        assert any("protected directory" in act for act in res_protected["blocked_actions"])


# 4. Test check_path_collision (Collision Resolution)
def test_check_path_collision():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir).resolve()
        
        # Create a file causing collision
        f = root / "report.pdf"
        f.touch()
        
        # Check collision
        suggested = check_path_collision(str(root), "report.pdf")
        assert suggested == "report_1.pdf"
        
        # Create the report_1.pdf
        f2 = root / "report_1.pdf"
        f2.touch()
        
        # Check double collision
        suggested_2 = check_path_collision(str(root), "report.pdf")
        assert suggested_2 == "report_2.pdf"
        
        # No collision
        assert check_path_collision(str(root), "unique.txt") == "unique.txt"


# 5. Test sanitize_folder_name (OS safety)
def test_sanitize_folder_name():
    assert sanitize_folder_name("Project: Atlas* Draft?") == "Project_ Atlas_ Draft_"
    assert sanitize_folder_name("Folder/../../Escape") == "Folder_.._.._Escape"
    assert sanitize_folder_name("   .  ") == "Project"



# 6. Test simulate_move_plan (Dry-Run Simulation)
def test_simulate_move_plan():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        # Setup files
        f1 = Path(root) / "doc.txt"
        f1.touch()
        
        dest_dir = Path(root) / "Destination"
        dest_dir.mkdir()
        # Collision target
        (dest_dir / "doc.txt").touch()
        
        plan = {
            "moves": [
                {"src": str(f1), "dest": str(dest_dir / "doc.txt")}
            ]
        }
        
        res = simulate_move_plan(plan, root)
        assert res["success"] is True
        assert len(res["simulated_moves"]) == 1
        assert res["simulated_moves"][0]["name_altered"] is True
        assert Path(res["simulated_moves"][0]["dest"]).name == "doc_1.txt"


# 7. Test analyze_semantic_clusters (Evidence Output Validation)
def test_analyze_semantic_clusters():
    # Verify that the tool output conforms to the structured ClusterEvidence format
    # We will use temporary files to run the cluster analysis pipeline
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        # Create a few text files of two semantic types (Python code vs Finance text)
        f_py1 = Path(root) / "pipeline.py"
        f_py1.write_text("import os\ndef run_pipeline():\n    print('etl data pipeline')")
        
        f_py2 = Path(root) / "utils.py"
        f_py2.write_text("def log_message(msg):\n    print('[LOG]', msg)")
        
        f_fin1 = Path(root) / "budget_2026.txt"
        f_fin1.write_text("August monthly budget expenses: food, utilities, rent, savings.")
        
        f_fin2 = Path(root) / "taxes_2025.txt"
        f_fin2.write_text("Tax filing notes for capital gains and income reporting.")
        
        file_records = [
            {"path": str(f_py1), "file_type": "code"},
            {"path": str(f_py2), "file_type": "code"},
            {"path": str(f_fin1), "file_type": "text"},
            {"path": str(f_fin2), "file_type": "text"},
        ]
        
        evidence_list = analyze_semantic_clusters(root, file_records)
        
        # We expect a list of dictionaries representing ClusterEvidence
        assert isinstance(evidence_list, list)
        if evidence_list:
            for cluster in evidence_list:
                assert "cluster_id" in cluster
                assert "files" in cluster
                assert "dominant_extensions" in cluster
                assert "common_keywords" in cluster
                assert "average_similarity" in cluster
                assert "is_misc" in cluster
                
                # Check FileRecord schema
                for file_rec in cluster["files"]:
                    assert "filename" in file_rec
                    assert "path" in file_rec
                    assert "file_type" in file_rec
                    assert "size_bytes" in file_rec
