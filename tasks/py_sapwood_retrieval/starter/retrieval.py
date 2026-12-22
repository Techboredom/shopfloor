"""RAG-style block selection / context assembly (from Sapwood-kv)."""

from __future__ import annotations

import math
from collections import Counter
from typing import Callable, Iterable, Optional


def token_jaccard(block_tokens: Iterable[int], query_tokens: Iterable[int]) -> float:
    """Jaccard overlap between a block's token set and the query's token set."""
    a = block_tokens if isinstance(block_tokens, (set, frozenset)) else set(block_tokens)
    b = query_tokens if isinstance(query_tokens, (set, frozenset)) else set(query_tokens)
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def block_tokens(block: dict) -> list[int]:
    return list(block.get("tokens") or [])


def token_overlap_score(block: dict, query_tokens: Iterable[int]) -> float:
    return token_jaccard(block_tokens(block), query_tokens)


def recency_bonus(block: dict, ref_pos: int = 0) -> float:
    pos = block.get("start_pos", 0)
    if ref_pos <= 0:
        return 1.0 if pos >= 0 else 0.0
    return max(0.0, min(1.0, pos / ref_pos))


def combined_score(
    block: dict,
    query_tokens: Iterable[int],
    ref_pos: int,
    weights: tuple[float, float] = (1.0, 0.25),
) -> float:
    relw, recw = weights
    return relw * token_overlap_score(block, query_tokens) + recw * recency_bonus(block, ref_pos)


def compute_idf(blocks: Iterable[dict]) -> dict[int, float]:
    block_list = list(blocks)
    n_docs = len(block_list)
    if n_docs == 0:
        return {}
    df: Counter[int] = Counter()
    for b in block_list:
        for tok in set(block_tokens(b)):
            df[tok] += 1
    return {
        tok: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
        for tok, freq in df.items()
    }


def bm25_score(
    block_toks: Iterable[int],
    query_tokens: Iterable[int],
    idf: dict[int, float],
    avg_dl: float,
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> float:
    toks = list(block_toks)
    dl = len(toks)
    if dl == 0 or avg_dl <= 0:
        return 0.0
    tf = Counter(toks)
    norm = k1 * (1.0 - b + b * (dl / avg_dl))
    score = 0.0
    for q in query_tokens:
        freq = tf.get(q, 0)
        if freq == 0:
            continue
        tok_idf = idf.get(q, 0.0)
        score += tok_idf * ((freq * (k1 + 1.0)) / (freq + norm))
    return score


def bm25_scorer(
    session: dict,
    query_tokens: Iterable[int],
    *,
    weights: tuple[float, float] = (1.0, 0.25),
    k1: float = 1.5,
    b: float = 0.75,
) -> Callable[[dict], float]:
    blocks = list(session.get("blocks", []))
    idf = compute_idf(blocks)
    lengths = [len(block_tokens(blk)) for blk in blocks]
    avg_dl = (sum(lengths) / len(lengths)) if lengths else 0.0
    ref_pos = max((blk.get("start_pos", 0) for blk in blocks), default=0)
    relw, recw = weights

    raw_scores: dict[int, float] = {}
    max_raw = 0.0
    if avg_dl > 0:
        for blk in blocks:
            # BUG: passes query_tokens directly without materializing!
            s = bm25_score(block_tokens(blk), query_tokens, idf, avg_dl, k1=k1, b=b)
            raw_scores[id(blk)] = s
            if s > max_raw:
                max_raw = s

    def scorer(blk: dict) -> float:
        raw = raw_scores.get(id(blk), 0.0)
        rel = (raw / max_raw) if max_raw > 0 else 0.0
        return relw * rel + recw * recency_bonus(blk, ref_pos)

    return scorer


def assemble_window(
    session: dict,
    query_tokens: Optional[Iterable[int]] = None,
    *,
    max_blocks: int = 4,
    max_tokens: Optional[int] = None,
    pinned: Iterable[str] | None = None,
    anchor_blocks: Iterable[str] | None = None,
    weights: tuple[float, float] = (1.0, 0.25),
    scorer: Optional[Callable[[dict], float]] = None,
    relevance_mode: str = "jaccard",
) -> list[dict]:
    blocks = list(session.get("blocks", []))
    if not blocks:
        return []

    pinned_ids = set(pinned or []) | set(anchor_blocks or [])
    ref_pos = max((b.get("start_pos", 0) for b in blocks), default=0)

    if scorer is not None:
        score_fn = scorer
    elif relevance_mode == "bm25":
        score_fn = bm25_scorer({"blocks": blocks}, query_tokens or [], weights=weights)
    elif relevance_mode == "jaccard":
        def score_fn(b: dict) -> float:
            # BUG: passes query_tokens directly (generator gets exhausted!)
            return combined_score(b, query_tokens or [], ref_pos, weights)
    else:
        raise ValueError(f"unsupported relevance_mode: {relevance_mode!r}")

    forced = [b for b in blocks if b.get("block_id") in pinned_ids]
    rest = [b for b in blocks if b.get("block_id") not in pinned_ids]

    rest.sort(key=score_fn, reverse=True)

    selected: list[dict] = list(forced)
    selected_tokens = sum(b.get("token_count", 0) for b in forced)
    non_pinned_slots = max_blocks

    for b in rest:
        if non_pinned_slots <= 0:
            break
        if max_tokens is not None and selected_tokens + b.get("token_count", 0) > max_tokens:
            break  # BUG: breaks instead of skipping oversized block
        selected.append(b)
        selected_tokens += b.get("token_count", 0)
        non_pinned_slots -= 1

    selected.sort(key=lambda b: b.get("start_pos", 0))
    return selected
