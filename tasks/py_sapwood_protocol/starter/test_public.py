import socket
import unittest
from protocol import recv_message, send_message


class TestPublicProtocol(unittest.TestCase):
    def test_roundtrip(self):
        a, b = socket.socketpair()
        try:
            send_message(a, {"type": "put", "id": "blk-1"}, b"hello")
            hdr, payload = recv_message(b)
            self.assertEqual(hdr, {"type": "put", "id": "blk-1"})
            self.assertEqual(payload, b"hello")
        finally:
            a.close()
            b.close()


if __name__ == "__main__":
    unittest.main()
