"""Scrape the help center, write Markdown, sync the delta to the vector store."""

import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from scraper import Article, fetch_articles
from vector_store import VectorStoreSync

log = logging.getLogger("main")


def main() -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("httpx", "httpx2", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("API_KEY")
    if not api_key:
        log.error("Set OPENAI_API_KEY (or API_KEY).")
        return 1

    limit = int(os.getenv("ARTICLE_LIMIT") or 0) or None
    output_dir = Path(os.getenv("OUTPUT_DIR", "articles"))
    store_name = os.getenv("VECTOR_STORE_NAME", "picabot-docs")

    articles = fetch_articles(limit)
    write_markdown(articles, output_dir)
    log.info("Scraped %d articles into %s/", len(articles), output_dir)

    # Only prune on a full scrape: a limited run must not delete the rest.
    syncer = VectorStoreSync(OpenAI(api_key=api_key), store_name)
    summary = syncer.sync(articles, prune=limit is None)

    log.info(
        "Sync done: added=%(added)d updated=%(updated)d skipped=%(skipped)d "
        "removed=%(removed)d failed=%(failed)d",
        summary,
    )
    log.info(
        "Embedded %(files_embedded)d files, ~%(chunks_embedded)d chunks", summary
    )
    (output_dir.parent / "last_run.json").write_text(json.dumps(summary, indent=2))
    return 1 if summary["failed"] else 0


def write_markdown(articles: list[Article], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for article in articles:
        (output_dir / article.filename).write_text(article.markdown, encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
