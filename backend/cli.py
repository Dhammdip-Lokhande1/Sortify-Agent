"""
Sortify CLI Command-Line Interface (Phase 5)
Provides commands for scanning, analysis, planning, executing, undoing, and diagnostics.
"""
import os
import sys
import json
import asyncio
import argparse
from pathlib import Path

# Helper to run async CLI commands in synchronous click/argparse contexts
def run_async(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# CLI Command Implementations
# ---------------------------------------------------------------------------

def cmd_scan(args):
    """Scan a directory and list found files."""
    from backend.mcp_server import scan_directory
    folder = os.path.abspath(args.folder)
    if not os.path.isdir(folder):
        print(f"Error: '{folder}' is not a valid directory.")
        sys.exit(1)
        
    print(f"Scanning directory: {folder}")
    files = scan_directory(folder, folder)
    print(f"Found {len(files)} files:")
    for f in files:
         print(f" - {f['filename']} ({f['file_type']}, {f['size_bytes']} bytes)")


async def cmd_analyze_async(args):
    """Run multi-agent organization flow and print the proposal."""
    from backend.agents_orchestrator import run_organization_flow
    folder = os.path.abspath(args.folder)
    if not os.path.isdir(folder):
        print(f"Error: '{folder}' is not a valid directory.")
        sys.exit(1)
        
    print(f"Running multi-agent analysis on: {folder} ...")
    
    def cb(stage, msg, progress):
        print(f"[{stage.upper()}] {msg} ({int(progress*100)}%)")
        
    res = await run_organization_flow(folder, folder, progress_callback=cb)
    
    print("\n" + "="*50)
    print(f"ANALYSIS COMPLETE (Plan ID: {res['plan_id']})")
    print(f"Integrity Hash: {res['integrity_hash']}")
    print(f"Safety Guardian Status: {res['safety']['risk_status']}")
    if res['safety']['warnings']:
        print(f"Warnings: {res['safety']['warnings']}")
    print("="*50)
    
    for cluster in res["clusters"]:
        print(f"\n📂 Proposed Folder: {cluster['name']}")
        print(f"  Confidence: {int(cluster['confidence']*100)}%")
        print(f"  Rationale: {cluster['rationale']}")
        print("  Files:")
        for f in cluster["files"]:
            misfit_str = " [⚠️ MISFIT OUTLIER]" if f.get("is_misfit") else ""
            print(f"    - {f['filename']}{misfit_str}")


def cmd_analyze(args):
    run_async(cmd_analyze_async(args))


def cmd_plan(args):
    """Print the raw proposed MovePlan JSON from plans storage."""
    from backend.mcp_server import load_plan_from_storage
    plan_id = args.plan_id
    try:
        plan = load_plan_from_storage(plan_id)
        print(json.dumps(plan, indent=2))
    except FileNotFoundError:
        print(f"Error: Plan ID '{plan_id}' not found in storage.")
        sys.exit(1)


def cmd_dry_run(args):
    """Simulate a plan execution without modifying files."""
    from backend.mcp_server import simulate_move_plan, load_plan_from_storage
    plan_id = args.plan_id
    try:
        plan = load_plan_from_storage(plan_id)
        res = simulate_move_plan(plan, plan["target_folder"])
        print("\n" + "="*50)
        print(f"DRY RUN SIMULATION FOR PLAN: {plan_id}")
        print(f"Safety Status: {res['risk_status']}")
        print("="*50)
        print("Simulated Moves:")
        for m in res["simulated_moves"]:
            alter_str = " (altered name due to collision)" if m["name_altered"] else ""
            print(f"  - {m['src']} -> {m['dest']}{alter_str}")
        if res["warnings"]:
            print(f"\nWarnings: {res['warnings']}")
    except FileNotFoundError:
        print(f"Error: Plan ID '{plan_id}' not found in storage.")
        sys.exit(1)


def cmd_execute(args):
    """Approve and execute a MovePlan."""
    from backend.mcp_server import approve_plan_in_storage, execute_approved_plan
    plan_id = args.plan_id
    print(f"Approving Plan: {plan_id} ...")
    approve_plan_in_storage(plan_id)
    
    print(f"Executing Plan: {plan_id} ...")
    res = execute_approved_plan(plan_id)
    if res["success"]:
        print("\n" + "="*50)
        print("EXECUTION SUCCESSFUL")
        print(f"Undo log path: {res['undo_log_path']}")
        print("="*50)
        for m in res["moved"]:
            print(f"  Moved: {m['from']} -> {m['to']}")
    else:
        print(f"\nExecution failed: {res.get('error')}")
        if res.get("errors"):
            print(f"Errors encountered:\n" + "\n".join(f"  - {e}" for e in res["errors"]))
        sys.exit(1)


def cmd_undo(args):
    """Undo a transaction using transaction ID or log path."""
    from backend.mcp_server import rollback_transaction, undo_transaction
    target = args.target
    
    # If the target is a JSON file path, run undo_transaction
    if target.endswith(".json") and os.path.exists(target):
        print(f"Undoing transaction using log file: {target} ...")
        res = undo_transaction(target)
    else:
        # Treat as transaction ID (timestamp)
        print(f"Rolling back transaction ID: {target} ...")
        res = rollback_transaction(target)
        
    if res["success"]:
        print(f"Successfully restored {len(res['restored'])} files.")
    else:
        print(f"Undo failed:\n" + "\n".join(f"  - {e}" for e in res.get("errors", [])))
        sys.exit(1)


def cmd_doctor(args):
    """Run diagnostics checks and print diagnostic report."""
    print("="*60)
    print("SORTIFY SYSTEM DIAGNOSTIC REPORT (sortify doctor)")
    print("="*60)
    
    # 1. Version info
    print("\n[SYSTEM VERSION]")
    print("  Sortify CLI Version: 1.0.0")
    print("  Python Version:     ", sys.version.split()[0])
    
    # 2. Check Python Dependencies
    print("\n[DEPENDENCY STATUS]")
    deps = [
        ("google-adk", "google.adk"),
        ("mcp", "mcp"),
        ("litellm", "litellm"),
        ("sentence-transformers", "sentence_transformers"),
        ("scikit-learn", "sklearn"),
    ]
    for name, import_name in deps:
        try:
            __import__(import_name)
            status = "[OK] Installed"
        except ImportError:
            status = "[MISSING] Missing"
        print(f"  - {name:<22}: {status}")

    # 3. Check local paths and permissions
    print("\n[PATH & PERMISSIONS CHECK]")
    cwd = Path.cwd().resolve()
    print(f"  - Current directory      : {cwd}")
    is_writable = os.access(cwd, os.W_OK)
    print(f"  - Write permission (CWD) : {'[OK] Granted' if is_writable else '[DENIED] Denied'}")
    
    # Storage folders
    plans_dir = cwd / "plans_storage"
    undo_dir = cwd / "undo_logs"
    print(f"  - Plans storage path     : {plans_dir} ({'[OK] Exists' if plans_dir.exists() else '[PENDING] Will be created'})")
    print(f"  - Undo logs path         : {undo_dir} ({'[OK] Exists' if undo_dir.exists() else '[PENDING] Will be created'})")

    # 4. Check embedding model availability
    print("\n[EMBEDDING MODEL]")
    try:
        from sentence_transformers import SentenceTransformer
        # Check if downloaded in cache
        cache_path = Path(os.path.expanduser("~/.cache/huggingface/hub"))
        has_cached = any(cache_path.glob("**/*all-MiniLM-L6-v2*")) if cache_path.exists() else False
        print(f"  - Model (all-MiniLM-L6-v2): {'[OK] Cached' if has_cached else '[PENDING] Available for download'}")
    except Exception as exc:
        print(f"  - Model check error      : [ERROR] {exc}")

    # 5. Check local Ollama availability and configured model
    print("\n[LOCAL LLM / OLLAMA STATUS]")
    from backend.llm_reasoner import _get_ollama_model
    try:
        model = _get_ollama_model()
        if model:
            print(f"  - Ollama Service        : [OK] Online")
            print(f"  - Active Configured Model: {model}")
        else:
            print(f"  - Ollama Service        : [OFFLINE] Offline (FastAPI will degrade to Heuristic Mode)")
            print(f"  - Active Configured Model: None")
    except Exception as exc:
        print(f"  - Ollama check error     : [ERROR] {exc}")

    # 6. Check MCP Server availability
    print("\n[MCP SERVER STATUS]")
    mcp_server_file = Path("backend/mcp_server.py")
    print(f"  - mcp_server.py file     : {'[OK] Found' if mcp_server_file.exists() else '[MISSING] Missing'}")
    try:
        import mcp
        print(f"  - FastMCP framework      : [OK] Available")
    except ImportError:
        print(f"  - FastMCP framework      : [MISSING] Missing")

    # 7. Check OCR availability
    print("\n[OCR SUPPORT]")
    try:
        import pytesseract
        print(f"  - Pytesseract            : [OK] Available")
    except ImportError:
        print(f"  - Pytesseract            : [PENDING] Not installed (OCR fallback enabled)")

    print("\n" + "="*60)
    print("Diagnostics complete.")
    print("="*60)


# ---------------------------------------------------------------------------
# CLI Argument Parsing
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Sortify — Offline-first semantic file organization assistant"
    )
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # scan
    scan_parser = subparsers.add_parser("scan", help="Scan files in a directory")
    scan_parser.add_argument("folder", help="Target directory to scan")
    
    # analyze
    analyze_parser = subparsers.add_parser("analyze", help="Analyze directory and propose organization plan")
    analyze_parser.add_argument("folder", help="Target directory to analyze")
    
    # plan
    plan_parser = subparsers.add_parser("plan", help="Retrieve generated MovePlan details")
    plan_parser.add_argument("plan_id", help="Unique MovePlan ID")
    
    # dry-run
    dry_parser = subparsers.add_parser("dry-run", help="Simulate execution for a plan")
    dry_parser.add_argument("plan_id", help="Unique MovePlan ID")
    
    # execute
    exec_parser = subparsers.add_parser("execute", help="Approve and execute a MovePlan")
    exec_parser.add_argument("plan_id", help="Unique MovePlan ID")
    
    # undo
    undo_parser = subparsers.add_parser("undo", help="Undo a previous sort run")
    undo_parser.add_argument("target", help="Transaction ID or path to the undo log JSON")
    
    # doctor
    subparsers.add_parser("doctor", help="Run system dependency and offline-readiness diagnostics")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    commands_map = {
        "scan": cmd_scan,
        "analyze": cmd_analyze,
        "plan": cmd_plan,
        "dry-run": cmd_dry_run,
        "execute": cmd_execute,
        "undo": cmd_undo,
        "doctor": cmd_doctor,
    }

    if args.command in commands_map:
        commands_map[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
