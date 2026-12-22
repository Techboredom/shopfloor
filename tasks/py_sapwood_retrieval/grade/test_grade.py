import unittest
from retrieval import assemble_window, bm25_scorer


class TestGradeRetrieval(unittest.TestCase):
    def _session(self):
        return {
            "blocks": [
                {"block_id": "sys", "start_pos": 0, "token_count": 50, "tokens": [999]},
                {"block_id": "b1", "start_pos": 50, "token_count": 100, "tokens": [1, 2, 3, 4]},
                {"block_id": "b2", "start_pos": 150, "token_count": 300, "tokens": [10, 20, 30]},
                {"block_id": "b3", "start_pos": 450, "token_count": 80, "tokens": [10, 20, 50, 60]},
                {"block_id": "b4", "start_pos": 530, "token_count": 90, "tokens": [70, 80, 90]},
            ]
        }

    def test_generator_query_tokens_jaccard(self):
        session = self._session()
        gen = (t for t in [10, 20, 30])
        out = assemble_window(session, gen, max_blocks=1, weights=(1.0, 0.0))
        self.assertEqual([b["block_id"] for b in out], ["b2"])

    def test_generator_query_tokens_bm25(self):
        session = self._session()
        gen = (t for t in [10, 20, 30])
        out = assemble_window(session, gen, max_blocks=2, relevance_mode="bm25", weights=(1.0, 0.0))
        self.assertEqual([b["block_id"] for b in out], ["b2", "b3"])

    def test_bm25_scorer_with_generator_and_copied_block(self):
        session = self._session()
        scorer = bm25_scorer(session, (t for t in [10, 20, 30]), weights=(1.0, 0.0))
        copy_b2 = dict(session["blocks"][2])
        self.assertGreater(scorer(copy_b2), 0.99)

    def test_max_tokens_skips_oversized_block(self):
        session = self._session()
        # sys (50) + b2 (300) > 200, so b2 must be skipped and b3 (80) selected
        out = assemble_window(
            session,
            [10, 20, 30],
            max_blocks=2,
            max_tokens=200,
            pinned=["sys"],
            weights=(1.0, 0.0),
        )
        ids = [b["block_id"] for b in out]
        self.assertIn("sys", ids)
        self.assertIn("b3", ids)
        self.assertNotIn("b2", ids)
        self.assertLessEqual(sum(b["token_count"] for b in out), 200)

    def test_min_relevance_jaccard_excludes_irrelevant_recent_blocks(self):
        session = self._session()
        # b4 is most recent (high recency bonus) but has 0.0 lexical relevance
        out = assemble_window(
            session,
            [10, 20, 30],
            max_blocks=4,
            pinned=["sys"],
            weights=(1.0, 0.9),
            min_relevance=0.25,
        )
        ids = [b["block_id"] for b in out]
        self.assertEqual(ids, ["sys", "b2", "b3"])

    def test_min_relevance_bm25_preserves_anchors(self):
        session = self._session()
        out = assemble_window(
            session,
            [10, 20, 30],
            max_blocks=4,
            anchor_blocks=["sys"],
            relevance_mode="bm25",
            weights=(1.0, 0.9),
            min_relevance=0.5,
        )
        ids = [b["block_id"] for b in out]
        self.assertIn("sys", ids)
        self.assertIn("b2", ids)
        self.assertNotIn("b4", ids)
        self.assertNotIn("b1", ids)

    def test_min_relevance_ignored_with_custom_scorer(self):
        session = self._session()
        out = assemble_window(
            session,
            [99999],
            max_blocks=2,
            scorer=lambda b: float(b["start_pos"]),
            min_relevance=0.9,
        )
        self.assertEqual([b["block_id"] for b in out], ["b3", "b4"])


if __name__ == "__main__":
    unittest.main()
