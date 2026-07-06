"""
Sortify — Pydantic data models
"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field


class FileDocument(BaseModel):
    """Represents a single scanned file with extracted content."""
    path: str
    filename: str
    extension: str
    size_bytes: int
    modified_time: float
    extracted_text: str = ""
    file_type: str = "unknown"
    file_hash: Optional[str] = None
    embedding: Optional[list[float]] = None


class ClusterFile(BaseModel):
    """A file within a cluster, with optional mismatch flag."""
    path: str
    filename: str
    extension: str
    is_misfit: bool = False


class Cluster(BaseModel):
    """A semantic cluster of files proposed by the agent."""
    cluster_id: int
    name: str = ""
    rationale: str = ""
    files: list[ClusterFile] = []
    is_misc: bool = False  # True for the unclustered / miscellaneous bucket


class SortPlan(BaseModel):
    """The full proposed reorganization plan."""
    target_folder: str
    clusters: list[Cluster] = []
    total_files: int = 0
    processing_time_seconds: float = 0.0


class ScanRequest(BaseModel):
    folder_path: str


class ApprovalRequest(BaseModel):
    target_folder: str
    approved_clusters: list[dict]   # [{cluster_id, name, files: [path]}]
    dry_run: bool = False


class UndoRequest(BaseModel):
    undo_log_path: str


class ProgressEvent(BaseModel):
    stage: str          # "scanning" | "extracting" | "embedding" | "clustering" | "reasoning" | "done" | "error"
    message: str
    progress: float = 0.0   # 0–1
    detail: Optional[str] = None


# ---------------------------------------------------------------------------
# Structured Agent Communication Schemas
# ---------------------------------------------------------------------------

class FileRecord(BaseModel):
    """Basic file representation for agents."""
    filename: str
    path: str
    file_type: str
    size_bytes: int


class ClusterEvidence(BaseModel):
    """Evidence compiled by Context Analyst for a semantic cluster."""
    cluster_id: int
    files: list[FileRecord]
    dominant_extensions: list[str]
    common_keywords: list[str]
    average_similarity: float
    is_misc: bool = False


class ClusterProposal(BaseModel):
    """Suggested naming and explanation for a cluster from Planner."""
    cluster_id: int
    folder_name: str
    rationale: str
    files: list[str]  # file paths


class CriticReview(BaseModel):
    """Quality and coherence review of a cluster from Critic."""
    cluster_id: int
    confidence: float  # 0.0 to 1.0
    potential_misfits: list[str]  # file paths
    concerns: list[str]
    recommendation: str  # "approve" | "skip" | "send_for_review"


class SafetyReview(BaseModel):
    """Safety and risk assessment of a proposed plan from Safety Guardian."""
    risk_status: str  # "SAFE" | "REVIEW_REQUIRED" | "BLOCKED"
    warnings: list[str]
    blocked_actions: list[str]


class MoveOperation(BaseModel):
    """A single deterministic file move action."""
    src: str
    dest: str


class MovePlan(BaseModel):
    """Full deterministic file movement plan."""
    plan_id: str
    target_folder: str
    moves: list[MoveOperation]
    integrity_hash: str
    timestamp: float


class ExecutionResult(BaseModel):
    """Result of plan execution from Executor."""
    plan_id: str
    success: bool
    moved: list[dict]  # [{"from": str, "to": str}]
    errors: list[str]
    timestamp: float


class UndoResult(BaseModel):
    """Result of undo/rollback execution."""
    success: bool
    restored: list[dict]  # [{"from": str, "to": str}]
    errors: list[str]

