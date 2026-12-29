# 🔎 Search Notes by Meaning

A small web app that finds notes by **meaning** instead of keywords. Ask "What animals make good pets?" and it finds the note about dogs, even though it never says "pets".

It runs entirely on your own computer with one command. No API keys.

<p align="center">
  <img src="screenshots/search.png" alt="Searching notes for What animals make good pets, with the closest note highlighted and a match score beside each result" width="100%">
</p>

## ✨ See it in action

### Limit a search to one topic

Ask in your own words, then choose a topic. Only notes from that topic are searched.

<img src="screenshots/topic.png" alt="Searching for a quick dinner within the recipes topic" width="100%">

### Add a note, and it's searchable right away

Each new note is turned into 384 numbers that capture its meaning, then saved in Qdrant.

<img src="screenshots/add-note.png" alt="A new travel note has been added and appears at the top of the list" width="100%">

### It fits on a phone-sized screen

<p align="center">
  <img src="screenshots/phone.png" alt="The same search in a narrow, phone-sized window" width="320">
</p>

## 🧩 How it works

```mermaid
flowchart LR
    U["🌐 Your browser"] --> A["⚡ App<br/>FastAPI"]
    A --> M["🤖 Embedding model<br/>all-MiniLM-L6-v2"]
    A <--> Q[("🗄️ Qdrant<br/>vector database")]
    subgraph Docker
        A
        M
        Q
    end
    style A fill:#1746c7,color:#fff,stroke:#1746c7
    style Q fill:#c2185b,color:#fff,stroke:#c2185b
```

## 🚀 Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/jonathannicolasdev/vector-search-qdrant.git
cd vector-search-qdrant
docker compose up -d --build
```

Open <http://localhost:8000>. The first build takes a few minutes.

## What you can do

- Search notes by meaning, with a match score for each result
- Add and delete notes
- Limit a search to one topic
- Hide weak matches with the minimum match slider

Notes are saved between restarts.

| To | Run |
|---|---|
| Stop the app and keep your notes | `docker compose down` |
| Stop the app and **delete** your notes | `docker compose down -v` |
| See what the app is doing | `docker compose logs -f app` |

You can also browse the raw data at <http://localhost:6333/dashboard> and try the API at <http://localhost:8000/docs>.

## 📓 Learn how it works

[The notebook](embeddings_and_vectordb.ipynb) builds the same idea step by step. To run it, start the app first, then:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Open the folder in Cursor or VS Code and choose `.venv` as the notebook's kernel.

## Good to know

- The model is trained mainly on English.
- It matches topics well but often misses "not", so "dogs are friendly" and "dogs are not friendly" score alike.
- There are no user accounts. The app is only reachable from your own computer, so don't put it online as it is.

## Built with

[Qdrant](https://qdrant.tech/) · [FastAPI](https://fastapi.tiangolo.com/) · [FastEmbed](https://qdrant.github.io/fastembed/) · [Docker](https://www.docker.com/)
