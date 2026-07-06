"""
Sortify — FastAPI Backend
Serves the API and static frontend files.
All processing runs locally — no network calls during the pipeline.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .models import ScanRequest, ApprovalRequest, UndoRequest, SortPlan
from .scanner import scan_folder
from .extractors import extract_content
from .embeddings import embed_documents
from .clustering import cluster_documents
from .llm_reasoner import reason_clusters, check_ollama_status
from .file_mover import execute_plan, undo_last_run, list_undo_logs

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Sortify Agent API",
    description="Local, offline-first file organization agent",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend static files
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    """Serve the main frontend HTML file."""
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return HTMLResponse(content=index_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Frontend not found. Run from project root.</h1>", status_code=404)


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/status")
async def get_status():
    """Return server status and Ollama availability."""
    ollama = check_ollama_status()
    return {
        "status": "ok",
        "ollama": ollama,
        "version": "1.0.0",
    }


from pydantic import BaseModel
from typing import Optional
from backend.models import MoveOperation

class ApprovePlanRequest(BaseModel):
    plan_id: str
    custom_moves: Optional[list[MoveOperation]] = None

class ExecutePlanRequest(BaseModel):
    plan_id: str
    dry_run: bool = False


@app.post("/api/scan-stream")
async def scan_and_analyze_stream(request: ScanRequest):
    """
    SSE endpoint that streams progress events from the Multi-Agent Orchestrator,
    and returns the final Plan with Critic and Safety reviews.
    """
    folder = request.folder_path.strip().strip('"').strip("'")

    if not Path(folder).is_dir():
        raise HTTPException(status_code=400, detail=f"Not a valid directory: {folder}")

    return StreamingResponse(
        _pipeline_generator(folder),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


async def _pipeline_generator(folder: str) -> AsyncGenerator[str, None]:
    """Run the multi-agent orchestrator pipeline and stream progress."""
    event_queue = asyncio.Queue()

    def progress_callback(stage: str, message: str, progress: float):
        event_queue.put_nowait({
            "stage": stage,
            "message": message,
            "progress": round(progress, 3)
        })

    # Start the orchestrator in a background task
    from backend.agents_orchestrator import run_organization_flow
    
    async def run_flow():
        try:
            result = await run_organization_flow(folder, folder, progress_callback=progress_callback)
            event_queue.put_nowait({
                "stage": "done",
                "message": "Analysis complete",
                "progress": 1.0,
                "data": {"plan": result}
            })
        except Exception as exc:
            event_queue.put_nowait({
                "stage": "error",
                "message": f"Pipeline failed: {exc}",
                "progress": 0.0
            })

    flow_task = asyncio.create_task(run_flow())

    while True:
        event = await event_queue.get()
        yield f"data: {json.dumps(event)}\n\n"
        if event["stage"] in ("done", "error"):
            break

    await flow_task


@app.post("/api/approve-plan")
async def approve_plan(request: ApprovePlanRequest):
    """Explicitly mark a proposed MovePlan as approved (supports optional custom moves)."""
    from backend.mcp_server import (
        approve_plan_in_storage,
        save_plan_to_storage,
        load_plan_from_storage,
        validate_move_plan,
    )
    import uuid
    import hashlib
    import time
    
    try:
        target_plan_id = request.plan_id
        
        if request.custom_moves is not None:
            # User customized the plan (skipped or renamed clusters)
            original_plan = load_plan_from_storage(request.plan_id)
            
            # Construct a new plan with the customized moves
            new_plan_id = str(uuid.uuid4())
            serialized_moves = json.dumps([m.model_dump() for m in request.custom_moves], sort_keys=True)
            integrity_hash = hashlib.sha256(serialized_moves.encode()).hexdigest()
            
            new_plan = {
                "plan_id": new_plan_id,
                "target_folder": original_plan["target_folder"],
                "moves": [m.model_dump() for m in request.custom_moves],
                "integrity_hash": integrity_hash,
                "timestamp": time.time(),
            }
            
            # Revalidate safety on the customized plan
            validation = validate_move_plan(new_plan, original_plan["target_folder"])
            if validation["risk_status"] == "BLOCKED":
                raise HTTPException(status_code=400, detail="Customized plan violates safety boundaries.")
                
            save_plan_to_storage(new_plan_id, new_plan)
            target_plan_id = new_plan_id
            
        approve_plan_in_storage(target_plan_id)
        return {
            "success": True, 
            "plan_id": target_plan_id,
            "message": f"Plan {target_plan_id} approved successfully"
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/execute")
async def execute_sort(request: ExecutePlanRequest):
    """Execute the approved sort plan (or dry-run simulation)."""
    from backend.mcp_server import execute_approved_plan, simulate_move_plan, load_plan_from_storage
    try:
        if request.dry_run:
            plan = load_plan_from_storage(request.plan_id)
            res = simulate_move_plan(plan, plan["target_folder"])
            if not res.get("success", False):
                return {"moved": [], "errors": [res.get("error", "Safety validation failed")], "dry_run": True}
            
            moved = [{"from": m["src"], "to": m["dest"]} for m in res.get("simulated_moves", [])]
            return {
                "undo_log_path": None,
                "moved": moved,
                "errors": res.get("warnings", []),
                "dry_run": True,
            }
        else:
            res = execute_approved_plan(request.plan_id)
            if not res.get("success", False):
                raise HTTPException(status_code=400, detail=res.get("error", "Execution failed"))
            return res
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/undo")
async def undo_sort(request: UndoRequest):
    """Undo a previous sort run using its undo log."""
    from backend.mcp_server import undo_transaction
    try:
        res = undo_transaction(request.undo_log_path)
        if not res.get("success", False):
            raise HTTPException(status_code=400, detail=f"Undo failed: {res.get('errors')}")
        return {"restored": res.get("restored", []), "errors": res.get("errors", [])}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/undo-logs")
async def get_undo_logs(folder: str):
    """List available undo logs for a folder."""
    try:
        logs = list_undo_logs(folder)
        return {"logs": logs}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

