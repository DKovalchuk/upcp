#!/usr/bin/env python3
"""Deterministic local retrieval over the knowledge base (TASK-0201, DESIGN-0034).

BM25-lite scoring over committed markdown/json knowledge sources. No network,
no database. Layer 2 replaces the internals behind the same contract:

    search_kb(query, top_k=5, sources=None) -> [{doc_id, path, snippet, score}]

CLI: python scripts/kb_search.py "query" [--top-k 5] [--sources 1,2,3,4]
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Source map (DESIGN-0034 §2.2): 1 docs/specs, 2 generated contracts,
# 3 library notes/kb, 4 task experience.
SOURCE_RULES = (
    ("docs/contracts/", 2),
    ("docs/kb/", 3),
    ("tasks/", 4),
    ("docs/", 1),
    ("specs/", 1),
    ("decisions.md", 1),
)

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)
_NOISE = frozenset(
    ["the", "a", "an", "of", "to", "in", "for", "and", "or", "is", "are", "was", "were", "be", "with", "on", "at", "by", "it", "this", "that", "as", "from"]
)


def source_of(path: str) -> int:
    for prefix, source in SOURCE_RULES:
        if path.startswith(prefix):
            return source
    return 1


@lru_cache(maxsize=1)
def _corpus() -> tuple[tuple[str, str, str], ...]:
    """(path, source, text) for every knowledge document."""
    documents: list[tuple[str, str, str]] = []
    for base in ("docs", "specs", "tasks"):
        for path in sorted((ROOT / base).rglob("*.md")):
            relative = path.relative_to(ROOT).as_posix()
            documents.append((relative, source_of(relative), path.read_text(encoding="utf-8")))
    for name in ("decisions.md", "README.md"):
        path = ROOT / name
        if path.is_file():
            relative = path.as_posix().replace(f"{ROOT.as_posix()}/", "")
            documents.append((relative, source_of(relative), path.read_text(encoding="utf-8")))
    contracts = ROOT / "docs" / "contracts" / "openapi.json"
    if contracts.is_file():
        relative = contracts.relative_to(ROOT).as_posix()
        documents.append((relative, "2", contracts.read_text(encoding="utf-8")))
    return tuple(documents)


def _tokens(text: str) -> list[str]:
    tokens = []
    # split identifiers too: `field_validator` should match "field validator"
    for token in _TOKEN_RE.findall(text.replace("_", " ").lower()):
        if token in _NOISE:
            continue
        # naive plural stem: migration ~ migrations, table ~ tables
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        tokens.append(token)
    return tokens


@lru_cache(maxsize=1)
def _doc_tokens() -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(_tokens(text)) for _path, _source, text in _corpus())


@lru_cache(maxsize=1)
def _stats() -> tuple[dict[str, int], int, float]:
    """document frequencies, N, mean document length."""
    doc_freq: dict[str, int] = {}
    lengths: list[int] = []
    for tokens in _doc_tokens():
        lengths.append(len(tokens))
        for token in set(tokens):
            doc_freq[token] = doc_freq.get(token, 0) + 1
    mean_length = (sum(lengths) / len(lengths)) if lengths else 1.0
    return doc_freq, len(_doc_tokens()), mean_length


def _bm25_score(query_tokens: list[str], doc_index: int) -> float:
    doc_freq, total, mean_length = _stats()
    tokens = _doc_tokens()[doc_index]
    document_length = max(len(tokens), 1)
    k1, b = 1.2, 0.75
    counts: dict[str, int] = {}
    for token in tokens:
        if token in query_tokens:
            counts[token] = counts.get(token, 0) + 1
    score = 0.0
    for token in query_tokens:
        tf = counts.get(token)
        if not tf:
            continue
        df = doc_freq[token]
        idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
        denom = tf + k1 * (1 - b + b * document_length / mean_length)
        score += idf * (tf * (k1 + 1)) / denom
    return score


def search_kb(query: str, top_k: int = 5, sources: list[int] | None = None) -> list[dict]:
    query_tokens = _tokens(query)
    if not query_tokens:
        return []
    phrase = " ".join(query_tokens)
    results: list[dict] = []
    for index, (path, source, text) in enumerate(_corpus()):
        if sources is not None and int(source) not in sources:
            continue
        score = _bm25_score(query_tokens, index)
        if score <= 0:
            continue
        lowered = text.lower()
        if phrase and phrase in " ".join(lowered.split()):
            score *= 2.0
        if any(token in _tokens(Path(path).stem) for token in query_tokens):
            score *= 1.5
        results.append(
            {
                "doc_id": path,
                "path": path,
                "score": round(score, 4),
                "snippet": _snippet(lowered, query_tokens),
            }
        )
    results.sort(key=lambda hit: (-hit["score"], hit["path"]))
    return results[:top_k]


def _snippet(lowered: str, query_tokens: list[str]) -> str:
    position = min(
        (index for token in query_tokens if (index := lowered.find(token)) >= 0),
        default=0,
    )
    start = max(position - 60, 0)
    snippet = " ".join(lowered[start : start + 220].split())
    return snippet or " ".join(lowered[:120].split())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--sources", help="comma separated: 1,2,3,4")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    args = parser.parse_args()

    sources = [int(value) for value in args.sources.split(",")] if args.sources else None
    hits = search_kb(args.query, top_k=args.top_k, sources=sources)
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
    else:
        for hit in hits:
            print(f"{hit['score']:>8}  {hit['path']}")
        if not hits:
            print("no hits", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
