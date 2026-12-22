"""Length-prefixed framing over TCP (from Sapwood-kv)."""

from __future__ import annotations

import json
import socket

MAX_HEADER_BYTES = 64 * 1024
MAX_PAYLOAD_BYTES = 256 * 1024 * 1024


def read_exactly(sock: socket.socket, n: int) -> bytes | None:
    """Read exactly n bytes, or return None on EOF."""
    if n == 0:
        return b""
    buf = bytearray(n)
    view = memoryview(buf)
    got = sock.recv_into(view)  # BUG: single recv_into doesn't loop on short reads!
    if got < n:
        return None
    return bytes(buf)


def send_message(sock: socket.socket, header: dict, payload: bytes = b"") -> None:
    h = json.dumps(header, separators=(",", ":")).encode("utf-8")
    if len(h) > MAX_HEADER_BYTES:
        raise ValueError("header too large")
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise ValueError("payload too large")
    sock.sendall(len(h).to_bytes(4, "big") + h + len(payload).to_bytes(4, "big"))
    if payload:
        sock.sendall(payload)


def recv_message(sock: socket.socket) -> tuple[dict, bytes] | None:
    """Read one frame. Returns (header, payload) or None on clean EOF."""
    len_bytes = read_exactly(sock, 4)
    if len_bytes is None:
        return None  # BUG: masks truncated 1..3 byte header length as clean EOF
    header_len = int.from_bytes(len_bytes, "big")
    # BUG: missing MAX_HEADER_BYTES guard
    header_bytes = read_exactly(sock, header_len)
    if header_bytes is None:
        raise ConnectionError("connection closed mid-header")
    header = json.loads(header_bytes.decode("utf-8"))
    # BUG: missing isinstance(header, dict) check
    payload_len_bytes = read_exactly(sock, 4)
    if payload_len_bytes is None:
        raise ConnectionError("connection closed mid-payload-len")
    payload_len = int.from_bytes(payload_len_bytes, "big")
    # BUG: missing MAX_PAYLOAD_BYTES guard
    payload = read_exactly(sock, payload_len) if payload_len else b""
    if payload is None:
        raise ConnectionError("connection closed mid-payload")
    return header, payload


def chunk_ids_by_header_budget(
    block_ids: list[str],
    *,
    base_overhead: int,
    per_id_overhead: int,
    max_header_bytes: int | None = None,
) -> list[list[str]]:
    """Split block_ids into chunks whose JSON headers fit within max_header_bytes."""
    limit = MAX_HEADER_BYTES if max_header_bytes is None else max_header_bytes
    budget = max(1, limit - base_overhead)
    chunks: list[list[str]] = []
    cur: list[str] = []
    cur_bytes = 0
    for bid in block_ids:
        # BUG: uses raw character length instead of JSON-encoded UTF-8 byte length
        entry_bytes = len(bid) + 2 + per_id_overhead
        if cur and cur_bytes + entry_bytes > budget:
            chunks.append(cur)
            cur = [bid]
            cur_bytes = entry_bytes
        else:
            cur.append(bid)
            cur_bytes += entry_bytes
    if cur:
        chunks.append(cur)
    return chunks


def recv_message_batch(sock: socket.socket, max_messages: int) -> list[tuple[dict, bytes]]:
    raise NotImplementedError
