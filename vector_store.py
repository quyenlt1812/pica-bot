"""Sync articles into an OpenAI vector store, uploading only what changed.

The vector store is the only state: every file carries its article id and
content hash as attributes, so the job needs no database or local disk.
"""

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import tiktoken
from openai import OpenAI

from scraper import Article

log = logging.getLogger(__name__)

# Most articles fit in one chunk, so the chunk keeps its "Article URL:" line.
MAX_CHUNK_TOKENS = 4096
CHUNK_OVERLAP_TOKENS = 400
CHUNKING_STRATEGY = {
    "type": "static",
    "static": {
        "max_chunk_size_tokens": MAX_CHUNK_TOKENS,
        "chunk_overlap_tokens": CHUNK_OVERLAP_TOKENS,
    },
}
UPLOAD_WORKERS = 8


@dataclass(frozen=True)
class RemoteFile:
    file_id: str
    sha256: str


@dataclass
class SyncPlan:
    added: list[Article] = field(default_factory=list)
    updated: list[Article] = field(default_factory=list)
    skipped: list[Article] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)  # article ids gone upstream


def plan_sync(
    articles: list[Article], remote: dict[str, RemoteFile], prune: bool
) -> SyncPlan:
    plan = SyncPlan()
    for article in articles:
        existing = remote.get(article.article_id)
        if existing is None:
            plan.added.append(article)
        elif existing.sha256 != article.sha256:
            plan.updated.append(article)
        else:
            plan.skipped.append(article)
    if prune:
        scraped_ids = {article.article_id for article in articles}
        plan.removed = [aid for aid in remote if aid not in scraped_ids]
    return plan


def estimate_chunks(token_count: int) -> int:
    """Chunks a static strategy produces for a document of this many tokens."""
    if token_count <= MAX_CHUNK_TOKENS:
        return 1
    stride = MAX_CHUNK_TOKENS - CHUNK_OVERLAP_TOKENS
    return math.ceil((token_count - CHUNK_OVERLAP_TOKENS) / stride)


class VectorStoreSync:
    def __init__(self, client: OpenAI, store_name: str):
        self.client = client
        self.store_id = self._find_or_create_store(store_name)
        self._encoding = tiktoken.get_encoding("cl100k_base")

    def sync(self, articles: list[Article], prune: bool) -> dict[str, int]:
        remote = self._list_remote_files()
        plan = plan_sync(articles, remote, prune)

        stale_ids = [a.article_id for a in plan.updated] + plan.removed
        for article_id in stale_ids:
            self._delete(remote[article_id].file_id)

        to_upload = plan.added + plan.updated
        with ThreadPoolExecutor(max_workers=UPLOAD_WORKERS) as pool:
            statuses = list(pool.map(self._upload, to_upload))
        failed = sum(status != "completed" for status in statuses)

        chunks = sum(
            estimate_chunks(len(self._encoding.encode(a.markdown))) for a in to_upload
        )
        return {
            "added": len(plan.added),
            "updated": len(plan.updated),
            "skipped": len(plan.skipped),
            "removed": len(plan.removed),
            "failed": failed,
            "files_embedded": len(to_upload) - failed,
            "chunks_embedded": chunks,
        }

    def _find_or_create_store(self, name: str) -> str:
        for store in self.client.vector_stores.list(limit=100):
            if store.name == name:
                log.info("Using vector store %s (%s)", name, store.id)
                return store.id
        store = self.client.vector_stores.create(name=name)
        log.info("Created vector store %s (%s)", name, store.id)
        return store.id

    def _list_remote_files(self) -> dict[str, RemoteFile]:
        remote: dict[str, RemoteFile] = {}
        for item in self.client.vector_stores.files.list(self.store_id, limit=100):
            attributes = item.attributes or {}
            if "article_id" in attributes:
                remote[str(attributes["article_id"])] = RemoteFile(
                    file_id=item.id, sha256=str(attributes.get("sha256", ""))
                )
        return remote

    def _upload(self, article: Article) -> str:
        result = self.client.vector_stores.files.upload_and_poll(
            vector_store_id=self.store_id,
            file=(article.filename, article.markdown.encode("utf-8")),
            attributes={
                "article_id": article.article_id,
                "sha256": article.sha256,
                "url": article.url,
            },
            chunking_strategy=CHUNKING_STRATEGY,
        )
        if result.status != "completed":
            log.error("Upload failed for %s: %s", article.filename, result.last_error)
        return result.status

    def _delete(self, file_id: str) -> None:
        self.client.vector_stores.files.delete(file_id, vector_store_id=self.store_id)
        self.client.files.delete(file_id)
