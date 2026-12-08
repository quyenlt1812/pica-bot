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
python main.py                    # scrape -> articles/*.md -> upload delta
ARTICLE_LIMIT=30 python main.py   # quick run on 30 articles
pytest                            # unit tests
```

Docker (runs once, exits 0):

```bash
docker build -t pica-bot .
docker run --rm -e API_KEY=sk-... pica-bot main.py
```

Each run logs `added / updated / skipped / removed / failed` and how many files
and chunks were embedded. Chunking is static, 4096 tokens with 400 overlap, so
almost every article stays in one chunk together with its `Article URL:` line.

## Daily job logs

GitHub Actions builds the image and runs it every day at 00:00 UTC, started by
a Cloudflare Worker cron (`scheduler/`). Logs, run summaries and artifacts:

<https://github.com/quyenlt1812/pica-bot/actions/workflows/daily-sync.yml>

## Screenshot

![Assistant answering "How do I add a YouTube video?" with cited article URLs](docs/assistant-answer.png)

Design decisions and evidence for each requirement: [docs/DESIGN.md](docs/DESIGN.md).
