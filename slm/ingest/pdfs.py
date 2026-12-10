"""Load registered PDFs into documents and pages. French text is kept as is."""

from __future__ import annotations

import hashlib

import pdfplumber

from slm import db
from slm.config import RAW
from slm.ingest.sources import DOCS


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_pdfs() -> int:
    n = 0
    for d in DOCS:
        p = RAW / d.path
        if not p.exists():
            print(f"UNAVAILABLE {d.doc_id}: {p}")
            continue
        db.insert_rows(
            "documents",
            [
                "doc_id",
                "source",
                "country",
                "title",
                "url",
                "published",
                "path",
                "sha256",
                "license",
            ],
            [
                (
                    d.doc_id,
                    d.source,
                    d.country,
                    d.title,
                    d.url,
                    d.published,
                    d.path,
                    sha256(p),
                    d.license,
                )
            ],
        )
        with pdfplumber.open(p) as pdf:
            rows = [
                (d.doc_id, i + 1, page.extract_text() or "") for i, page in enumerate(pdf.pages)
            ]
        n += db.insert_rows("pages", ["doc_id", "page_no", "text"], rows)
    return n


if __name__ == "__main__":
    print("pages loaded:", load_pdfs())
