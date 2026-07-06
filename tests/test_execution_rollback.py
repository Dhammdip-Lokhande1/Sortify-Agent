import os
import re
import tempfile
import json
import uuid
import hashlib
import time
from pathlib import Path
import pytest

from backend.mcp_server import (
    save_plan_to_storage,
    approve_plan_in_storage,
    is_plan_approved,
    execute_approved_plan,
    rollback_transaction,
    undo_transaction,
    PLANS_STORAGE_DIR,
)
from backend.models import MoveOperation, MovePlan

# Helper to clean up plans storage directory during tests
@pytest.fixture(autouse=True)
def clean_plans_storage():
    if PLANS_STORAGE_DIR.exists():
        for f in PLANS_STORAGE_DIR.glob("*"):
            try:
                f.unlink()
            except OSError:
                pass
    yield


# 1. Test execute_approved_plan success flow
def test_execute_approved_plan_success():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        # Create a test file
        src_file = Path(root) / "report.pdf"
        src_file.write_text("dummy report content")
        
        dest_file = Path(root) / "Project_A" / "report.pdf"
        
        plan_id = str(uuid.uuid4())
        moves = [{"src": str(src_file), "dest": str(dest_file)}]
        
        serialized_moves = json.dumps(moves, sort_keys=True)
        integrity_hash = hashlib.sha256(serialized_moves.encode()).hexdigest()
        
        plan_data = {
            "plan_id": plan_id,
            "target_folder": root,
            "moves": moves,
            "integrity_hash": integrity_hash,
            "timestamp": time.time(),
        }
        
        save_plan_to_storage(plan_id, plan_data)
        
        # Try running before approval -> should fail
        res_fail = execute_approved_plan(plan_id)
        assert res_fail["success"] is False
        assert "not approved" in res_fail["error"]
        assert src_file.exists()
        
        # Approve the plan
        approve_plan_in_storage(plan_id)
        assert is_plan_approved(plan_id) is True
        
        # Run execution -> should succeed
        res_success = execute_approved_plan(plan_id)
        assert res_success["success"] is True
        assert not src_file.exists()
        assert dest_file.exists()
        assert "undo_log_path" in res_success
        assert len(res_success["moved"]) == 1
        
        # Check that file can be undone
        undo_res = undo_transaction(res_success["undo_log_path"])
        assert undo_res["success"] is True
        assert src_file.exists()
        assert not dest_file.exists()


# 2. Test execute_approved_plan integrity hash check
def test_execute_approved_plan_integrity_check():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        src_file = Path(root) / "doc.txt"
        src_file.write_text("doc")
        dest_file = Path(root) / "Project_B" / "doc.txt"
        
        plan_id = str(uuid.uuid4())
        moves = [{"src": str(src_file), "dest": str(dest_file)}]
        
        # Intentionally write a bad hash
        plan_data = {
            "plan_id": plan_id,
            "target_folder": root,
            "moves": moves,
            "integrity_hash": "bad_integrity_hash_12345",
            "timestamp": time.time(),
        }
        
        save_plan_to_storage(plan_id, plan_data)
        approve_plan_in_storage(plan_id)
        
        # Run execution -> should fail on integrity
        res = execute_approved_plan(plan_id)
        assert res["success"] is False
        assert "Integrity violation" in res["error"]
        assert src_file.exists()


# 3. Test execute_approved_plan safety check (root escape)
def test_execute_approved_plan_safety_escape():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        src_file = Path(root) / "doc.txt"
        src_file.write_text("doc")
        # Dest is outside root boundary
        dest_file = Path(root).parent / "doc.txt"
        
        plan_id = str(uuid.uuid4())
        moves = [{"src": str(src_file), "dest": str(dest_file)}]
        
        serialized_moves = json.dumps(moves, sort_keys=True)
        integrity_hash = hashlib.sha256(serialized_moves.encode()).hexdigest()
        
        plan_data = {
            "plan_id": plan_id,
            "target_folder": root,
            "moves": moves,
            "integrity_hash": integrity_hash,
            "timestamp": time.time(),
        }
        
        save_plan_to_storage(plan_id, plan_data)
        approve_plan_in_storage(plan_id)
        
        # Run execution -> should fail safety rules
        res = execute_approved_plan(plan_id)
        assert res["success"] is False
        assert "Plan blocked due to safety violations" in res["error"]
        assert src_file.exists()


# 4. Test execute_approved_plan partial failure rollback
def test_execute_approved_plan_partial_failure_rollback():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        # Create f1
        f1 = Path(root) / "f1.txt"
        f1.write_text("f1")
        # f2 does not exist, which will cause the second move operation to fail!
        f2 = Path(root) / "f2.txt"
        
        dest_f1 = Path(root) / "Proj" / "f1.txt"
        dest_f2 = Path(root) / "Proj" / "f2.txt"
        
        plan_id = str(uuid.uuid4())
        # The moves list consists of moving f1 (which exists) and then f2 (which does not exist)
        moves = [
            {"src": str(f1), "dest": str(dest_f1)},
            {"src": str(f2), "dest": str(dest_f2)},
        ]
        
        serialized_moves = json.dumps(moves, sort_keys=True)
        integrity_hash = hashlib.sha256(serialized_moves.encode()).hexdigest()
        
        plan_data = {
            "plan_id": plan_id,
            "target_folder": root,
            "moves": moves,
            "integrity_hash": integrity_hash,
            "timestamp": time.time(),
        }
        
        save_plan_to_storage(plan_id, plan_data)
        approve_plan_in_storage(plan_id)
        
        # Execution fails on f2, triggering rollback of f1
        res = execute_approved_plan(plan_id)
        assert res["success"] is False
        assert "Rollback triggered" in res["error"]
        
        # Verify f1 was successfully rolled back to its original location
        assert f1.exists()
        assert not dest_f1.exists()


# 5. Test rollback_transaction tool
def test_rollback_transaction_mcp_tool():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        f = Path(root) / "info.doc"
        f.write_text("doc info")
        dest = Path(root) / "Archive" / "info.doc"
        
        plan_id = str(uuid.uuid4())
        moves = [{"src": str(f), "dest": str(dest)}]
        
        serialized_moves = json.dumps(moves, sort_keys=True)
        integrity_hash = hashlib.sha256(serialized_moves.encode()).hexdigest()
        
        plan_data = {
            "plan_id": plan_id,
            "target_folder": root,
            "moves": moves,
            "integrity_hash": integrity_hash,
            "timestamp": time.time(),
        }
        
        save_plan_to_storage(plan_id, plan_data)
        approve_plan_in_storage(plan_id)
        
        res = execute_approved_plan(plan_id)
        assert res["success"] is True
        assert dest.exists()
        
        # Extract transaction ID from undo log filename: sortify_undo_{timestamp}.json
        undo_path = Path(res["undo_log_path"])
        filename = undo_path.name
        # match sortify_undo_(YYYYMMDD_HHMMSS).json
        match = re.search(r"sortify_undo_(.*)\.json$", filename)
        assert match is not None
        tx_id = match.group(1)
        
        # Run rollback
        rb_res = rollback_transaction(tx_id)
        assert rb_res["success"] is True
        assert f.exists()
        assert not dest.exists()
