import json
import math
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from http.server import ThreadingHTTPServer

from citebench.__main__ import DATA
from citebench.search import (MODES, Index, Passage, benchmark, load_corpus,
                              load_judgements, metrics)
from citebench.web import handler_for


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.index = Index(load_corpus(DATA / "corpus"))
        self.labels = load_judgements(DATA / "judgements.json", set(self.index.passages))

    def test_provenance_maps_to_exact_source_lines(self):
        root = DATA / "corpus"
        for passage in self.index.passages.values():
            lines = (root / passage.source).read_text().splitlines()
            self.assertEqual(passage.text, "\n".join(lines[passage.line_start - 1:passage.line_end]))

    def test_multiline_passage_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td, "sample.md")
            source.write_text("# Heading\n\nFirst\nsecond\n\nAnother paragraph.\n", encoding="utf-8")
            first, second = load_corpus(Path(td))
            self.assertEqual((first.id, first.line_start, first.line_end, first.text),
                             ("sample:1", 3, 4, "First\nsecond"))
            self.assertEqual((second.id, second.line_start, second.line_end),
                             ("sample:2", 6, 6))

    def test_character_matching_recovers_typos_that_bm25_cannot(self):
        query = "rotatte expozed build credentails"
        self.assertEqual(self.index.search(query, "chargram", 1)[0].passage.id, "access:2")
        self.assertEqual(self.index.search("retenton", "bm25"), [])
        self.assertEqual(self.index.search("retenton", "chargram", 1)[0].passage.id,
                         "experiments:2")

    def test_empty_query_and_bad_k(self):
        for mode in MODES:
            self.assertEqual(self.index.search(" + $# ", mode), [])
        with self.assertRaises(ValueError):
            self.index.search("anything", k=0)

    def test_ties_use_passage_id_not_input_order(self):
        first = Passage("z:1", "same title", "same text", "z.md", 3, 3)
        second = Passage("a:1", "same title", "same text", "a.md", 3, 3)
        for mode in MODES:
            self.assertEqual([p.passage.id for p in Index([first, second]).search("same", mode)],
                             ["a:1", "z:1"])

    def test_metric_values_and_no_double_count(self):
        grades = {"preferred": 3, "helpful": 1}
        result = metrics(["other", "helpful", "preferred", "preferred"], grades, 2)
        self.assertEqual(result["mrr"], .5)
        self.assertEqual(result["recall"], .5)
        self.assertAlmostEqual(result["ndcg"],
                               (1 / math.log2(3)) / (7 + 1 / math.log2(3)))
        self.assertEqual(metrics(["preferred", "preferred"], grades, 3)["recall"], .5)
        self.assertEqual(metrics([], grades, 3), dict(mrr=0, recall=0, ndcg=0))

    def test_benchmark_and_label_integrity(self):
        self.assertEqual({row.split for row in self.labels}, {"dev", "test"})
        test = [row for row in self.labels if row.split == "test"]
        result = benchmark(self.index, test, MODES, 5)
        self.assertEqual(len(test), 12)
        self.assertTrue(all(0 <= n <= 1 for r in result.values() for n in r["average"].values()))
        self.assertGreater(result["hybrid"]["average"]["ndcg"],
                           result["bm25"]["average"]["ndcg"])
        with tempfile.TemporaryDirectory() as td:
            p = Path(td, "labels.json")
            p.write_text('[{"id":"q","split":"test","query":"x","grades":{"wrong:1":3}}]')
            with self.assertRaisesRegex(ValueError, "invalid benchmark row"):
                load_judgements(p, set(self.index.passages))

    def test_command_line_reports_json(self):
        response = subprocess.run([sys.executable, "-m", "citebench", "evaluate",
                                   "--split", "test", "--json"], check=True,
                                  capture_output=True, text=True)
        result = json.loads(response.stdout)
        self.assertEqual(result["split"], "test")
        self.assertEqual(len(result["modes"]["hybrid"]["queries"]), 12)


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        index = Index(load_corpus(DATA / "corpus"))
        labels = load_judgements(DATA / "judgements.json", set(index.passages))
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(index, labels))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_dashboard_search_citation_and_metrics(self):
        with urlopen(self.url + "/?" + urlencode({"q": "retenton", "mode": "chargram"}),
                     timeout=3) as reply:
            body = reply.read().decode()
            self.assertEqual(reply.status, 200)
            self.assertIn("experiments.md:5–5", body)
            self.assertIn("12 labeled test queries", body)
            self.assertIn("default-src 'none'", reply.headers["Content-Security-Policy"])

    def test_source_page_highlights_selected_passage(self):
        source = self.url + "/source?" + urlencode({"id": "delivery:2", "q": "callback"})
        with urlopen(source, timeout=3) as reply:
            body = reply.read().decode()
            self.assertIn('id="hit" class="chosen"', body)
            self.assertIn("HMAC SHA-256", body)
            self.assertIn("dead-letter queue", body)
            self.assertNotIn("day-seven retention", body)
            self.assertIn("Back to search", body)

    def test_query_is_escaped_and_unknown_path_is_missing(self):
        query = "<script>alert(1)</script>"
        with urlopen(self.url + "/?" + urlencode({"q": query}), timeout=3) as reply:
            body = reply.read().decode()
            self.assertNotIn(query, body)
            self.assertIn("&lt;script&gt;", body)
        with self.assertRaises(HTTPError) as error:
            urlopen(self.url + "/some-file", timeout=3)
        self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
