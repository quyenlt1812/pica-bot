from types import SimpleNamespace

from scraper import Article, slugify, to_article
from vector_store import (
    CHUNK_OVERLAP_TOKENS,
    MAX_CHUNK_TOKENS,
    RemoteFile,
    VectorStoreSync,
    estimate_chunks,
    plan_sync,
)


def article(article_id: str, text: str = "body") -> Article:
    return Article(article_id, f"{article_id}.md", f"https://s.example/{article_id}", text)


def test_slugify_and_stable_hash():
    raw = {
        "id": 42,
        "title": "Add YouTube",
        "html_url": "https://s.example/hc/en-us/articles/42-Add-YouTube-video-s",
        "body": "<p>Body</p>",
    }

    assert slugify(raw["html_url"]) == "42-add-youtube-video-s"
    assert to_article(raw).filename == "42-add-youtube-video-s.md"
    assert to_article(raw).sha256 == to_article(dict(raw)).sha256
    assert to_article(raw).sha256 != to_article({**raw, "body": "<p>New</p>"}).sha256


def test_plan_splits_added_updated_skipped_removed():
    same, changed, new = article("1"), article("2", "new text"), article("3")
    remote = {
        "1": RemoteFile("file-1", same.sha256),
        "2": RemoteFile("file-2", "old-hash"),
        "9": RemoteFile("file-9", "gone-upstream"),
    }

    plan = plan_sync([same, changed, new], remote, prune=True)

    assert (plan.added, plan.updated, plan.skipped) == ([new], [changed], [same])
    assert plan.removed == ["9"]
    assert plan_sync([same], remote, prune=False).removed == []


def test_estimate_chunks():
    stride = MAX_CHUNK_TOKENS - CHUNK_OVERLAP_TOKENS

    assert estimate_chunks(10) == 1
    assert estimate_chunks(MAX_CHUNK_TOKENS) == 1
    assert estimate_chunks(MAX_CHUNK_TOKENS + 1) == 2
    assert estimate_chunks(MAX_CHUNK_TOKENS + stride + 1) == 3


class FakeClient:
    """Records calls; mimics the slice of the OpenAI SDK the syncer uses."""

    def __init__(self, remote_files):
        self.uploaded, self.deleted = [], []
        store = SimpleNamespace(id="vs_1", name="docs")
        self.vector_stores = SimpleNamespace(
            list=lambda limit: [store],
            files=SimpleNamespace(
                list=lambda store_id, limit: remote_files,
                upload_and_poll=self._upload,
                delete=lambda file_id, vector_store_id: self.deleted.append(file_id),
            ),
        )
        self.files = SimpleNamespace(delete=lambda file_id: None)

    def _upload(self, vector_store_id, file, attributes, chunking_strategy):
        self.uploaded.append(attributes["article_id"])
        return SimpleNamespace(status="completed", last_error=None)


def test_sync_uploads_only_the_delta():
    same, changed, new = article("1"), article("2", "new text"), article("3")
    client = FakeClient(
        [
            SimpleNamespace(id="file-1", attributes={"article_id": "1", "sha256": same.sha256}),
            SimpleNamespace(id="file-2", attributes={"article_id": "2", "sha256": "old"}),
        ]
    )

    summary = VectorStoreSync(client, "docs").sync([same, changed, new], prune=True)

    assert sorted(client.uploaded) == ["2", "3"]
    assert client.deleted == ["file-2"]
    assert summary == {
        "added": 1, "updated": 1, "skipped": 1, "removed": 0,
        "failed": 0, "files_embedded": 2, "chunks_embedded": 2,
    }
