"""Audit the first-instance criminal cohort from a pinned dataset revision."""

import argparse
import json
from pathlib import Path

import duckdb

REVISION = "8ace3afc9c974afd51e12dccbefd4b3ba54ce1ec"
ROOT = f"https://huggingface.co/datasets/tmquan/cbba-toaan-gov-vn/resolve/{REVISION}"
URLS = [f"{ROOT}/documents-{i:05d}-of-00016.parquet" for i in range(16)]


def run(
    output: Path, sources: list[str], per_year: int, *, all_documents: bool = False
) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as db:
        db.execute(
            """CREATE TEMP TABLE eligible AS
               SELECT doc_name, try_cast(issued_date AS DATE) AS issued, court,
                      filename AS source_file
               FROM read_parquet(?, filename=true)
               WHERE category = 'Criminal' AND instance_level = 'First-instance'""",
            [sources],
        )
        db.execute(
            """CREATE TEMP TABLE cohort AS
               SELECT * FROM eligible
               WHERE issued >= DATE '2018-01-01' AND issued < DATE '2027-01-01'
                 AND nullif(trim(doc_name), '') IS NOT NULL
               QUALIFY row_number() OVER (
                   PARTITION BY doc_name ORDER BY issued, court, source_file
               ) = 1"""
        )
        audit = db.sql(
            """SELECT count(*) AS classified_rows,
                      count(*) FILTER (WHERE issued IS NULL) AS missing_or_invalid_date,
                      count(*) FILTER (
                          WHERE year(issued) BETWEEN 2018 AND 2026
                      ) AS rows_in_range,
                      (SELECT count(*) FROM cohort) AS unique_judgments,
                      (SELECT count(*) FROM cohort WHERE
                       nullif(trim(court), '') IS NULL) AS missing_court
               FROM eligible"""
        )
        summary = dict(zip(audit.columns, audit.fetchall()[0], strict=True))
        summary["revision"] = REVISION if sources == URLS else None
        db.sql(
            """SELECT year(issued) AS issue_year, court, count(*) AS judgments
               FROM cohort GROUP BY ALL ORDER BY 1, 2"""
        ).write_csv(str(output / "court-counts.csv"))
        if all_documents:
            db.execute("CREATE TEMP VIEW selected AS SELECT * FROM cohort")
        elif per_year:
            db.execute(
                """CREATE TEMP TABLE selected AS
                   SELECT * FROM cohort QUALIFY row_number() OVER (
                       PARTITION BY year(issued) ORDER BY md5(doc_name), doc_name
                   ) <= ?""",
                [per_year],
            )
        if all_documents or per_year:
            sample_sources = [
                row[0]
                for row in db.sql(
                    "SELECT DISTINCT source_file FROM selected ORDER BY source_file"
                ).fetchall()
            ]
            target = output / ("documents.jsonl" if all_documents else "sample.jsonl")
            temporary = target.with_suffix(".jsonl.tmp")
            with temporary.open("w", encoding="utf-8") as handle:
                for source in sample_sources:
                    sample = db.execute(
                        """SELECT s.doc_name, cast(s.issued AS VARCHAR) AS issued_date,
                                  s.court, p.markdown
                           FROM selected AS s JOIN read_parquet(?, filename=true) AS p
                             ON s.doc_name = p.doc_name AND s.source_file = p.filename
                           WHERE p.category = 'Criminal' AND p.instance_level = 'First-instance'
                             AND try_cast(p.issued_date AS DATE) = s.issued
                             AND p.court IS NOT DISTINCT FROM s.court
                             AND nullif(trim(p.markdown), '') IS NOT NULL
                           QUALIFY row_number() OVER (
                               PARTITION BY s.doc_name ORDER BY p.markdown
                           ) = 1
                           ORDER BY s.issued, s.doc_name""",
                        [source],
                    )
                    columns = [column[0] for column in sample.description]
                    while batch := sample.fetchmany(1000):
                        for row in batch:
                            record = dict(zip(columns, row, strict=True))
                            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            temporary.replace(target)
    (output / "cohort-audit.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/sentencing"))
    parser.add_argument(
        "--source", action="append", help="Local Parquet file or URL. Repeat as needed."
    )
    export = parser.add_mutually_exclusive_group()
    export.add_argument("--sample-per-year", type=int, default=0)
    export.add_argument("--all-documents", action="store_true")
    args = parser.parse_args()
    if args.sample_per_year < 0:
        parser.error("--sample-per-year must be nonnegative")
    print(
        json.dumps(
            run(
                args.output,
                args.source or URLS,
                args.sample_per_year,
                all_documents=args.all_documents,
            )
        )
    )


if __name__ == "__main__":
    main()
