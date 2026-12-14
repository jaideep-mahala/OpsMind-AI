import argparse
import mimetypes
from pathlib import Path

from opsmind_ai.ingestion.parsers import is_supported

from app.db.session import SessionLocal
from app.services import ai, documents, ingestion
from app.services.storage import object_store

ROOT = Path(__file__).resolve().parents[1] / "data" / "samples"
FOLDER_TYPES = {
    "runbooks": "runbook", "incident_reports": "incident_report",
    "architecture": "architecture_doc", "logs": "log", "configs": "code", "code": "code",
}


def corpus_files(include_big: bool = False):
    for folder, doc_type in FOLDER_TYPES.items():
        for path in sorted((ROOT / folder).glob("*")):
            if path.is_file() and (include_big or "big" not in path.name) and is_supported(path.name):
                yield path, doc_type


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--org", required=True, help="tenant id, e.g. eval-auto")
    parser.add_argument("--strategy", default="auto")
    parser.add_argument("--include-big", action="store_true")
    args = parser.parse_args()

    object_store.ensure_bucket()
    embedder, sparse, vstore = ai.get_embedder(), ai.get_sparse_encoder(), ai.get_vector_store()
    with SessionLocal() as db:
        for path, doc_type in corpus_files(args.include_big):
            doc, _ = documents.upload_document(
                db, object_store, org_id=args.org, filename=path.name,
                content_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                data=path.read_bytes(), doc_type=doc_type,
            )
            doc = ingestion.run_ingestion(db, object_store, embedder, sparse, vstore,
                                          args.org, doc.id, args.strategy)
            print(f"{path.name:34} {doc.status:8} {doc.chunk_strategy or '-':16} "
                  f"chunks={doc.chunk_count} {doc.error or ''}")


if __name__ == "__main__":
    main()
