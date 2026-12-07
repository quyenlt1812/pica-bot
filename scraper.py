"""Fetch published articles from the Zendesk Help Center API."""

import hashlib
import re
from dataclasses import dataclass

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from cleaner import build_document

ARTICLES_URL = "https://support.optisigns.com/api/v2/help_center/en-us/articles.json"
PAGE_SIZE = 100
TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class Article:
    article_id: str
    filename: str
    url: str
    markdown: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.markdown.encode("utf-8")).hexdigest()


def fetch_articles(limit: int | None = None) -> list[Article]:
    session = _session_with_retries()
    articles: list[Article] = []
    url: str | None = f"{ARTICLES_URL}?per_page={PAGE_SIZE}"

    while url:
        response = session.get(url, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        page = response.json()
        for raw in page["articles"]:
            if raw.get("draft") or not raw.get("body"):
                continue
            articles.append(to_article(raw))
            if limit and len(articles) >= limit:
                return articles
        url = page.get("next_page")

    return articles


def to_article(raw: dict) -> Article:
    return Article(
        article_id=str(raw["id"]),
        filename=f"{slugify(raw['html_url'])}.md",
        url=raw["html_url"],
        markdown=build_document(raw["title"], raw["html_url"], raw["body"]),
    )


def slugify(html_url: str) -> str:
    """'.../articles/123-How-to-Do-X' -> '123-how-to-do-x'."""
    last_segment = html_url.rstrip("/").rsplit("/", 1)[-1].lower()
    return re.sub(r"[^a-z0-9]+", "-", last_segment).strip("-")


def _session_with_retries() -> requests.Session:
    retry = Retry(total=5, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session
