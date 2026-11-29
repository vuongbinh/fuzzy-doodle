"""Prefill local annotation drafts for review from extracted judgment candidates."""

import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path

from scripts.map_sentencing_courts import TO_2025, load_aliases, resolve
from scripts.prepare_sentencing import read_jsonl, write_jsonl
from src.sentencing_charge import extract_charge
from src.sentencing_facts import prefill_facts


def prefill(documents, candidates, summary, aliases=(), unmapped=False):
    """Draft one-term cases; with `unmapped`, only those whose court has no province."""
    for document, candidate in zip(documents, candidates, strict=True):
        doc_name = document["doc_name"]
        if doc_name != candidate["doc_name"]:
            raise ValueError("Candidate judgment IDs must match documents in order")
        issued = date.fromisoformat(document["issued_date"])
        counts = summary[issued.year]
        counts["documents"] += 1
        suggestions = candidate["suggestions"]
        if len(suggestions) != 1:
            counts["without_one_term"] += 1
            continue
        suggestion = suggestions[0]
        court = document["court"]
        province = resolve(court, issued, aliases)
        if (province is None) is not unmapped:
            counts["mapped_province" if unmapped else "unresolved_province"] += 1
            continue
        markdown = document["markdown"]
        defendant = suggestion["defendant"]
        charge = extract_charge(markdown, defendant)
        if charge is None:
            counts["unresolved_charge"] += 1
            continue
        text = prefill_facts(
            markdown,
            defendant_names=(defendant,),
            court=court,
            localities=(
                tuple(TO_2025)
                if province is None
                else (*TO_2025, province.province_at_issue, province.province_2025)
            ),
        )
        if text is None:
            counts["unresolved_text"] += 1
            continue
        counts["draft_annotations"] += 1
        yield {
            "doc_name": doc_name,
            "defendant_id": "1",
            "approved": False,
            "province": province.province_2025 if province else "unknown",
            "province_at_issue": province.province_at_issue if province else None,
            "province_method": province.method if province else "unmapped",
            "offense": charge["offense"],
            "article": charge["article"],
            "months": suggestion["months"],
            "text": text,
            "evidence": suggestion["evidence"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", type=Path)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("drafts", type=Path)
    parser.add_argument("--court-aliases", type=Path)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument(
        "--unmapped",
        action="store_true",
        help="Draft only cases whose court has no province",
    )
    args = parser.parse_args()
    aliases = load_aliases(args.court_aliases) if args.court_aliases else ()
    by_year = defaultdict(Counter)
    write_jsonl(
        args.drafts,
        prefill(
            read_jsonl(args.documents),
            read_jsonl(args.candidates),
            by_year,
            aliases,
            args.unmapped,
        ),
    )
    summary = {
        "overall": dict(sum(by_year.values(), Counter())),
        "by_year": dict(sorted(by_year.items())),
    }
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
