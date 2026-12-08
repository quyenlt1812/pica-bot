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

Each requirement from the brief, with evidence.

**1. Scrape to clean Markdown.** Every article becomes `articles/<id>-<slug>.md`,
starting with its title and an `Article URL:` line:

```text
# How to Use YouTube with OptiSigns

Article URL: https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns
```

**2. Docker runs once and exits 0.** Output of
`docker run --rm -e API_KEY=sk-... pica-bot main.py; echo $?`:

```text
INFO Scraped 399 articles into articles/
INFO Using vector store picabot-docs (vs_6b163a7cb7508191aabc2c28464fcaef)
INFO Sync done: added=0 updated=0 skipped=399 removed=0 failed=0
INFO Embedded 0 files, ~0 chunks
0
```

**3. Upload to the vector store, delta only.** The run above skipped all 399
articles because their hashes already matched. The files in the store:

![Vector store picabot-docs with the uploaded article files](docs/vector-store.png)

**4. Daily job with logs.** A GitHub Actions run with its JSON summary and the
`last-run` artifact:

![GitHub Actions run of daily-sync showing the sync summary and artifact](docs/daily-job.png)

**5. Assistant answers with cited URLs.** The system prompt from the brief,
File search on `picabot-docs`, and the answer ending with its `Article URL:`:

![Assistant answering "How do I add a YouTube video?" with cited article URLs](docs/assistant-answer.png)
