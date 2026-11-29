import json

import pytest

from scripts.sample_review import main, sample


def doc(name, year, body="Tội Trộm cắp\n tài sản"):
    return {
        "doc_name": name,
        "issued_date": f"{year}-01-01",
        "markdown": body,
        "court": "T",
    }


def write(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_sample_spreads_years_and_skips_other_offences():
    docs = [
        doc("a", 2018),
        doc("b", 2018),
        doc("c", 2018),
        doc("d", 2019),
        doc("e", 2019, "tội đánh bạc"),
        doc("f", 2020, "tàng trữ trái phép chất ma tuý"),
    ]
    picked = sample(docs, 4)
    assert sorted(item["issued_date"][:4] for item in picked) == [
        "2018",
        "2018",
        "2019",
        "2020",
    ]
    assert picked == sample(list(reversed(docs)), 4)


def test_main_writes_texts_and_an_unfilled_gold_file(tmp_path):
    documents, drafts = tmp_path / "documents.jsonl", tmp_path / "drafts.jsonl"
    write(documents, [doc("a", 2018), doc("b", 2019)])
    write(drafts, [{"doc_name": "b", "months": 12, "text": "x", "evidence": "y"}])
    output = tmp_path / "review"
    main([str(documents), str(drafts), str(output), "--size", "5"])
    gold = [
        json.loads(line)
        for line in (output / "review-gold.jsonl").read_text("utf-8").splitlines()
    ]
    assert gold[0] == {
        "doc_name": "a",
        "file": "texts/001.md",
        "issued_date": "2018-01-01",
        "expected_terms": None,
        "extractor_found": [],
        "draft": None,
    }
    assert gold[1]["draft"] == {"doc_name": "b", "months": 12}
    assert (output / "texts/002.md").read_text("utf-8") == doc("b", 2019)["markdown"]
    rows = (output / "review-sample.jsonl").read_text("utf-8").splitlines()
    assert [json.loads(line) for line in rows] == [doc("a", 2018), doc("b", 2019)]


def test_existing_gold_file_is_not_overwritten(tmp_path):
    documents, drafts = tmp_path / "documents.jsonl", tmp_path / "drafts.jsonl"
    write(documents, [doc("a", 2018)])
    write(drafts, [])
    arguments = [str(documents), str(drafts), str(tmp_path / "review")]
    main(arguments)
    gold = tmp_path / "review" / "review-gold.jsonl"
    gold.write_text("filled by the reviewer\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(arguments)
    assert gold.read_text(encoding="utf-8") == "filled by the reviewer\n"
