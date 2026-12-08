# pica-bot

Scrapes the help-center articles, converts them to clean Markdown, and keeps an
OpenAI vector store in sync once a day, uploading only what changed.

## Setup

```bash
cp .env.sample .env          # then set OPENAI_API_KEY
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

## Run locally

```bash
python main.py               # scrape -> articles/*.md -> upload delta
ARTICLE_LIMIT=30 python main.py   # quick run on 30 articles
pytest                       # unit tests
```

Docker (runs once, exits 0):

```bash
docker build -t pica-bot .
docker run --rm -e OPENAI_API_KEY=sk-... pica-bot   # API_KEY=... also works
```

## How it works

| File | Role |
|---|---|
| `scraper.py` | Pages through the public Zendesk Help Center API (399 articles today). |
| `cleaner.py` | HTML to Markdown. Keeps headings, code blocks, tables, images and relative links. Drops inline styles, scripts, and in-page table-of-contents lists; turns one-cell "note" tables into blockquotes and iframes into links. |
| `vector_store.py` | Diffs scraped articles against the vector store and uploads the delta. |
| `main.py` | Entry point; logs `added / updated / skipped / removed / failed` and file + chunk counts. |
| `scheduler/worker.js` | Cloudflare Worker cron that starts the daily GitHub Actions run. |

Each file is `<id>-<slug>.md` and starts with the title and an `Article URL:` line,
which is what the assistant cites.

**Delta detection.** Every uploaded file stores `article_id` and the SHA-256 of
its Markdown as vector-store file attributes. A run lists those attributes and
compares hashes: missing = added, different = updated (old file deleted, new one
uploaded), equal = skipped. The vector store is the only state, so the job needs
no database or disk. A content hash is used instead of `updated_at` because
Zendesk bumps that field on non-content changes.

**Chunking.** Static strategy, 4096 tokens max with 400 overlap. The median
article is about 1,260 tokens and 385 of 399 fit in a single chunk, so a
retrieved chunk is normally the whole article, with its steps in order and its
`Article URL:` line available for citation. The default 800-token chunks would
split most articles and leave later chunks without a URL. Chunk counts in the
log are computed locally with the same tokenizer and parameters.

**Assistant.** Set up in the OpenAI Chat Playground (Responses API) with the
system prompt from the brief and the File search tool attached to the
`picabot-docs` vector store.

## Daily job

GitHub Actions (`.github/workflows/daily-sync.yml`) builds the Docker image and
runs it. A Cloudflare Worker cron (`scheduler/`) dispatches the workflow every
day at 00:00 UTC (07:00 Vietnam), because GitHub's own `schedule` trigger never fired for this
repo. Each run's log, summary and `last-run` artifact (Markdown files +
`last_run.json`) are here:

- Job logs: <https://github.com/quyenlt1812/pica-bot/actions/workflows/daily-sync.yml>

The workflow needs the `OPENAI_API_KEY` repository secret. To redeploy the
scheduler (the token is a fine-grained GitHub token with Actions read/write on
this repo):

```bash
cd scheduler && npx wrangler deploy && npx wrangler secret put GITHUB_TOKEN
```

## Demo

What the video shows, and how to reproduce each step:

1. **Assistant answers with a cited URL.** Chat Playground, File search on
   `picabot-docs`, ask "How do I add a YouTube video?".
2. **One container, runs once, exits 0.**
   `docker run --rm -e API_KEY=sk-... pica-bot main.py; echo $?`
3. **Delta only.** A second run logs `skipped=399`. Delete one file from the
   vector store and run again: `added=1 skipped=398`.
4. **Daily job.** Open the job logs link above; each run has a log, a JSON
   summary and the `last-run` artifact.

## Screenshot

![Assistant answering "How do I add a YouTube video?" with cited article URLs](docs/assistant-answer.png)
