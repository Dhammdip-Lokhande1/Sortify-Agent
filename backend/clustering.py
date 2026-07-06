"""
Sortify — Clustering Engine
Clusters file embeddings into semantically coherent groups using HDBSCAN.
Files that don't fit any cluster are placed in a Miscellaneous bucket.
"""
from __future__ import annotations

import numpy as np
from typing import Optional

from .models import FileDocument, Cluster, ClusterFile


def cluster_documents(
    docs: list[FileDocument],
    min_cluster_size: int = 2,
    min_samples: int = 1,
) -> list[Cluster]:
    """
    Cluster *docs* by their embeddings using HDBSCAN on cosine distance.
    Returns a list of Cluster objects (including a misc bucket if needed).
    """
    if not docs:
        return []

    # Build embedding matrix
    dim = len(docs[0].embedding or [])
    if dim == 0:
        # No embeddings — single misc cluster
        return [_make_misc(docs)]

    matrix = np.array(
        [doc.embedding if doc.embedding else [0.0] * dim for doc in docs],
        dtype="float32",
    )

    # Normalize rows to unit length for cosine similarity
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1, norms)
    matrix = matrix / norms

    labels = _run_hdbscan(matrix, min_cluster_size, min_samples)

    # Group docs by label
    label_to_docs: dict[int, list[FileDocument]] = {}
    for doc, label in zip(docs, labels):
        label_to_docs.setdefault(label, []).append(doc)

    clusters: list[Cluster] = []
    misc_docs: list[FileDocument] = []

    for label, group in sorted(label_to_docs.items()):
        if label == -1:
            misc_docs.extend(group)
            continue
        cluster = Cluster(
            cluster_id=label,
            name=f"Cluster {label + 1}",
            rationale="",
            files=[
                ClusterFile(
                    path=d.path,
                    filename=d.filename,
                    extension=d.extension,
                )
                for d in group
            ],
        )
        clusters.append(cluster)

    # Add miscellaneous bucket
    if misc_docs:
        clusters.append(_make_misc(misc_docs))

    return clusters


def _run_hdbscan(matrix: np.ndarray, min_cluster_size: int, min_samples: int) -> list[int]:
    """Try HDBSCAN first, fall back to Agglomerative if not installed."""
    n = len(matrix)

    if n < 2:
        return [0] * n

    try:
        import hdbscan
        clusterer = hdbscan.HDBSCAN(
            min_cluster_size=max(2, min(min_cluster_size, n // 3 + 1)),
            min_samples=min_samples,
            metric="euclidean",  # euclidean on L2-normalized = cosine
            cluster_selection_epsilon=0.0,
        )
        labels = clusterer.fit_predict(matrix).tolist()
        return labels
    except ImportError:
        pass

    # Fallback: AgglomerativeClustering with Ward linkage
    from sklearn.cluster import AgglomerativeClustering
    from sklearn.metrics import pairwise_distances

    n_clusters = max(2, min(8, n // 3))
    cosine_dist = pairwise_distances(matrix, metric="cosine")

    ac = AgglomerativeClustering(
        n_clusters=n_clusters,
        metric="precomputed",
        linkage="average",
    )
    return ac.fit_predict(cosine_dist).tolist()


def _make_misc(docs: list[FileDocument]) -> Cluster:
    return Cluster(
        cluster_id=-1,
        name="Miscellaneous",
        rationale=(
            "These files did not match any clear project theme "
            "and have been left ungrouped for manual review."
        ),
        is_misc=True,
        files=[
            ClusterFile(
                path=d.path,
                filename=d.filename,
                extension=d.extension,
            )
            for d in docs
        ],
    )
