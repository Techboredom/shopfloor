import unittest
from retrieval import assemble_window


class TestPublicRetrieval(unittest.TestCase):
    def test_basic_jaccard_selection(self):
        session = {
            "blocks": [
                {"block_id": "b0", "start_pos": 0, "token_count": 100, "tokens": [1, 2, 3]},
                {"block_id": "b1", "start_pos": 100, "token_count": 100, "tokens": [10, 20, 30]},
                {"block_id": "b2", "start_pos": 200, "token_count": 100, "tokens": [4, 5, 6]},
            ]
        }
        out = assemble_window(session, [10, 20], max_blocks=1, pinned=["b0"])
        self.assertEqual([b["block_id"] for b in out], ["b0", "b1"])


if __name__ == "__main__":
    unittest.main()
