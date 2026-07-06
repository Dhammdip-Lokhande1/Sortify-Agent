import os
import tempfile
import json
import uuid
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.mcp_server import PLANS_STORAGE_DIR

client = TestClient(app)

@pytest.fixture(autouse=True)
def clean_plans():
    if PLANS_STORAGE_DIR.exists():
        for f in PLANS_STORAGE_DIR.glob("*"):
            try:
                f.unlink()
            except OSError:
                pass
    yield


def test_api_status():
    res = client.get("/api/status")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "ollama" in data


def test_scan_and_execution_integration_flow():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        # Create test files
        f1 = Path(root) / "budget.xlsx"
        f1.write_text("finance data")
        f2 = Path(root) / "taxes.xlsx"
        f2.write_text("tax forms")
        
        # 1. Run analysis streaming
        response = client.post("/api/scan-stream", json={"folder_path": root})
        assert response.status_code == 200
        
        # Read the SSE stream
        lines = response.text.split("\n")
        done_event = None
        for line in lines:
            if line.startswith("data: "):
                event = json.loads(line[6:])
                if event["stage"] == "done":
                    done_event = event
                    break
        
        assert done_event is not None
        plan = done_event["data"]["plan"]
        plan_id = plan["plan_id"]
        assert len(plan["clusters"]) > 0
        
        # 2. Test Dry Run before approval
        dry_run_res = client.post("/api/execute", json={"plan_id": plan_id, "dry_run": True})
        assert dry_run_res.status_code == 200
        dry_run_data = dry_run_res.json()
        assert dry_run_data["dry_run"] is True
        assert len(dry_run_data["moved"]) > 0
        
        # Verify no actual files moved
        assert f1.exists()
        assert f2.exists()
        
        # 3. Approve the plan
        approve_res = client.post("/api/approve-plan", json={"plan_id": plan_id})
        assert approve_res.status_code == 200
        assert approve_res.json()["success"] is True
        
        # 4. Execute the approved plan
        exec_res = client.post("/api/execute", json={"plan_id": plan_id, "dry_run": False})
        assert exec_res.status_code == 200
        exec_data = exec_res.json()
        assert exec_data["success"] is True
        assert "undo_log_path" in exec_data
        
        # Verify files were moved
        assert not f1.exists()
        assert not f2.exists()
        
        # 5. Undo the transaction
        undo_res = client.post("/api/undo", json={"undo_log_path": exec_data["undo_log_path"]})
        assert undo_res.status_code == 200
        undo_data = undo_res.json()
        assert len(undo_data["restored"]) > 0
        
        # Verify files are back in original place
        assert f1.exists()
        assert f2.exists()


def test_customized_plan_approval():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = str(Path(temp_dir).resolve())
        
        f1 = Path(root) / "code.py"
        f1.write_text("print('hello')")
        
        # Get a plan
        response = client.post("/api/scan-stream", json={"folder_path": root})
        done_event = None
        for line in response.text.split("\n"):
            if line.startswith("data: "):
                event = json.loads(line[6:])
                if event["stage"] == "done":
                    done_event = event
                    break
        
        plan = done_event["data"]["plan"]
        plan_id = plan["plan_id"]
        
        # Propose a customized move (rename destination directory)
        custom_dest = str(Path(root) / "Custom_Project_A" / "code.py")
        custom_moves = [
            {"src": str(f1), "dest": custom_dest}
        ]
        
        # Approve customized plan
        approve_res = client.post("/api/approve-plan", json={"plan_id": plan_id, "custom_moves": custom_moves})
        assert approve_res.status_code == 200
        approve_data = approve_res.json()
        assert approve_data["success"] is True
        new_plan_id = approve_data["plan_id"]
        assert new_plan_id != plan_id  # Should generate a new plan ID!
        
        # Execute the new customized plan
        exec_res = client.post("/api/execute", json={"plan_id": new_plan_id, "dry_run": False})
        assert exec_res.status_code == 200
        assert exec_res.json()["success"] is True
        
        # Verify it moved to the custom location
        assert not f1.exists()
        assert Path(custom_dest).exists()
