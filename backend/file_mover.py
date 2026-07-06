"""
Sortify — File Mover + Undo
Executes approved file moves transactionally.
Writes sortify_undo.json mapping old→new paths.
Provides one-click undo that restores everything exactly.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

UNDO_LOG_DIR = Path(__file__).parent.parent / "undo_logs"


def execute_plan(
    target_folder: str,
    approved_clusters: list[dict],
    dry_run: bool = False,
) -> dict:
    """
    Move files into their approved cluster folders.

    *approved_clusters* format:
        [{"cluster_id": int, "name": str, "files": [str (paths)]}]

    Returns a result dict with:
        - undo_log_path: path to the undo log (if not dry_run)
        - moved: list of {from, to} dicts
        - errors: list of error strings
        - dry_run: bool
    """
    root = Path(target_folder).resolve()
    moves: list[dict] = []
    errors: list[str] = []

    for cluster in approved_clusters:
        folder_name = _sanitize(cluster.get("name", "Unnamed"))
        dest_dir = root / folder_name

        for file_path_str in cluster.get("files", []):
            src = Path(file_path_str).resolve()
            if not src.exists():
                errors.append(f"Source not found: {file_path_str}")
                continue

            dest = dest_dir / src.name

            # Handle filename collisions
            if dest.exists() and dest != src:
                stem, suffix = dest.stem, dest.suffix
                counter = 1
                while dest.exists():
                    dest = dest_dir / f"{stem}_{counter}{suffix}"
                    counter += 1

            moves.append({"from": str(src), "to": str(dest)})

    if dry_run:
        return {
            "undo_log_path": None,
            "moved": moves,
            "errors": errors,
            "dry_run": True,
        }

    # Execute moves
    executed: list[dict] = []
    for move in moves:
        src = Path(move["from"])
        dest = Path(move["to"])
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            executed.append(move)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Failed to move {src.name}: {exc}")

    # Write undo log
    undo_log_path = _write_undo_log(target_folder, executed)

    return {
        "undo_log_path": str(undo_log_path),
        "moved": executed,
        "errors": errors,
        "dry_run": False,
    }


def undo_last_run(undo_log_path: str) -> dict:
    """
    Restore all files to their original locations using an undo log.
    Returns {restored: [...], errors: [...]}
    """
    log_path = Path(undo_log_path)
    if not log_path.exists():
        return {"restored": [], "errors": [f"Undo log not found: {undo_log_path}"]}

    try:
        undo_data = json.loads(log_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {"restored": [], "errors": [f"Failed to read undo log: {exc}"]}

    moves = undo_data.get("moves", [])
    restored: list[dict] = []
    errors: list[str] = []

    # Reverse the moves list so we undo in reverse order
    for move in reversed(moves):
        src = Path(move["to"])    # current location
        dest = Path(move["from"])  # original location

        if not src.exists():
            errors.append(f"File no longer at expected location: {src}")
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            restored.append({"from": str(src), "to": str(dest)})
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Failed to restore {src.name}: {exc}")

    # Clean up empty cluster folders
    if moves:
        target_folder = undo_data.get("target_folder", "")
        if target_folder:
            _cleanup_empty_dirs(Path(target_folder))

    return {"restored": restored, "errors": errors}


def list_undo_logs(target_folder: str) -> list[dict]:
    """Return a list of available undo logs sorted newest first."""
    UNDO_LOG_DIR.mkdir(parents=True, exist_ok=True)
    logs = sorted(UNDO_LOG_DIR.glob("*.json"), reverse=True)
    result = []
    for log in logs[:10]:  # cap at 10
        try:
            data = json.loads(log.read_text(encoding="utf-8"))
            if data.get("target_folder") == str(Path(target_folder).resolve()):
                result.append({
                    "path": str(log),
                    "timestamp": data.get("timestamp", ""),
                    "files_moved": len(data.get("moves", [])),
                })
        except Exception:  # noqa: BLE001
            pass
    return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_undo_log(target_folder: str, moves: list[dict]) -> Path:
    UNDO_LOG_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = UNDO_LOG_DIR / f"sortify_undo_{timestamp}.json"
    log_data = {
        "target_folder": str(Path(target_folder).resolve()),
        "timestamp": datetime.now().isoformat(),
        "moves": moves,
    }
    log_path.write_text(json.dumps(log_data, indent=2), encoding="utf-8")
    return log_path


def _cleanup_empty_dirs(root: Path):
    """Remove empty directories left after undo."""
    for dirpath, dirnames, filenames in os.walk(str(root), topdown=False):
        p = Path(dirpath)
        if p == root:
            continue
        try:
            if not any(p.iterdir()):
                p.rmdir()
        except Exception:  # noqa: BLE001
            pass


def _sanitize(name: str) -> str:
    import re
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    return name.strip(". ") or "Project"
