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
    pos = 0
    while pos < n:
        chunk_size = min(n - pos, 65536)
        got = sock.recv_into(view[pos : pos + chunk_size])
        if got == 0:
            return None
        pos += got
    return bytes(buf)


def _read_header_len_bytes(sock: socket.socket) -> bytes | None:
    """Read 4 bytes: return None on clean EOF (0 bytes), raise ConnectionError on partial."""
    buf = bytearray(4)
    view = memoryview(buf)
    pos = 0
    while pos < 4:
        got = sock.recv_into(view[pos:4])
        if got == 0:
            if pos == 0:
                return None
            raise ConnectionError("connection closed mid-header-len")
        pos += got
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
    len_bytes = _read_header_len_bytes(sock)
    if len_bytes is None:
        return None
    header_len = int.from_bytes(len_bytes, "big")
    if header_len > MAX_HEADER_BYTES:
        raise ValueError(f"header too large: {header_len}")
    header_bytes = read_exactly(sock, header_len)
    if header_bytes is None:
        raise ConnectionError("connection closed mid-header")
    header = json.loads(header_bytes.decode("utf-8"))
    if not isinstance(header, dict):
        raise ValueError("header must be a JSON object")
    payload_len_bytes = read_exactly(sock, 4)
    if payload_len_bytes is None:
        raise ConnectionError("connection closed mid-payload-len")
    payload_len = int.from_bytes(payload_len_bytes, "big")
    if payload_len > MAX_PAYLOAD_BYTES:
        raise ValueError(f"payload too large: {payload_len}")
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
        entry_bytes = len(json.dumps(bid, separators=(",", ":")).encode("utf-8")) + per_id_overhead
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
    if max_messages < 0:
        raise ValueError("max_messages must be >= 0")
    out: list[tuple[dict, bytes]] = []
    for _ in range(max_messages):
        msg = recv_message(sock)
        if msg is None:
            break
        out.append(msg)
    return out
