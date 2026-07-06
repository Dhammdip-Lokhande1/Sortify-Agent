"""
Sortify MCP Server Foundation (Phase 1)
Exposes read-only and validation tools. Enforces strict root path sandboxing and protected directory checks.
"""
import os
import re
import json
import hashlib
from pathlib import Path
from typing import Any, Optional
from collections import Counter
import numpy as np

from mcp.server.fastmcp import FastMCP

from backend.models import FileDocument, FileRecord, ClusterEvidence
from backend.scanner import scan_folder, _file_hash
from backend.extractors import extract_content
from backend.embeddings import embed_documents
from backend.clustering import cluster_documents
from backend.llm_reasoner import check_ollama_status

# Initialize the FastMCP server
mcp = FastMCP("Sortify MCP Server")

# ---------------------------------------------------------------------------
# Security Helpers
# ---------------------------------------------------------------------------

def is_safe_path(root_path: str, target_path: str) -> bool:
    """
    Resolve paths and ensure the target_path is equal to or nested within root_path.
    Prevents directory traversal (../) and symlink escapes.
    """
    try:
        root = Path(root_path).resolve()
        target = Path(target_path).resolve()
        # Check if target is equal to root or in target's parents
        return root == target or root in target.parents
    except Exception:
        return False


def is_protected_path(path_str: str) -> bool:
    """
    Check if the path targets sensitive directories or application source directories.
    """
    try:
        p = Path(path_str).resolve()
        parts = set(p.parts)
        
        # Protected names
        protected_names = {".git", "node_modules", ".venv", "venv", "__pycache__", "sortify_backups", "undo_logs"}
        if parts.intersection(protected_names):
            return True
        
        # OS System paths
        system_indicators = {"Windows", "System32", "Program Files", "Program Files (x86)", "/etc", "/var", "/bin", "/usr"}
        if parts.intersection(system_indicators):
            return True
        
        # Application source code protection (exclude demo_folder)
        app_dir = Path(__file__).parent.parent.resolve()
        demo_dir = app_dir / "demo_folder"
        
        if p == app_dir or app_dir in p.parents:
            if p == demo_dir or demo_dir in p.parents:
                return False
            return True
            
        return False
    except Exception:
        return True


# ---------------------------------------------------------------------------
# Read-Only Tools
# ---------------------------------------------------------------------------

@mcp.tool()
def scan_directory(root_path: str, target_path: str) -> list[dict]:
    """
    Scan a directory recursively for files, returning metadata.
    Enforces security boundary check.
    """
    if not is_safe_path(root_path, target_path):
        raise ValueError(f"Access Denied: Path '{target_path}' is outside root directory '{root_path}'")
    if is_protected_path(target_path):
        raise ValueError(f"Access Denied: Path '{target_path}' contains protected directories")

    docs = scan_folder(target_path)
    # Convert FileDocument to dictionary records
    return [
        {
            "filename": doc.filename,
            "path": doc.path,
            "file_type": doc.file_type,
            "size_bytes": doc.size_bytes,
        }
        for doc in docs
    ]


@mcp.tool()
def get_file_metadata(root_path: str, target_file: str) -> dict:
    """
    Retrieve stats and basic metadata on a specific file.
    """
    if not is_safe_path(root_path, target_file):
        raise ValueError("Access Denied: File outside root boundary")
    if is_protected_path(target_file):
        raise ValueError("Access Denied: File inside protected directories")

    p = Path(target_file).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {target_file}")
        
    stat_info = p.stat()
    return {
        "filename": p.name,
        "path": str(p),
        "size_bytes": stat_info.st_size,
        "modified_time": stat_info.st_mtime,
        "extension": p.suffix.lower(),
    }


@mcp.tool()
def extract_file_content(root_path: str, target_file: str, file_type: str) -> str:
    """
    Retrieve text summary or metadata representation of a file.
    """
    if not is_safe_path(root_path, target_file):
        raise ValueError("Access Denied: File outside root boundary")
    if is_protected_path(target_file):
        raise ValueError("Access Denied: File inside protected directories")

    p = Path(target_file).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {target_file}")

    # Build temporary FileDocument to invoke the existing extractors
    doc = FileDocument(
        path=str(p),
        filename=p.name,
        extension=p.suffix.lower(),
        size_bytes=p.stat().st_size,
        modified_time=p.stat().st_mtime,
        file_type=file_type,
        file_hash=_file_hash(p),
    )
    
    extracted_doc = extract_content(doc)
    return extracted_doc.extracted_text


@mcp.tool()
def calculate_file_hash(root_path: str, target_file: str) -> str:
    """
    Calculate fast SHA-256 hash of a file for caching.
    """
    if not is_safe_path(root_path, target_file):
        raise ValueError("Access Denied: File outside root boundary")
    if is_protected_path(target_file):
        raise ValueError("Access Denied: File inside protected directories")

    return _file_hash(Path(target_file))


@mcp.tool()
def mcp_check_ollama_status() -> dict:
    """
    Verify Ollama connection status.
    """
    return check_ollama_status()


# ---------------------------------------------------------------------------
# High-Level Semantic Analysis Tool
# ---------------------------------------------------------------------------

@mcp.tool()
def analyze_semantic_clusters(root_path: str, file_records: list[dict]) -> list[dict]:
    """
    Orchestrate local embeddings & clustering, outputting structured evidence
    rather than raw embedding arrays across the boundary.
    """
    # Enforce path sandboxing on all input file records
    validated_docs: list[FileDocument] = []
    for rec in file_records:
        path_str = rec.get("path")
        if not path_str or not is_safe_path(root_path, path_str) or is_protected_path(path_str):
            # Skip invalid or unsafe file records
            continue
            
        p = Path(path_str).resolve()
        if not p.is_file():
            continue
            
        doc = FileDocument(
            path=str(p),
            filename=p.name,
            extension=p.suffix.lower(),
            size_bytes=p.stat().st_size,
            modified_time=p.stat().st_mtime,
            file_type=rec.get("file_type", "unknown"),
            file_hash=_file_hash(p),
        )
        validated_docs.append(doc)

    if not validated_docs:
        return []

    # 1. Extract contents in-place
    for doc in validated_docs:
        extract_content(doc)

    # 2. Generate local embeddings
    embed_documents(validated_docs)

    # 3. Cluster documents using HDBSCAN or fallback
    clusters = cluster_documents(validated_docs)

    evidence_list: list[dict] = []

    for cluster in clusters:
        # Group file records belonging to this cluster
        cluster_paths = {f.path for f in cluster.files}
        cluster_docs = [d for d in validated_docs if d.path in cluster_paths]
        
        # Calculate dominant extensions
        ext_counter = Counter(d.extension.lower() for d in cluster_docs)
        dominant_exts = [ext for ext, _ in ext_counter.most_common(3)]
        
        # Calculate common keywords from filenames
        words: list[str] = []
        for d in cluster_docs:
            stem = Path(d.filename).stem.lower()
            parts = re.split(r"[\s_\-\.]+", stem)
            words.extend(w for w in parts if len(w) > 3 and not w.isdigit())
        word_counter = Counter(words)
        common_kws = [word for word, _ in word_counter.most_common(5)]
        
        # Compute average cosine similarity
        avg_sim = 1.0
        if len(cluster_docs) > 1:
            embeddings = [d.embedding for d in cluster_docs if d.embedding is not None]
            if len(embeddings) > 1:
                # Embeddings are normalized unit vectors, so similarity is the dot product
                matrix = np.array(embeddings)
                similarities = np.dot(matrix, matrix.T)
                # Compute average of off-diagonal elements
                n_docs = len(embeddings)
                sum_sim = np.sum(similarities) - n_docs  # subtract diagonal elements (which are 1.0)
                avg_sim = float(sum_sim / (n_docs * (n_docs - 1)))
        
        evidence = ClusterEvidence(
            cluster_id=cluster.cluster_id,
            files=[
                FileRecord(
                    filename=d.filename,
                    path=d.path,
                    file_type=d.file_type,
                    size_bytes=d.size_bytes,
                )
                for d in cluster_docs
            ],
            dominant_extensions=dominant_exts,
            common_keywords=common_kws,
            average_similarity=avg_sim,
            is_misc=cluster.is_misc,
        )
        evidence_list.append(evidence.model_dump())

    return evidence_list


# ---------------------------------------------------------------------------
# Planning & Safety Validation Tools
# ---------------------------------------------------------------------------

@mcp.tool()
def validate_root_path(root: str, path: str) -> bool:
    """
    Deterministic path validation tool. Returns True if path is safe.
    """
    return is_safe_path(root, path)


@mcp.tool()
def check_protected_path(path: str) -> bool:
    """
    Check if a path targets sensitive directories.
    """
    return is_protected_path(path)


@mcp.tool()
def validate_move_plan(plan: dict, root_path: str) -> dict:
    """
    Validate safety and security constraints for a proposed MovePlan.
    """
    warnings: list[str] = []
    blocked_actions: list[str] = []
    
    moves = plan.get("moves", [])
    
    for idx, move in enumerate(moves):
        src = move.get("src")
        dest = move.get("dest")
        
        if not src or not dest:
            blocked_actions.append(f"Move #{idx}: Missing src or dest")
            continue
            
        # 1. Check root sandboxing
        if not is_safe_path(root_path, src):
            blocked_actions.append(f"Move #{idx}: Source '{src}' is outside approved root")
            continue
        if not is_safe_path(root_path, dest):
            blocked_actions.append(f"Move #{idx}: Destination '{dest}' is outside approved root")
            continue
            
        # 2. Check protected paths
        if is_protected_path(src):
            blocked_actions.append(f"Move #{idx}: Source '{src}' is a protected directory")
            continue
        if is_protected_path(dest):
            blocked_actions.append(f"Move #{idx}: Destination '{dest}' is a protected directory")
            continue
            
        # 3. Check for self-moves / no-ops
        try:
            if Path(src).resolve() == Path(dest).resolve():
                warnings.append(f"Move #{idx}: Source and destination are identical ({src})")
        except Exception:
            pass

    # Risk level determination
    if blocked_actions:
        risk_status = "BLOCKED"
    elif warnings:
        risk_status = "REVIEW_REQUIRED"
    else:
        risk_status = "SAFE"
        
    return {
        "risk_status": risk_status,
        "warnings": warnings,
        "blocked_actions": blocked_actions,
    }


@mcp.tool()
def check_path_collision(dest_dir: str, src_name: str) -> str:
    """
    Check for filename collisions and suggest unique alternative name if collision exists.
    """
    dest_path = Path(dest_dir) / src_name
    if not dest_path.exists():
        return src_name
        
    stem = dest_path.stem
    suffix = dest_path.suffix
    counter = 1
    while (Path(dest_dir) / f"{stem}_{counter}{suffix}").exists():
        counter += 1
    return f"{stem}_{counter}{suffix}"


@mcp.tool()
def sanitize_folder_name(name: str) -> str:
    """
    Clean folder name of illegal operating system characters.
    """
    sanitized = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    sanitized = sanitized.strip(". ")
    return sanitized[:60] or "Project"


@mcp.tool()
def simulate_move_plan(plan: dict, root_path: str) -> dict:
    """
    Perform a simulation dry-run of the MovePlan, reporting destination conflicts.
    """
    validation = validate_move_plan(plan, root_path)
    if validation["risk_status"] == "BLOCKED":
        return {
            "success": False,
            "error": "Plan is blocked due to safety violations",
            "blocked_actions": validation["blocked_actions"],
            "simulated_moves": [],
        }

    simulated_moves: list[dict] = []
    moves = plan.get("moves", [])
    
    # Track resolved destinations during simulation to handle simulated collisions
    simulated_destinations: set[str] = set()

    for move in moves:
        src = Path(move["src"]).resolve()
        dest_dir = Path(move["dest"]).parent
        src_name = src.name
        
        # Check collision against existing filesystem
        resolved_name = check_path_collision(str(dest_dir), src_name)
        simulated_dest = dest_dir / resolved_name
        
        # Check collision against other simulated moves in this plan
        while str(simulated_dest.resolve()) in simulated_destinations:
            # Append numerical suffix
            stem = simulated_dest.stem
            suffix = simulated_dest.suffix
            # Find current counter
            match = re.search(r"_(\d+)$", stem)
            if match:
                counter = int(match.group(1)) + 1
                stem = re.sub(r"_(\d+)$", f"_{counter}", stem)
            else:
                stem = f"{stem}_1"
            simulated_dest = dest_dir / f"{stem}{suffix}"

        simulated_dest_str = str(simulated_dest.resolve())
        simulated_destinations.add(simulated_dest_str)
        
        simulated_moves.append({
            "src": str(src),
            "dest": simulated_dest_str,
            "name_altered": resolved_name != src_name or simulated_dest.name != resolved_name,
        })
        
    return {
        "success": True,
        "risk_status": validation["risk_status"],
        "warnings": validation["warnings"],
        "simulated_moves": simulated_moves,
    }


# ---------------------------------------------------------------------------
# Server-Side Immutable Plan Storage & Write Tools
# ---------------------------------------------------------------------------

PLANS_STORAGE_DIR = Path(__file__).parent.parent.resolve() / "plans_storage"

def save_plan_to_storage(plan_id: str, plan_data: dict):
    PLANS_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    plan_file = PLANS_STORAGE_DIR / f"{plan_id}.json"
    plan_file.write_text(json.dumps(plan_data, indent=2), encoding="utf-8")


def approve_plan_in_storage(plan_id: str):
    PLANS_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    approval_file = PLANS_STORAGE_DIR / f"{plan_id}.approved"
    approval_file.write_text("APPROVED", encoding="utf-8")


def is_plan_approved(plan_id: str) -> bool:
    approval_file = PLANS_STORAGE_DIR / f"{plan_id}.approved"
    return approval_file.exists()


def load_plan_from_storage(plan_id: str) -> dict:
    plan_file = PLANS_STORAGE_DIR / f"{plan_id}.json"
    if not plan_file.exists():
        raise FileNotFoundError(f"Plan ID {plan_id} not found.")
    return json.loads(plan_file.read_text(encoding="utf-8"))


def _rollback_moves(moves: list[dict]) -> dict:
    """Internal helper to roll back already executed moves on partial failure."""
    import shutil
    errors = []
    restored = []
    for move in reversed(moves):
        src = Path(move["to"])
        dest = Path(move["from"])
        if not src.exists():
            errors.append(f"Rollback failed: File no longer at '{src}'")
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            restored.append({"from": str(src), "to": str(dest)})
        except Exception as exc:
            errors.append(f"Rollback failed to restore '{dest.name}': {exc}")
            
    return {
        "msg": f"Restored {len(restored)} of {len(moves)} files.",
        "errors": errors,
    }


@mcp.tool()
def execute_approved_plan(plan_id: str) -> dict:
    """
    Execute an approved MovePlan loaded from server-side immutable storage.
    Verifies approval, recalculates integrity hash, runs safety audits, and performs moves.
    """
    import json
    import hashlib
    import shutil
    from backend.file_mover import _write_undo_log
    
    # 1. Load plan
    try:
        plan = load_plan_from_storage(plan_id)
    except FileNotFoundError:
        return {"success": False, "error": f"Unknown plan ID: {plan_id}"}
        
    # 2. Verify approval
    if not is_plan_approved(plan_id):
        return {"success": False, "error": f"Plan ID {plan_id} is not approved for execution"}
        
    moves = plan.get("moves", [])
    target_folder = plan.get("target_folder")
    
    # 3. Recalculate integrity hash
    serialized_moves = json.dumps(moves, sort_keys=True)
    integrity_hash = hashlib.sha256(serialized_moves.encode()).hexdigest()
    if integrity_hash != plan.get("integrity_hash"):
        return {"success": False, "error": "Integrity violation: Proposed plan has been altered"}
        
    # 4. Revalidate safety rules
    validation = validate_move_plan(plan, target_folder)
    if validation["risk_status"] == "BLOCKED":
        return {
            "success": False, 
            "error": "Plan blocked due to safety violations", 
            "blocked_actions": validation["blocked_actions"]
        }
        
    # 5. Perform moves with rollback capabilities
    executed_moves = []
    errors = []
    
    for idx, move in enumerate(moves):
        src = Path(move["src"])
        dest = Path(move["dest"])
        
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            executed_moves.append({"from": str(src), "to": str(dest)})
        except Exception as exc:
            errors.append(f"Move #{idx} failed: {exc}")
            # Trigger rollback
            rollback_res = _rollback_moves(executed_moves)
            return {
                "success": False,
                "error": f"Execution partially failed. Rollback triggered: {rollback_res['msg']}",
                "errors": errors + rollback_res["errors"],
                "moved": [],
            }
            
    # Write undo log
    undo_path = _write_undo_log(target_folder, executed_moves)
    
    return {
        "success": True,
        "undo_log_path": str(undo_path),
        "moved": executed_moves,
        "errors": [],
    }


@mcp.tool()
def rollback_transaction(transaction_id: str) -> dict:
    """
    Roll back an executed transaction by its ID (timestamp suffix).
    """
    app_root = Path(__file__).parent.parent.resolve()
    undo_logs_dir = app_root / "undo_logs"
    
    log_path = undo_logs_dir / f"sortify_undo_{transaction_id}.json"
    if not log_path.exists():
        # Fallback search if full iso timestamp is passed
        matching_logs = list(undo_logs_dir.glob(f"*{transaction_id}*.json"))
        if matching_logs:
            log_path = matching_logs[0]
        else:
            return {"success": False, "error": f"Transaction log not found: {transaction_id}"}
        
    from backend.file_mover import undo_last_run
    res = undo_last_run(str(log_path))
    return {
        "success": len(res.get("errors", [])) == 0,
        "restored": res.get("restored", []),
        "errors": res.get("errors", []),
    }


@mcp.tool()
def undo_transaction(undo_log_path: str) -> dict:
    """
    Restore files to original locations using the transaction undo log.
    """
    app_root = Path(__file__).parent.parent.resolve()
    undo_logs_dir = app_root / "undo_logs"
    
    log_path = Path(undo_log_path).resolve()
    if not (log_path == undo_logs_dir or undo_logs_dir in log_path.parents):
         raise ValueError("Access Denied: Undo log path is outside permitted undo_logs folder")
         
    from backend.file_mover import undo_last_run
    res = undo_last_run(str(log_path))
    return {
        "success": len(res.get("errors", [])) == 0,
        "restored": res.get("restored", []),
        "errors": res.get("errors", []),
    }


if __name__ == "__main__":
    mcp.run()

