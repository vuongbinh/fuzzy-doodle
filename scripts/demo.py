"""Show the model's prediction for one case on a page served to this computer only."""

import argparse
import json
import math
import re
import unicodedata
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import torch

from scripts.finetune_sentencing import MAX_CHUNKS, load, model_input, predict
from scripts.select_unreviewed import OFFENSES
from scripts.train_sentencing import (
    CHUNK_TOKENS,
    Case,
    apply_medians,
    chunk_ids,
    word_segmenter,
)
from src.sentencing_features import extract_facts


PAGE = Path(__file__).with_name("demo_page.html")
MAX_TEXT = 20_000
MAX_BODY = 100_000
_PRISON_TERM = re.compile(
    r"(?:năm|tháng)\s+tù|chung\s+thân|tử\s+hình"
    # "phạt tù ... 3 năm", but not a date such as "phạt tù ngày 5 tháng 3".
    r"|(?:phạt\s+tù|án\s+tù|tù\s+có\s+thời\s+hạn)(?:(?!ngày)\D){0,25}"
    r"\d+\s*(?:\([^)]{0,30}\))?\s*(?:năm|tháng)",
    re.IGNORECASE,
)
_WARNINGS = {
    "term": {
        "vi": "Văn bản có nêu mức phạt tù (của vụ này hoặc vụ trước). Văn bản huấn "
        "luyện không chứa mức án; hãy bỏ phần nêu mức án.",
        "en": "The text states a prison term (for this case or an earlier one). The "
        "model's training text held none; remove the length of the sentence.",
    },
    "long": {
        "vi": "Văn bản dài hơn phần mô hình đọc; chỉ một số đoạn được dùng.",
        "en": "The text is longer than the model reads; only some parts of it are used.",
    },
    "unseen": {
        "vi": "Không có vụ huấn luyện nào thuộc tội và khoản này; dùng trung vị chung.",
        "en": "No training case had this offence and clause; the overall median is used.",
    },
}


def predict_case(
    fitted, segment, offense: str, clause: str, text: str, accuracy: dict, device
) -> dict:
    """The prediction for one case, with what the model read and how it was tested."""
    if offense not in OFFENSES:
        raise ValueError("Choose Article 249 or Article 173")
    if clause not in ("", "1", "2", "3", "4"):
        raise ValueError("Choose a clause from 1 to 4, or none")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT:
        raise ValueError(f"Enter the facts of the case, at most {MAX_TEXT} characters")
    # The model learned composed Vietnamese; some programs paste it decomposed.
    text = unicodedata.normalize("NFC", text)
    article = f"BLHS2015:{offense}" + (f".{clause}" if clause else "")
    # The term is unknown here; no step below reads it.
    case = Case(
        "demo", date.today(), "unknown", OFFENSES[offense], article, 1.0, text.strip()
    )
    segmented = segment(model_input(case))
    tokenizer = fitted["tokenizer"]
    chunks = chunk_ids(tokenizer, segmented, MAX_CHUNKS)
    tokens = tokenizer.encode(segmented, add_special_tokens=False, verbose=False)
    room = CHUNK_TOKENS - tokenizer.num_special_tokens_to_add(pair=False)
    total = math.ceil(len(tokens) / room)
    raised = []
    if _PRISON_TERM.search(case.text):
        raised.append("term")
    if total > len(chunks):
        raised.append("long")
    if (case.offense, case.article) not in fitted["medians"]:
        raised.append("unseen")
    median = apply_medians(fitted["medians"], fitted["fallback"], [case])[0]
    return {
        "months": float(predict(fitted, [case], [chunks], device)[0]),
        "median_months": float(median),
        "facts": {
            name: value for name, value in extract_facts(case.text).items() if value > 0
        },
        "chunks_total": total,
        "chunks_read": len(chunks),
        "warnings": [_WARNINGS[name] for name in raised],
        "accuracy": accuracy.get(offense),
    }


def read_accuracy(verdict_path: Path) -> dict:
    """The final model's measured errors on unseen cases, for each offence."""
    verdict = json.loads(verdict_path.read_text(encoding="utf-8"))
    accuracy = {}
    for number, offense in OFFENSES.items():
        tested = verdict["by_offense"].get(offense)
        if tested:
            final, median = (tested["metrics"][name] for name in ("final", "median"))
            measures = ("mae_months", "within_3_months", "within_12_months")
            accuracy[number] = {
                "defendants": tested["test_defendants"],
                **{name: final[name] for name in measures},
                **{f"median_{name}": median[name] for name in measures},
            }
    return accuracy


def create_server(answer, port: int) -> HTTPServer:
    """Serve the page and `answer(offense, clause, text)` on 127.0.0.1.

    Requests are handled one at a time in the calling thread, as the word segmenter
    requires. Nothing about a request is logged.
    """

    class Handler(BaseHTTPRequestHandler):
        # A browser may open a connection and say nothing; do not wait for it.
        timeout = 5

        def log_message(self, *args):
            pass

        def _send(self, status, content, kind="application/json"):
            body = content.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; connect-src 'self'; img-src data:",
            )
            self.end_headers()
            self.wfile.write(body)

        def _refuse(self, status, message):
            self._send(status, json.dumps({"error": message}, ensure_ascii=False))

        def _local(self):
            # Another host name pointing here could let a web site read answers.
            names = ("127.0.0.1", "localhost")
            allowed = {f"{name}:{self.server.server_port}" for name in names}
            if self.headers.get("Host") in allowed:
                return True
            self._refuse(403, "Open this page as 127.0.0.1 or localhost")
            return False

        def do_GET(self):
            if not self._local():
                return
            if self.path != "/":
                self._refuse(404, "Not found")
                return
            self._send(200, PAGE.read_text(encoding="utf-8"), "text/html")

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                length = -1
            # Read the body first so that a refusal reaches the sender.
            body = self._read_body(length)
            if not self._local():
                return
            if self.path != "/predict":
                self._refuse(404, "Not found")
            elif self.headers.get_content_type() != "application/json":
                self._refuse(415, "Send JSON")
            elif length > MAX_BODY:
                self._refuse(413, "The text is too large")
            else:
                self._answer(body)

        def _read_body(self, length):
            """Return a body within the limit; read and drop a larger one."""
            if length <= MAX_BODY:
                return self.rfile.read(max(length, 0))
            while length > 0:
                dropped = self.rfile.read(min(length, MAX_BODY))
                if not dropped:
                    break
                length -= len(dropped)
            return b""

        def _answer(self, body):
            try:
                request = json.loads(body)
                values = [request[key] for key in ("offense", "clause", "text")]
            except (KeyError, TypeError, ValueError):
                self._refuse(400, "Send an offense, a clause and a text")
                return
            try:
                result = answer(*values)
            except ValueError as error:
                self._refuse(400, str(error))
            except Exception as error:
                # The message may quote the text, so only the kind is shown.
                print(f"prediction failed: {type(error).__name__}")
                self._refuse(500, "The prediction failed")
            else:
                self._send(200, json.dumps(result, ensure_ascii=False))

    return HTTPServer(("127.0.0.1", port), Handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path, help="Saved model folder")
    parser.add_argument("--vncorenlp-dir", required=True, type=Path)
    parser.add_argument(
        "--verdict", required=True, type=Path, help="verdict.json of that model"
    )
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    for path in (args.model / "settings.json", args.vncorenlp_dir, args.verdict):
        if not path.exists():
            parser.error(f"{path} not found")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    try:
        accuracy = read_accuracy(args.verdict)
        fitted = load(args.model, device)
        segment = word_segmenter(args.vncorenlp_dir)

        def answer(offense, clause, text):
            return predict_case(
                fitted, segment, offense, clause, text, accuracy, device
            )

        server = create_server(answer, args.port)
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Open http://127.0.0.1:{server.server_port}/ (Ctrl+C stops)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
