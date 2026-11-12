"""KB retrieval eval — TASK-0201 (SPEC-0034, DESIGN-0034).

Golden queries across the four knowledge sources; the gate is recall@5 >=
0.80 and MRR >= 0.60. Runs outside `backend/tests` by design (DESIGN D8).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = Path(__file__).parent / "golden" / "kb_queries.json"

RECALL_THRESHOLD = 0.80
MRR_THRESHOLD = 0.60

# Import through the package-style entry so a missing implementation fails
# loudly instead of silently skipping.
sys.path.insert(0, str(ROOT))
from scripts.kb_search import search_kb  # noqa: E402


def _golden() -> list[dict]:
    queries = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert len(queries) >= 25, f"golden set too small: {len(queries)}"
    return queries


def test_golden_set_covers_all_four_sources() -> None:
    sources = {entry["source"] for entry in _golden()}
    assert sources == {1, 2, 3, 4}, f"missing sources: {sources}"


def test_recall_at_5() -> None:
    failures: list[str] = []
    recalls: list[float] = []
    for entry in _golden():
        # Full corpus on purpose: filtering by source would reduce recall to
        # "does the file exist" for the small contract/kb corpora.
        hits = search_kb(entry["query"], top_k=5)
        paths = [hit["path"] for hit in hits]
        relevant = entry["relevant"]
        found = sum(1 for doc in relevant if doc in paths)
        recall = found / len(relevant)
        recalls.append(recall)
        if recall == 0:
            failures.append(f"{entry['id']}: no relevant doc for {entry['query']!r} in {paths}")
    mean = sum(recalls) / len(recalls)
    assert not failures, failures
    assert mean >= RECALL_THRESHOLD, f"recall@5 {mean:.3f} < {RECALL_THRESHOLD}"


def test_mrr() -> None:
    reciprocal_ranks: list[float] = []
    misses: list[str] = []
    for entry in _golden():
        hits = search_kb(entry["query"], top_k=5)
        paths = [hit["path"] for hit in hits]
        positions = [paths.index(doc) + 1 for doc in entry["relevant"] if doc in paths]
        rank = min(positions) if positions else None
        if rank is None:
            misses.append(f"{entry['id']}: {entry['query']!r}")
            reciprocal_ranks.append(0.0)
        else:
            reciprocal_ranks.append(1.0 / rank)
    mean = sum(reciprocal_ranks) / len(reciprocal_ranks)
    assert not misses, misses
    assert mean >= MRR_THRESHOLD, f"MRR {mean:.3f} < {MRR_THRESHOLD}"


def test_search_is_local_and_capped() -> None:
    """The contract: no network, bounded output, real scores, source filter."""
    hits = search_kb("migration rollback evidence", top_k=3, sources=[2])
    assert len(hits) <= 3
    for hit in hits:
        assert hit["path"].startswith("docs/contracts/")
        assert isinstance(hit["score"], (int, float)) and hit["score"] > 0
        assert hit["snippet"]
