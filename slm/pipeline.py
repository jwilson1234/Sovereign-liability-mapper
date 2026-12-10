"""End-to-end rebuild: download, load, extract, evaluate. Run: python -m slm.pipeline"""

from __future__ import annotations

from slm import db
from slm.extract import tables
from slm.ingest import download, ids, pdfs


def main() -> None:
    db.init_schema()
    download.download_all()
    print("pages:", pdfs.load_pdfs())
    print("ids rows:", ids.load_api())
    print("extraction:", tables.run())
    from eval import run_all

    run_all.run()


if __name__ == "__main__":
    main()
