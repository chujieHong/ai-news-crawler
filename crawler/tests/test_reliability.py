"""Offline regression tests. No real DB, credentials, notifications or network."""

import os
import sqlite3
import tempfile
import threading
import unittest
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

_runtime = tempfile.TemporaryDirectory(prefix="crawler-tests-")
os.environ["CRAWLER_DATA_DIR"] = _runtime.name
os.environ["CRAWLER_SKIP_DOTENV"] = "1"
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["VOLCENGINE_API_KEY"] = ""

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi.testclient import TestClient
from crawler.aggregator.summarizer import Summarizer
from crawler.config import Config, atomic_json
from crawler.fetcher.network_policy import PublicNetworkBackend, safe_get, validate_url
from crawler.filter.deduplicator import Deduplicator
from crawler.scheduler.manager import SchedulerManager
from crawler.scheduler.pipeline import CrawlPipeline
from crawler.storage.database import initialize_db, CREATE_TABLES
from crawler.storage.models import Article, CrawlSource, SourceType
from crawler.storage.repository import ArticleRepository, CrawlRunsRepository


def article(number=1, **kwargs):
    return Article(
        source="demo",
        url=f"https://example.com/{number}",
        title=f"AI 内容 {number}",
        content_text="完整来源文字。" * 30,
        **kwargs,
    )


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        initialize_db(self.conn)
        self.repo = ArticleRepository(self.conn)

    def tearDown(self):
        self.conn.close()

    def accepted(self, number=1):
        item = article(number)
        item.id = self.repo.save(item)
        item.summary_status = "ready"
        item.summary = "一个真实、完整而且可供验证的内容摘要。"
        self.repo.finish_processing(item)
        return item

    def test_legacy_migration_is_idempotent_and_preserves_records(self):
        old = sqlite3.connect(":memory:")
        old.row_factory = sqlite3.Row
        old.executescript(CREATE_TABLES)
        old.execute(
            "INSERT INTO articles(source,url,title,content_text,summary) VALUES ('old','https://example.com/old','旧内容','标签: a,b,c','请提供完整正文才能总结')"
        )
        initialize_db(old)
        initialize_db(old)
        row = old.execute("SELECT * FROM articles").fetchone()
        self.assertEqual(row["summary_status"], "invalid")
        self.assertEqual(row["processing_state"], "accepted")
        self.assertEqual(old.execute("SELECT COUNT(*) FROM articles").fetchone()[0], 1)
        old.close()

    def test_duplicate_preserves_first_seen_and_read_preferences(self):
        item = self.accepted()
        self.repo.set_preferences(item.id, {"is_saved": True})
        self.conn.execute("UPDATE articles SET fetched_at='2020-01-01 00:00:00'")
        self.conn.commit()
        self.assertEqual(self.repo.save(article()), item.id)
        row = self.conn.execute("SELECT * FROM articles").fetchone()
        self.assertEqual(row["fetched_at"], "2020-01-01 00:00:00")
        self.assertEqual(row["is_saved"], 1)
        self.assertTrue(row["fingerprint"])

    def test_url_restored_even_if_fingerprint_empty(self):
        item = self.accepted()
        self.conn.execute("UPDATE articles SET fingerprint=''")
        self.conn.commit()
        urls, fps = self.repo.get_all_urls_and_fingerprints()
        dedup = Deduplicator()
        dedup.load_existing(urls, fps)
        self.assertTrue(dedup.is_duplicate(item))

    def test_digest_linked_deletion_and_fts(self):
        item = self.accepted()
        self.conn.execute("INSERT INTO digests(id,title) VALUES (1,'日报')")
        self.conn.execute("INSERT INTO digest_articles VALUES (1,?)", (item.id,))
        self.conn.commit()
        self.assertTrue(self.repo.delete_by_id(item.id))
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM digest_articles").fetchone()[0], 0
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM digests").fetchone()[0], 1
        )
        self.assertEqual(self.repo.search_paginated("AI")[1], 0)

    def test_deletion_rolls_back_associations_on_failure(self):
        item = self.accepted()
        self.conn.execute("INSERT INTO digests(id) VALUES (1)")
        self.conn.execute("INSERT INTO digest_articles VALUES (1,?)", (item.id,))
        self.conn.executescript(
            "CREATE TRIGGER block_delete BEFORE DELETE ON articles BEGIN SELECT RAISE(ABORT,'blocked'); END;"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.delete_by_id(item.id)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM digest_articles").fetchone()[0], 1
        )

    def test_search_combines_source_topic_and_reading_view(self):
        first = self.accepted(1)
        second = self.accepted(2)
        self.repo.set_preferences(first.id, {"is_saved": True})
        self.repo.set_preferences(second.id, {"feedback": "not_interested"})
        self.assertEqual(
            self.repo.search_paginated("AI", source="demo", topic="内容", view="saved")[
                1
            ],
            1,
        )
        self.assertEqual(
            self.repo.search_paginated("AI", source="other", view="saved")[1], 0
        )
        self.assertEqual(self.repo.list_articles()[1], 1)
        self.assertEqual(self.repo.list_articles(view="hidden")[1], 1)
        self.assertEqual(
            self.repo.search_paginated("内容", source="demo", topic="不存在")[1], 0
        )

    def pipeline(self, items, cap=1):
        pipeline = CrawlPipeline.__new__(CrawlPipeline)
        pipeline._source_locks = defaultdict(threading.Lock)
        pipeline._context = threading.local()
        pipeline.config = Config()
        pipeline.config.filter.max_articles_per_run = cap
        pipeline.article_repo = self.repo
        pipeline.runs_repo = CrawlRunsRepository(self.conn)
        pipeline.fetchers = {SourceType.RSS: Mock(fetch=Mock(return_value=items))}
        pipeline.dedup = Deduplicator(method="url")
        pipeline.llm = Mock(is_available=Mock(return_value=False))
        pipeline.summarizer = Summarizer(pipeline.llm)
        pipeline.notifiers = []
        pipeline._make_tag_budget = lambda source: None
        pipeline._is_acceptable = lambda *args: True
        pipeline._filter_by_stats = lambda *args: True
        pipeline._expand_related = lambda source, fetcher, items, budget: items
        return pipeline

    def test_processing_cap_leaves_persistent_backlog(self):
        pipeline = self.pipeline([article(n) for n in range(3)])
        source = CrawlSource(name="demo", type="rss", url="https://example.com/feed")
        for _ in range(3):
            self.assertEqual(pipeline.run_source(source), 1)
        self.assertEqual(self.repo.list_articles()[1], 3)
        self.assertEqual(pipeline.run_source(source), 0)
        self.assertEqual(
            self.conn.execute(
                "SELECT status FROM crawl_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()[0],
            "success",
        )

    def test_llm_failure_can_retry_without_restart(self):
        pipeline = self.pipeline([article()])
        pipeline.llm.is_available.return_value = True
        pipeline.llm_filter = Mock(
            score=Mock(side_effect=[RuntimeError("LLM timeout"), 0.9])
        )
        source = CrawlSource(name="demo", type="rss", url="https://example.com/feed")
        self.assertEqual(pipeline.run_source(source), 0)
        self.assertEqual(self.repo.get_by_url(article().url).processing_state, "failed")
        self.assertEqual(self.repo.list_articles(view="processing")[1], 1)
        self.conn.execute("UPDATE articles SET retry_at=datetime('now','-1 minute')")
        self.conn.commit()
        pipeline.summarizer = Summarizer(Mock(is_available=Mock(return_value=False)))
        self.assertEqual(pipeline.run_source(source), 1)
        self.assertEqual(self.repo.list_articles()[1], 1)

    def test_storage_failure_does_not_mark_seen(self):
        pipeline = self.pipeline([article()])
        source = CrawlSource(name="demo", type="rss", url="https://example.com/feed")
        with patch.object(
            self.repo, "save", side_effect=sqlite3.OperationalError("db locked")
        ):
            self.assertEqual(pipeline.run_source(source), 0)
        self.assertFalse(pipeline.dedup.is_duplicate(article()))
        self.assertEqual(pipeline.run_source(source), 1)

    def test_api_preferences_auth_and_combined_filters(self):
        from crawler.api.server import app, get_repo

        item = self.accepted()
        app.dependency_overrides[get_repo] = lambda: self.repo
        try:
            with patch.dict(os.environ, {"API_TOKEN": "test-only-token"}):
                client = TestClient(app)
                self.assertEqual(client.get("/api/v1/articles").status_code, 401)
                client.headers["Authorization"] = "Bearer test-only-token"
                response = client.put(
                    f"/api/v1/articles/{item.id}/preferences", json={"is_saved": True}
                )
                self.assertTrue(response.json()["is_saved"])
                self.assertEqual(
                    client.get(
                        "/api/v1/articles/search",
                        params={
                            "q": "AI",
                            "view": "saved",
                            "source": "demo",
                            "topic": "内容",
                        },
                    ).json()["total"],
                    1,
                )
                self.assertEqual(
                    client.put(
                        f"/api/v1/articles/{item.id}/preferences",
                        json={"is_saved": "no"},
                    ).status_code,
                    422,
                )
                self.assertEqual(
                    client.post(f"/api/v1/articles/{item.id}/retry").status_code, 200
                )
                self.assertEqual(
                    self.repo.get_by_id(item.id).processing_state, "pending"
                )
        finally:
            app.dependency_overrides.clear()


class QualityAndConfigTests(unittest.TestCase):
    def test_second_scheduler_cannot_acquire_same_data_directory(self):
        from crawler.scheduler.lease import scheduler_lease

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scheduler.lock"
            with scheduler_lease(path):
                with self.assertRaises(RuntimeError):
                    with scheduler_lease(path):
                        pass
            with scheduler_lease(path):
                pass

    def test_production_refuses_remote_plain_http_and_requires_token_on_https(self):
        from crawler.api.server import app

        with patch.dict(
            os.environ, {"APP_ENV": "production", "API_TOKEN": "test-only-token"}
        ):
            client = TestClient(app, base_url="http://example.com")
            self.assertEqual(client.get("/api/v1/stats").status_code, 426)
            client = TestClient(app, base_url="https://example.com")
            self.assertEqual(client.get("/api/v1/stats").status_code, 401)

    def test_metadata_only_never_calls_model(self):
        llm = Mock()
        item = article()
        item.content_text = "标签: " + ("游戏," * 100)
        self.assertEqual(Summarizer(llm).summarize(item), "")
        self.assertEqual(item.summary_status, "insufficient")
        llm.chat.assert_not_called()

    def test_refusal_is_not_a_summary(self):
        llm = Mock(
            is_available=Mock(return_value=True),
            chat=Mock(return_value="抱歉，请提供完整的文章正文，我无法进行总结。"),
        )
        item = article()
        self.assertEqual(Summarizer(llm).summarize(item), "")
        self.assertEqual(item.summary_status, "invalid")

    def test_provider_failure_is_explicit_and_optional_llm_is_quiet(self):
        item = article()
        llm = Mock(
            is_available=Mock(return_value=True),
            chat=Mock(side_effect=RuntimeError("timeout")),
        )
        self.assertEqual(Summarizer(llm).summarize(item), "")
        self.assertEqual(item.summary_status, "failed")
        llm.is_available.return_value = False
        llm.chat.reset_mock()
        Summarizer(llm).summarize(item)
        self.assertEqual(item.summary_status, "unavailable")
        llm.chat.assert_not_called()

    def test_invalid_source_does_not_persist_or_schedule(self):
        manager = SchedulerManager.__new__(SchedulerManager)
        manager.scheduler = BackgroundScheduler()
        manager.config = Config()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sources.json"
            with patch("crawler.config.SOURCES_RUNTIME_FILE", path), patch(
                "crawler.config.SOURCES_FILE", Path(folder) / "missing.yaml"
            ):
                with self.assertRaises(ValueError):
                    manager.add_source(
                        {
                            "name": "bad",
                            "type": "rss",
                            "url": "https://example.com/feed",
                            "schedule": "not a cron",
                        }
                    )
                self.assertFalse(path.exists())
                self.assertEqual(manager.scheduler.get_jobs(), [])
                with self.assertRaises(ValueError):
                    manager.add_source(
                        {"name": "bad", "type": "api", "url": "http://127.0.0.1/"}
                    )
                self.assertFalse(path.exists())

    def test_atomic_config_keeps_previous_file_on_replace_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text('{"before":true}')
            with patch("crawler.config.os.replace", side_effect=OSError("disk error")):
                with self.assertRaises(OSError):
                    atomic_json(path, {"after": True})
            self.assertEqual(path.read_text(), '{"before":true}')
            self.assertEqual(len(list(Path(folder).iterdir())), 1)

    def test_production_requires_token_before_opening_database(self):
        from crawler.api.server import app

        with patch.dict(os.environ, {"APP_ENV": "production", "API_TOKEN": ""}):
            with self.assertRaisesRegex(RuntimeError, "API_TOKEN"):
                with TestClient(app):
                    pass


class NetworkPolicyTests(unittest.TestCase):
    def test_private_schemes_credentials_ports_and_hosts_rejected(self):
        for url in (
            "file:///etc/passwd",
            "http://127.0.0.1/",
            "http://[::1]/",
            "http://169.254.169.254/",
            "http://10.0.0.1/",
            "https://localhost/",
            "https://x.local/",
            "https://u:p@example.com/",
            "https://example.com:8001/",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_url(url)

    def test_dns_private_answer_rejected(self):
        with patch(
            "socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]
        ):
            with self.assertRaises(ValueError):
                validate_url("https://example.com/", resolve=True)

    def test_checked_address_is_the_address_connected(self):
        with patch(
            "socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]
        ) as dns, patch("httpcore.SyncBackend.connect_tcp") as connect:
            PublicNetworkBackend().connect_tcp("example.com", 443)
            self.assertEqual(connect.call_args.args[0], "93.184.216.34")
            self.assertEqual(dns.call_count, 1)

    def test_redirect_to_private_address_rejected(self):
        def handler(request):
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ValueError):
                safe_get(client, "https://example.com/")


if __name__ == "__main__":
    unittest.main()
