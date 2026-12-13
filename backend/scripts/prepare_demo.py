"""Runs before the server starts. With DEMO_MODE=true: load sample papers and rebuild the search index.

The free host wipes its disk on restart, but the chunks stay in Postgres, so we re-index from there.
"""

from sqlalchemy import select

from app.config import settings
from app.core.database import SessionLocal
from app.core.models import Chunk, Document
from app.services import embeddings
from app.services.llm.ollama import embed_texts
from scripts.seed_demo_data import seed


def reindex(db) -> None:
    if embeddings.get_collection().count():
        return
    rows = db.execute(select(Chunk, Document.user_id).join(Document, Chunk.document_id == Document.id)).all()
    for start in range(0, len(rows), 16):  # small batches to save memory
        batch = rows[start : start + 16]
        embeddings.add_chunks(
            ids=[str(c.id) for c, _ in batch],
            texts=[c.text for c, _ in batch],
            embeddings=embed_texts([c.text for c, _ in batch]),
            metadatas=[
                {"document_id": str(c.document_id), "user_id": str(u), "page_number": c.page_number, "chunk_id": str(c.id)}
                for c, u in batch
            ],
        )


if __name__ == "__main__":
    if settings.demo_mode:
        with SessionLocal() as db:
            reindex(db)
            seed(db)
