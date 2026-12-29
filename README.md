# 🔎 Search Notes and Files by Meaning

A small web app that searches your notes, PDFs and text files by **meaning** instead of keywords. Ask "What animals make good pets?" and it finds the note about dogs, even though it never says "pets".

It runs entirely on your own computer with one command. No API keys.

<p align="center">
  <img src="screenshots/search.png" alt="Searching notes for What animals make good pets, with the closest note highlighted and a match score beside each result" width="100%">
</p>

## ✨ See it in action

### Search inside your files

Drop in a PDF, text or Markdown file, then ask a question. The app finds the closest passage and highlights the sentence that fits best. For PDFs, it also shows the page.

<img src="screenshots/file-search.png" alt="A question about museums, with the best sentence from an uploaded guide highlighted" width="100%">

### Keep notes and files together

Everything you add is searchable right away.

<img src="screenshots/library.png" alt="The app showing saved notes, an uploaded file and the form for adding a note" width="100%">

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

- Search notes and files by meaning
- Upload PDF, `.txt` and `.md` files, up to 10 MB each
- See the best sentence highlighted, and how strong each match is
- Add and delete notes, and remove files
- Limit a search to one topic, or to files only
- Hide weak matches with the minimum match slider

Notes and files are saved between restarts. Uploading a file with the same name replaces the earlier one.

| To | Run |
|---|---|
| Stop the app and keep your data | `docker compose down` |
| Stop the app and **delete** your data | `docker compose down -v` |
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
- Scanned PDFs are pictures of text, so they can't be searched.
- "Strong", "good" and "weak" are rough guides. The number beside each one is the exact score.
- There are no user accounts. The app is only reachable from your own computer, so don't put it online as it is.

## Built with

[Qdrant](https://qdrant.tech/) · [FastAPI](https://fastapi.tiangolo.com/) · [FastEmbed](https://qdrant.github.io/fastembed/) · [Docker](https://www.docker.com/)
