import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from predbot.server import MAX_FACTS_CHARS, create_server


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        with open(os.path.join(self.tmp.name, "index.html"), "w", encoding="utf-8") as f:
            f.write("<!doctype html><title>PredBot Test</title>")

        def fake_assess(facts: str) -> dict:
            if "raise" in facts:
                raise RuntimeError("boom")
            if "unknown" in facts:
                return {"unrecognised": True}
            return {"offence": {"article": 173}, "estimateMonths": 18, "penaltyType": "tu_co_thoi_han"}

        self.httpd = create_server("127.0.0.1", 0, fake_assess, static_dir=self.tmp.name)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def _post(self, payload: bytes):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/assess",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urllib.request.urlopen(req, timeout=5)

    def test_health_and_static_index_and_path_traversal_guard(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=5) as r:
            self.assertEqual(r.status, 200)
            body = json.loads(r.read())
            self.assertEqual(body["status"], "ok")
            self.assertEqual(body["articles"], [173, 249, 250, 251, 255, 260, 321, 322])
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as r:
            self.assertEqual(r.status, 200)
            self.assertIn("PredBot Test", r.read().decode("utf-8"))
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/../server.py", timeout=5)
        self.assertIn(ctx.exception.code, (400, 403, 404))
        ctx.exception.close()

    def test_assess_success_and_unrecognised(self):
        with self._post(json.dumps({"facts": "trộm 60 triệu"}).encode()) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(json.loads(r.read())["estimateMonths"], 18)
        with self._post(json.dumps({"facts": "unknown crime"}).encode()) as r:
            self.assertEqual(json.loads(r.read()), {"unrecognised": True})

    def test_validation_400_and_error_500(self):
        bad_payloads = [
            b"not-json",
            json.dumps(["not-an-object"]).encode(),
            json.dumps({"facts": 123}).encode(),
            json.dumps({"facts": "   "}).encode(),
            json.dumps({"facts": "a" * (MAX_FACTS_CHARS + 1)}).encode(),
        ]
        for bad in bad_payloads:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._post(bad)
            self.assertEqual(ctx.exception.code, 400)
            ctx.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as ctx500:
            self._post(json.dumps({"facts": "raise"}).encode())
        self.assertEqual(ctx500.exception.code, 500)
        ctx500.exception.close()


if __name__ == "__main__":
    unittest.main()
