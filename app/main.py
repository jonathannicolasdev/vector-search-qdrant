"""Search notes by meaning. The same steps as the notebook, as a web app."""
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, Query
from fastapi.staticfiles import StaticFiles
from fastembed import TextEmbedding
from pydantic import BaseModel, ConfigDict, Field
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, FieldCondition, Filter, MatchValue, PayloadSchemaType, PointStruct, VectorParams,
)

COLLECTION = os.getenv("COLLECTION", "notes")  # separate from the notebook's "docs" collection
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
SAMPLES = [
    ("Dogs are loyal and friendly domestic animals.", "animals"),
    ("Cats are independent and curious creatures.", "animals"),
    ("The Milky Way galaxy contains over 200 billion stars.", "space"),
]

client = QdrantClient(url=os.getenv("QDRANT_URL", "http://localhost:6333"))
embedder = TextEmbedding(MODEL)


def embed(text: str) -> list[float]:
    return next(iter(embedder.embed([text]))).tolist()


def save(text: str, topic: str) -> dict:
    note = {"id": str(uuid4()), "text": text, "topic": topic}
    client.upsert(
        COLLECTION,
        points=[PointStruct(
            id=note["id"],
            vector=embed(text),
            payload={"text": text, "topic": topic, "created": time.time()},
        )],
        wait=True,
    )
    return note


def wait_for_qdrant(attempts: int = 30) -> None:
    for attempt in range(attempts):
        try:
            client.get_collections()
            return
        except Exception:
            if attempt == attempts - 1:
                raise
            time.sleep(1)


@asynccontextmanager
async def lifespan(_: FastAPI):
    wait_for_qdrant()
    if not client.collection_exists(COLLECTION):
        client.create_collection(
            COLLECTION,
            vectors_config=VectorParams(size=len(embed("size")), distance=Distance.COSINE),
        )
        client.create_payload_index(COLLECTION, "topic", PayloadSchemaType.KEYWORD)
        for text, topic in SAMPLES:
            save(text, topic)
    yield


app = FastAPI(title="Search notes by meaning", lifespan=lifespan)


class NewNote(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=1000)
    topic: str = Field(default="general", min_length=1, max_length=40)


def topic_filter(topic: str | None) -> Filter | None:
    if not topic:
        return None
    return Filter(must=[FieldCondition(key="topic", match=MatchValue(value=topic))])


@app.get("/api/topics")
def list_topics() -> list[str]:
    return sorted(hit.value for hit in client.facet(COLLECTION, key="topic", limit=100, exact=True).hits)


@app.get("/api/notes")
def list_notes(topic: str | None = None) -> list[dict]:
    points, _ = client.scroll(COLLECTION, scroll_filter=topic_filter(topic), limit=1000)
    points.sort(key=lambda p: p.payload["created"], reverse=True)
    return [{"id": p.id, "text": p.payload["text"], "topic": p.payload["topic"]} for p in points]


@app.post("/api/notes", status_code=201)
def add_note(note: NewNote) -> dict:
    return save(note.text, note.topic.lower())


@app.delete("/api/notes/{note_id}", status_code=204)
def delete_note(note_id: UUID) -> None:
    client.delete(COLLECTION, points_selector=[str(note_id)], wait=True)


@app.get("/api/search")
def search(
    q: str = Query(min_length=1, max_length=1000),
    topic: str | None = None,
    min_score: float = Query(default=0.3, ge=0, le=1),
) -> list[dict]:
    results = client.query_points(
        COLLECTION,
        query=embed(q),
        query_filter=topic_filter(topic),
        score_threshold=min_score,
        limit=10,
    )
    return [
        {"id": p.id, "text": p.payload["text"], "topic": p.payload["topic"], "score": p.score}
        for p in results.points
    ]


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
