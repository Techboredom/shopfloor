import json
import unittest
import protocol
from protocol import chunk_ids_by_header_budget, recv_message, recv_message_batch


class FakeChunkedSocket:
    def __init__(self, data: bytes, max_chunk: int = 2):
        self._data = memoryview(data)
        self._pos = 0
        self._max_chunk = max_chunk

    def recv_into(self, buf):
        if self._pos >= len(self._data):
            return 0
        n = min(len(buf), self._max_chunk, len(self._data) - self._pos)
        buf[:n] = self._data[self._pos : self._pos + n]
        self._pos += n
        return n


def encode_frame(header_obj, payload: bytes = b"") -> bytes:
    h = json.dumps(header_obj, separators=(",", ":")).encode("utf-8")
    return len(h).to_bytes(4, "big") + h + len(payload).to_bytes(4, "big") + payload


class TestGradeProtocol(unittest.TestCase):
    def test_short_reads_loop(self):
        raw = encode_frame({"type": "get", "n": 1}, b"abcdefghij")
        sock = FakeChunkedSocket(raw, max_chunk=1)
        hdr, payload = recv_message(sock)
        self.assertEqual(hdr, {"type": "get", "n": 1})
        self.assertEqual(payload, b"abcdefghij")
        self.assertIsNone(recv_message(sock))

    def test_clean_eof_vs_partial_header_len(self):
        self.assertIsNone(recv_message(FakeChunkedSocket(b"", max_chunk=4)))
        with self.assertRaises(ConnectionError):
            recv_message(FakeChunkedSocket(b"\x00\x00", max_chunk=2))

    def test_truncated_mid_payload(self):
        raw = encode_frame({"type": "x"}, b"123456")[:-2]
        with self.assertRaises(ConnectionError):
            recv_message(FakeChunkedSocket(raw, max_chunk=3))

    def test_header_and_payload_limits(self):
        huge_hdr = (protocol.MAX_HEADER_BYTES + 1).to_bytes(4, "big") + b"{}"
        with self.assertRaises(ValueError):
            recv_message(FakeChunkedSocket(huge_hdr, max_chunk=8))

        h = b'{"t":1}'
        huge_pay = len(h).to_bytes(4, "big") + h + (protocol.MAX_PAYLOAD_BYTES + 1).to_bytes(4, "big")
        with self.assertRaises(ValueError):
            recv_message(FakeChunkedSocket(huge_pay, max_chunk=8))

    def test_non_dict_header_rejected(self):
        raw = encode_frame([1, 2, 3], b"")
        with self.assertRaises(ValueError):
            recv_message(FakeChunkedSocket(raw, max_chunk=8))

    def test_chunk_ids_utf8_and_json_escaping(self):
        # Each ID has quotes/escapes that json.dumps expands significantly (6 bytes per \u0000 or 2 per \")
        ids = ['a"b\\c\n', 'd"e\\f\n', 'g"h\\i\n']
        # json.dumps('a"b\\c\n') -> '"a\\"b\\\\c\\n"' (12 bytes) + per_id_overhead 1 = 13 bytes
        # With base_overhead=10, max_header_bytes=36 -> budget=26 -> 2 IDs fit (26), 3rd spills (39)
        chunks = chunk_ids_by_header_budget(
            ids, base_overhead=10, per_id_overhead=1, max_header_bytes=36
        )
        self.assertEqual(chunks, [ids[:2], ids[2:]])

        # Oversized single ID still makes progress
        big = ["x" * 100, "y"]
        chunks2 = chunk_ids_by_header_budget(
            big, base_overhead=10, per_id_overhead=1, max_header_bytes=30
        )
        self.assertEqual(chunks2, [["x" * 100], ["y"]])

    def test_recv_message_batch(self):
        raw = (
            encode_frame({"i": 1}, b"a")
            + encode_frame({"i": 2}, b"bb")
            + encode_frame({"i": 3}, b"ccc")
        )
        sock = FakeChunkedSocket(raw, max_chunk=2)
        first_two = recv_message_batch(sock, 2)
        self.assertEqual(first_two, [({"i": 1}, b"a"), ({"i": 2}, b"bb")])
        rest = recv_message_batch(sock, 5)
        self.assertEqual(rest, [({"i": 3}, b"ccc")])
        self.assertEqual(recv_message_batch(sock, 0), [])
        with self.assertRaises(ValueError):
            recv_message_batch(sock, -1)


if __name__ == "__main__":
    unittest.main()
