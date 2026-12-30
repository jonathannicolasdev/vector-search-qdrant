"""Search notes and files by meaning, and answer questions from them (RAG)."""
import json
import os
import time
from contextlib import asynccontextmanager, closing
from pathlib import Path
from uuid import UUID, uuid4

import numpy as np
from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastembed import TextEmbedding
from pydantic import BaseModel, ConfigDict, Field
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, FieldCondition, Filter, FilterSelector, IsEmptyCondition, MatchValue,
    PayloadField, PayloadSchemaType, PointStruct, VectorParams,
)

from app.answer import AIUnavailable, write_answer
from app.reader import UnreadableFile, read_file, sentences

COLLECTION = os.getenv("COLLECTION", "notes")  # separate from the notebook's "docs" collection
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
FILE_TOPIC = "files"
MAX_FILE_MB = 10
MAX_PASSAGES = 3000
SOURCES = 6  # passages given to the AI for each question
SAMPLES = [
    ("Dogs are loyal and friendly domestic animals.", "animals"),
    ("Cats are independent and curious creatures.", "animals"),
    ("The Milky Way galaxy contains over 200 billion stars.", "space"),
]

client = QdrantClient(url=os.getenv("QDRANT_URL", "http://localhost:6333"))
embedder = TextEmbedding(MODEL)


def embed(text: str) -> list[float]:
    return next(iter(embedder.embed([text]))).tolist()


def equals(key: str, value: str) -> FieldCondition:
    return FieldCondition(key=key, match=MatchValue(value=value))


def save_note(text: str, topic: str) -> dict:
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
    is_new = not client.collection_exists(COLLECTION)
    if is_new:
        client.create_collection(
            COLLECTION,
            vectors_config=VectorParams(size=len(embed("size")), distance=Distance.COSINE),
        )
    # Indexes make filtering and listing fast. Creating one again does no harm.
    for key in ("topic", "file"):
        client.create_payload_index(COLLECTION, key, PayloadSchemaType.KEYWORD, wait=True)
    if is_new:
        for text, topic in SAMPLES:
            save_note(text, topic)
    yield


app = FastAPI(title="Search notes and files by meaning", lifespan=lifespan)


class NewNote(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=1000)
    topic: str = Field(default="general", min_length=1, max_length=40)


@app.get("/api/topics")
def list_topics() -> list[str]:
    return sorted(hit.value for hit in client.facet(COLLECTION, key="topic", limit=100, exact=True).hits)


@app.get("/api/notes")
def list_notes(topic: str | None = None) -> list[dict]:
    must = [IsEmptyCondition(is_empty=PayloadField(key="file"))]
    if topic:
        must.append(equals("topic", topic))
    points, _ = client.scroll(COLLECTION, scroll_filter=Filter(must=must), limit=1000)
    points.sort(key=lambda p: p.payload["created"], reverse=True)
    return [{"id": p.id, "text": p.payload["text"], "topic": p.payload["topic"]} for p in points]


@app.post("/api/notes", status_code=201)
def add_note(note: NewNote) -> dict:
    return save_note(note.text, note.topic.lower())


@app.delete("/api/notes/{note_id}", status_code=204)
def delete_note(note_id: UUID) -> None:
    client.delete(COLLECTION, points_selector=[str(note_id)], wait=True)


@app.get("/api/files")
def list_files() -> list[dict]:
    hits = client.facet(COLLECTION, key="file", limit=1000, exact=True).hits
    return sorted(({"name": h.value, "passages": h.count} for h in hits), key=lambda f: f["name"].lower())


@app.post("/api/files", status_code=201)
def add_file(file: UploadFile) -> dict:
    name = Path((file.filename or "").replace("\\", "/")).name[:200]
    data = file.file.read(MAX_FILE_MB * 1024 * 1024 + 1)
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(413, f"Choose a file smaller than {MAX_FILE_MB} MB.")
    try:
        found = read_file(name, data)
    except UnreadableFile as error:
        raise HTTPException(422, str(error))
    if len(found) > MAX_PASSAGES:
        raise HTTPException(413, "This file has too much text. Split it into smaller files.")

    upload, created = str(uuid4()), time.time()
    vectors = embedder.embed([text for _, text in found])
    points = [
        PointStruct(id=str(uuid4()), vector=vector.tolist(), payload={
            "text": text, "topic": FILE_TOPIC, "created": created,
            "file": name, "page": page, "upload": upload,
        })
        for (page, text), vector in zip(found, vectors)
    ]
    for start in range(0, len(points), 200):
        client.upsert(COLLECTION, points=points[start:start + 200], wait=True)
    # Uploading a file again replaces the earlier version.
    client.delete(COLLECTION, wait=True, points_selector=FilterSelector(filter=Filter(
        must=[equals("file", name)], must_not=[equals("upload", upload)],
    )))
    return {"name": name, "passages": len(points)}


@app.delete("/api/files", status_code=204)
def delete_file(name: str) -> None:
    client.delete(
        COLLECTION, wait=True,
        points_selector=FilterSelector(filter=Filter(must=[equals("file", name)])),
    )


def closest_sentence(text: str, query: list[float]) -> str:
    """The sentence in a passage that best matches the search."""
    options = sentences(text)
    if len(options) < 2:
        return text
    scores = [float(np.dot(vector, query)) for vector in embedder.embed(options)]
    return options[scores.index(max(scores))]


def find(q: str, topic: str | None, min_score: float, limit: int) -> list[dict]:
    query = embed(q)
    points = client.query_points(
        COLLECTION,
        query=query,
        query_filter=Filter(must=[equals("topic", topic)]) if topic else None,
        score_threshold=min_score,
        limit=limit,
    ).points
    results = [
        {"id": p.id, "score": p.score, **{k: p.payload.get(k) for k in ("text", "topic", "file", "page")}}
        for p in points
    ]
    if results:
        results[0]["highlight"] = closest_sentence(results[0]["text"], query)
    return results


@app.get("/api/search")
def search(
    q: str = Query(min_length=1, max_length=1000),
    topic: str | None = None,
    min_score: float = Query(default=0.3, ge=0, le=1),
) -> list[dict]:
    return find(q, topic, min_score, limit=10)


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    q: str = Field(min_length=1, max_length=1000)
    topic: str | None = None
    min_score: float = Field(default=0.3, ge=0, le=1)


class AnswerStream(StreamingResponse):
    """Closes the events when the visitor leaves or presses Stop, so the AI stops too."""

    def __init__(self, events):
        super().__init__(events, media_type="application/x-ndjson")
        self.events = events

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            await run_in_threadpool(self.events.close)


@app.post("/api/ask")
def ask(question: Question) -> AnswerStream:
    """RAG: find the closest passages, then have the AI answer from them.

    Sends one JSON object per line: the sources first, then the answer in pieces.
    """
    sources = find(question.q, question.topic, question.min_score, limit=SOURCES)

    def events():
        yield json.dumps({"sources": sources}) + "\n"
        if sources:  # with nothing to go on, the AI isn't asked at all
            try:
                with closing(write_answer(question.q, sources)) as answer:
                    for text in answer:
                        yield json.dumps({"text": text}) + "\n"
            except AIUnavailable as error:
                yield json.dumps({"error": str(error)}) + "\n"
                return
        yield json.dumps({"done": True}) + "\n"

    return AnswerStream(events())


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
