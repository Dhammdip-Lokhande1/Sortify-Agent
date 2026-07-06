"""
Sortify — Local LLM Reasoner
Uses Ollama (local LLM) to name each cluster and generate a rationale.
Falls back to heuristic naming if Ollama is not available.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

from .models import Cluster, ClusterFile

# Ollama API base (local only)
OLLAMA_BASE = "http://localhost:11434"
PREFERRED_MODELS = ["llama3", "llama3.2", "llama3.1", "qwen2", "qwen2.5", "mistral", "phi3"]
_ollama_model: Optional[str] = None


def _get_ollama_model() -> Optional[str]:
    """Return the first available Ollama model, or None if Ollama isn't running."""
    global _ollama_model
    if _ollama_model is not None:
        return _ollama_model

    try:
        import urllib.request
        with urllib.request.urlopen(f"{OLLAMA_BASE}/api/tags", timeout=3) as resp:
            data = json.loads(resp.read())
        models = [m["name"] for m in data.get("models", [])]
        for preferred in PREFERRED_MODELS:
            for model in models:
                if model.startswith(preferred):
                    _ollama_model = model
                    return _ollama_model
        if models:
            _ollama_model = models[0]
            return _ollama_model
    except Exception:  # noqa: BLE001
        pass

    return None


def _ollama_generate(prompt: str, model: str) -> str:
    """Call Ollama generate API and return the full response text."""
    import urllib.request
    payload = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.3, "num_predict": 256},
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{OLLAMA_BASE}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())
    return data.get("response", "").strip()


def reason_clusters(clusters: list[Cluster]) -> list[Cluster]:
    """
    For each non-misc cluster, use the local LLM (or heuristic fallback) to:
      1. Propose a short project name
      2. Write a one-sentence rationale
      3. Flag any misfit files
    Returns the mutated list of clusters.
    """
    model = _get_ollama_model()

    for cluster in clusters:
        if cluster.is_misc:
            continue

        if model:
            _reason_with_llm(cluster, model)
        else:
            _reason_heuristic(cluster)

    return clusters


def _reason_with_llm(cluster: Cluster, model: str):
    """Use the local Ollama LLM to name + rationale a cluster."""
    file_list = "\n".join(
        f"- {f.filename}" for f in cluster.files[:25]
    )

    prompt = f"""You are a smart file organizer assistant. Given a list of files that were clustered together based on content similarity, your job is to:
1. Suggest a short, descriptive folder name (2-5 words, CamelCase or Title Case, no spaces — use underscores if needed).
2. Write ONE concise sentence explaining why these files belong together (max 120 chars).
3. List any filenames that seem like poor fits for this cluster (comma separated). If all fit well, write "none".

Files in cluster:
{file_list}

Respond ONLY in this exact JSON format (no extra text):
{{
  "folder_name": "...",
  "rationale": "...",
  "misfits": "..."
}}"""

    try:
        raw = _ollama_generate(prompt, model)
        # Extract JSON from response (handle markdown code fences)
        json_match = re.search(r"\{.*?\}", raw, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
            cluster.name = _sanitize_folder_name(result.get("folder_name", cluster.name))
            cluster.rationale = result.get("rationale", "").strip()
            misfits_raw = result.get("misfits", "none").lower()
            if misfits_raw and misfits_raw != "none":
                misfit_names = {m.strip().lower() for m in misfits_raw.split(",")}
                for f in cluster.files:
                    if f.filename.lower() in misfit_names:
                        f.is_misfit = True
        else:
            _reason_heuristic(cluster)
    except Exception:  # noqa: BLE001
        _reason_heuristic(cluster)


def _reason_heuristic(cluster: Cluster):
    """Heuristic fallback naming when LLM is unavailable."""
    # Gather extensions
    ext_counter = Counter(f.extension.lower() for f in cluster.files)
    most_common_ext = ext_counter.most_common(1)[0][0].lstrip(".") if ext_counter else "files"

    # Try to extract common words from filenames
    words: list[str] = []
    for f in cluster.files:
        stem = Path(f.filename).stem.lower()
        # Split on separators
        parts = re.split(r"[\s_\-\.]+", stem)
        words.extend(p for p in parts if len(p) > 3 and not p.isdigit())

    word_counter = Counter(words)
    top_words = [w for w, _ in word_counter.most_common(3)]

    if top_words:
        raw_name = "_".join(w.capitalize() for w in top_words[:2])
    else:
        raw_name = f"{most_common_ext.capitalize()}_Files"

    cluster.name = _sanitize_folder_name(raw_name)
    file_types = list(dict.fromkeys(f.extension.lstrip(".").upper() for f in cluster.files[:4]))
    cluster.rationale = (
        f"These {len(cluster.files)} files share similar naming patterns "
        f"and content ({', '.join(file_types)})."
    )


def _sanitize_folder_name(name: str) -> str:
    """Make a name safe as a folder name."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = name.strip(". ")
    return name[:60] or "Project"


def check_ollama_status() -> dict:
    """Return a dict with Ollama availability info for the UI."""
    model = _get_ollama_model()
    return {
        "available": model is not None,
        "model": model or "none",
        "message": (
            f"Ollama running — using model '{model}'"
            if model
            else "Ollama not detected — using heuristic cluster naming (install Ollama for AI-powered naming)"
        ),
    }
