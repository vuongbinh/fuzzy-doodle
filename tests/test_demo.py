import json
import threading
import unicodedata
from http.client import HTTPConnection

import pytest

from scripts import finetune_sentencing
from scripts.demo import create_server, main, predict_case, read_accuracy

DRUGS = "tàng trữ trái phép chất ma túy"
ACCURACY = {"249": {"mae_months": 10.0}, "173": {"mae_months": 5.0}}


@pytest.fixture
def fitted(tiny_model):
    """A saved-model stand-in around the random encoder; no training."""
    return {
        "model": finetune_sentencing.Regressor(
            finetune_sentencing._load_encoder(str(tiny_model), None)
        ),
        "tokenizer": finetune_sentencing._load_tokenizer(str(tiny_model), None),
        "medians": {(DRUGS, "BLHS2015:249.1"): 18.0},
        "fallback": 12.0,
        "scale": 1.0,
        "facts": None,
    }


def ask(fitted, offense="249", clause="1", text="thu giữ 0,35 gam heroin"):
    return predict_case(
        fitted, lambda words: words, offense, clause, text, ACCURACY, "cpu"
    )


def warnings(result):
    return " ".join(warning["en"] for warning in result["warnings"])


def test_a_prediction_shows_median_facts_and_accuracy(fitted):
    result = ask(fitted)
    assert result["median_months"] == 18.0 and result["months"] >= 0
    assert result["facts"] == {
        "drug_grams_max": pytest.approx(0.35),
        "drug_grams_sum": pytest.approx(0.35),
        "drug_weight_count": 1,
        "drug_heroin": 1,
    }
    assert result["accuracy"] == {"mae_months": 10.0}
    assert result["chunks_total"] == result["chunks_read"] == 1
    assert result["warnings"] == []
    json.dumps(result)


def test_a_prison_term_in_the_text_is_warned_about(fitted):
    assert "prison term" in warnings(ask(fitted, text="đã bị phạt 2 năm tù"))


def test_a_text_longer_than_the_model_reads_is_warned_about(fitted):
    result = ask(fitted, text="a " * 5000)
    assert result["chunks_read"] == 8 < result["chunks_total"]
    assert "longer than" in warnings(result)


def test_an_unseen_clause_uses_the_overall_median_and_says_so(fitted):
    result = ask(fitted, clause="4")
    assert result["median_months"] == 12.0
    assert "No training case" in warnings(result)


@pytest.mark.parametrize(
    "change",
    [
        {"offense": "134"},
        {"offense": 249},
        {"clause": "5"},
        {"clause": None},
        {"text": "   "},
        {"text": "a" * 20001},
        {"text": 12},
    ],
)
def test_invalid_input_is_refused(fitted, change):
    with pytest.raises(ValueError):
        ask(fitted, **change)


def test_accuracy_comes_from_the_verdict_file(tmp_path):
    offence = {
        "test_defendants": 5,
        "metrics": {
            "median": {
                "mae_months": 7,
                "within_3_months": 0.5,
                "within_12_months": 0.9,
            },
            "final": {
                "mae_months": 6,
                "within_3_months": 0.4,
                "within_12_months": 0.8,
            },
        },
    }
    path = tmp_path / "verdict.json"
    path.write_text(
        json.dumps({"by_offense": {DRUGS: offence}}, ensure_ascii=False), "utf-8"
    )
    assert read_accuracy(path) == {
        "249": {
            "defendants": 5,
            "mae_months": 6,
            "within_3_months": 0.4,
            "within_12_months": 0.8,
            "median_mae_months": 7,
            "median_within_3_months": 0.5,
            "median_within_12_months": 0.9,
        }
    }


@pytest.fixture
def server():
    calls = []

    def answer(offense, clause, text):
        if text == "bad":
            raise ValueError("Text is bad")
        if text == "broken":
            raise RuntimeError("secret detail")
        calls.append((offense, clause, text))
        return {"months": 7}

    running = create_server(answer, 0)
    thread = threading.Thread(target=running.serve_forever, daemon=True)
    thread.start()
    yield running.server_port, calls
    running.shutdown()
    running.server_close()


def request(port, method="POST", path="/predict", body=None, **headers):
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    if isinstance(body, dict):
        body = json.dumps(body).encode()
    sent = {"Content-Type": "application/json"}
    sent.update({key.replace("_", "-"): value for key, value in headers.items()})
    connection.request(method, path, body=body, headers=sent)
    response = connection.getresponse()
    content = response.read().decode("utf-8")
    connection.close()
    return response.status, content


GOOD = {"offense": "249", "clause": "1", "text": "chữ"}


def test_the_server_serves_the_page_and_answers(server):
    port, calls = server
    status, page = request(port, "GET", "/")
    assert status == 200 and "<form" in page
    status, body = request(port, body=GOOD)
    assert status == 200 and json.loads(body) == {"months": 7}
    assert calls == [("249", "1", "chữ")]
    status, _ = request(port, body=GOOD, Host=f"localhost:{port}")
    assert status == 200


@pytest.mark.parametrize(
    "options, status",
    [
        ({"body": GOOD, "Host": "evil.example"}, 403),
        ({"method": "GET", "path": "/", "Host": "evil.example"}, 403),
        ({"body": GOOD, "Content_Type": "text/plain"}, 415),
        ({"body": b"x" * 100_001}, 413),
        ({"body": b"not json"}, 400),
        ({"body": b"[1]"}, 400),
        ({"body": {"offense": "249"}}, 400),
        ({"body": GOOD | {"text": "bad"}}, 400),
        ({"body": GOOD | {"text": "broken"}}, 500),
        ({"body": GOOD, "path": "/other"}, 404),
        ({"method": "GET", "path": "/settings.json"}, 404),
    ],
)
def test_the_server_refuses_what_it_should(server, options, status):
    port, calls = server
    got, body = request(port, **options)
    assert got == status
    assert "secret detail" not in body
    assert calls == []


def test_the_server_listens_only_on_this_computer():
    running = create_server(lambda *args: {}, 0)
    assert running.server_address[0] == "127.0.0.1"
    running.server_close()


def test_the_page_loads_nothing_from_outside_and_inserts_text_only():
    from scripts.demo import PAGE

    page = PAGE.read_text(encoding="utf-8")
    assert "http://" not in page and "https://" not in page
    assert "innerHTML" not in page and "insertAdjacentHTML" not in page


@pytest.mark.parametrize("missing", ["--model", "--vncorenlp-dir", "--verdict"])
def test_a_missing_file_stops_the_start_with_its_name(tmp_path, capsys, missing):
    (tmp_path / "model").mkdir()
    (tmp_path / "model/settings.json").write_text("{}", "utf-8")
    (tmp_path / "segmenter").mkdir()
    (tmp_path / "verdict.json").write_text("{}", "utf-8")
    paths = {
        "--model": tmp_path / "model",
        "--vncorenlp-dir": tmp_path / "segmenter",
        "--verdict": tmp_path / "verdict.json",
    }
    paths[missing] = tmp_path / "gone"
    with pytest.raises(SystemExit):
        main([str(part) for pair in paths.items() for part in pair])
    assert "gone" in capsys.readouterr().err


def test_the_policy_allows_only_what_the_page_needs(server):
    port, _ = server
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    connection.request("GET", "/")
    response = connection.getresponse()
    policy = response.getheader("Content-Security-Policy")
    response.read()
    connection.close()
    assert "default-src 'none'" in policy
    # The page's icon is an empty data address, so no icon is requested.
    assert "img-src data:" in policy
    assert "http" not in policy and "*" not in policy


@pytest.mark.parametrize(
    "sentence",
    [
        "bị phạt 2 năm tù",
        "xử phạt tù có thời hạn 3 năm",
        "hình phạt tù 18 (mười tám) tháng",
        "bị án tù chung thân",
        "bị tuyên tử hình",
        unicodedata.normalize("NFD", "bị phạt 2 năm tù"),
    ],
)
def test_common_ways_of_stating_a_term_are_warned_about(fitted, sentence):
    assert "prison term" in warnings(ask(fitted, text=f"Bị cáo {sentence}."))


@pytest.mark.parametrize(
    "text",
    [
        "Chấp hành xong án phạt tù ngày 5 tháng 3 năm 2020.",
        "Sau 2 năm bị cáo lại phạm tội.",
    ],
)
def test_dates_and_durations_alone_are_not_a_stated_term(fitted, text):
    assert ask(fitted, text=text)["warnings"] == []


def test_composed_and_decomposed_text_give_the_same_result(fitted):
    text = "Bị cáo cất giữ 0,35 gam ma túy loại Hêrôin."
    composed = ask(fitted, text=unicodedata.normalize("NFC", text))
    decomposed = ask(fitted, text=unicodedata.normalize("NFD", text))
    assert decomposed == composed


def test_the_page_says_the_errors_are_averages_beside_the_median():
    from scripts.demo import PAGE

    page = PAGE.read_text(encoding="utf-8")
    assert "not the error of this prediction" in page
    assert "median_within_3_months" in page and "median_within_12_months" in page
