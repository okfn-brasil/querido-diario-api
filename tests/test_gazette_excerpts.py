import os
import time
import unittest
from datetime import date

import opensearchpy

from gazettes.gazette_access import (
    GazetteSearchEngineGateway,
    create_gazettes_query_builder,
)
from index.opensearch import OpenSearch


INDEX = "qd-excerpt-test"
PREFIX_TEXT = (
    "A Secretaria Municipal publicou o demonstrativo anual das receitas do municipio."
)
SLOP_TEXT = (
    "As despesas decorrentes correrão por conta de dotação própria do orçamento "
    "vigente. Artigo 3º- Este Decreto entra em vigor na data de sua publicação."
)


def _opensearch_client():
    host = os.environ.get("QUERIDO_DIARIO_OPENSEARCH_HOST", "localhost")
    user = os.environ.get("QUERIDO_DIARIO_OPENSEARCH_USER", "")
    password = os.environ.get("QUERIDO_DIARIO_OPENSEARCH_PASSWORD", "")
    kwargs = {"hosts": [{"host": host, "port": 9200}]}
    if user:
        kwargs["http_auth"] = (user, password)
    client = opensearchpy.OpenSearch(**kwargs)
    try:
        client.info()
        return client
    except Exception:
        if user:
            client = opensearchpy.OpenSearch(hosts=[{"host": host, "port": 9200}])
            client.info()
            return client
        raise


def _wait_for_opensearch():
    last_error = None
    for _ in range(30):
        try:
            return _opensearch_client()
        except Exception as error:
            last_error = error
            time.sleep(1)
    raise last_error


class GazetteExcerptQueryTests(unittest.TestCase):
    def setUp(self):
        self.builder = create_gazettes_query_builder(
            "source_text",
            ".exact",
            "date",
            "scraped_at",
            "territory_id",
        )

    def _build(self, querystring, excerpt_size=500):
        return self.builder.build_query(
            territory_ids=[],
            published_since=None,
            published_until=None,
            scraped_since=None,
            scraped_until=None,
            querystring=querystring,
            excerpt_size=excerpt_size,
            number_of_excerpts=1,
            pre_tags=[""],
            post_tags=[""],
            size=10,
            offset=0,
            sort_by="relevance",
        )

    def test_prefix_highlight_uses_query_that_can_mark_expanded_terms(self):
        query = self._build("demo*")
        highlight = query["highlight"]["fields"]["source_text"]
        self.assertEqual(highlight["type"], "unified")
        self.assertIn("highlight_query", highlight)
        self.assertEqual(
            highlight["highlight_query"]["simple_query_string"]["query"], "demo*"
        )
        self.assertNotEqual(
            highlight["highlight_query"]["simple_query_string"].get(
                "quote_field_suffix"
            ),
            ".exact",
        )


class GazetteExcerptSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw_client = _wait_for_opensearch()
        cls._recreate_index()
        cls._index_gazette("prefix-hit", PREFIX_TEXT)
        cls._index_gazette("slop-hit", SLOP_TEXT)
        cls.raw_client.indices.refresh(index=INDEX)

        host = os.environ.get("QUERIDO_DIARIO_OPENSEARCH_HOST", "localhost")
        user = os.environ.get("QUERIDO_DIARIO_OPENSEARCH_USER", "")
        password = os.environ.get("QUERIDO_DIARIO_OPENSEARCH_PASSWORD", "")
        credentials = (user, password) if user else ("admin", "admin")
        cls.engine = OpenSearch(host, credentials=credentials, default_index=INDEX)
        cls.gateway = GazetteSearchEngineGateway(
            search_engine=cls.engine,
            query_builder=create_gazettes_query_builder(
                "source_text",
                ".exact",
                "date",
                "scraped_at",
                "territory_id",
            ),
            index=INDEX,
        )

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "raw_client", None) is not None:
            cls.raw_client.indices.delete(index=INDEX, ignore_unavailable=True)

    @classmethod
    def _recreate_index(cls):
        cls.raw_client.indices.delete(index=INDEX, ignore_unavailable=True)
        cls.raw_client.indices.create(
            index=INDEX,
            body={
                "settings": {
                    "analysis": {
                        "analyzer": {
                            "exact": {
                                "tokenizer": "standard",
                                "filter": ["lowercase"],
                            }
                        }
                    }
                },
                "mappings": {
                    "properties": {
                        "source_text": {
                            "type": "text",
                            "analyzer": "brazilian",
                            "index_options": "offsets",
                            "term_vector": "with_positions_offsets",
                            "fields": {
                                "exact": {
                                    "type": "text",
                                    "analyzer": "exact",
                                    "index_options": "offsets",
                                    "term_vector": "with_positions_offsets",
                                }
                            },
                        },
                        "date": {"type": "date"},
                        "scraped_at": {"type": "date"},
                        "territory_id": {"type": "keyword"},
                        "territory_name": {"type": "text"},
                        "state_code": {"type": "keyword"},
                        "url": {"type": "keyword"},
                        "file_checksum": {"type": "keyword"},
                    }
                },
            },
        )

    @classmethod
    def _index_gazette(cls, doc_id, source_text):
        cls.raw_client.index(
            index=INDEX,
            id=doc_id,
            body={
                "source_text": source_text,
                "date": "2022-05-10",
                "scraped_at": "2022-05-11T00:00:00",
                "territory_id": "1302603",
                "territory_name": "Manaus",
                "state_code": "AM",
                "url": f"https://example.test/{doc_id}.pdf",
                "file_checksum": doc_id,
            },
            refresh=True,
        )

    def _search(self, querystring, excerpt_size):
        total, gazettes = self.gateway.get_gazettes(
            territory_ids=[],
            published_since=date(2022, 5, 1),
            published_until=date(2022, 5, 31),
            scraped_since=None,
            scraped_until=None,
            querystring=querystring,
            excerpt_size=excerpt_size,
            number_of_excerpts=1,
            pre_tags=[""],
            post_tags=[""],
            size=10,
            offset=0,
            sort_by="relevance",
        )
        return total, gazettes

    def test_prefix_hit_returns_excerpt_with_expanded_term(self):
        total, gazettes = self._search("demo*", excerpt_size=500)
        self.assertEqual(total, 1)
        self.assertEqual(gazettes[0].file_checksum, "prefix-hit")
        self.assertTrue(gazettes[0].excerpts)
        self.assertIn("demonstrativo", gazettes[0].excerpts[0].lower())

    def test_slop_hit_returns_excerpt_when_terms_are_nearby(self):
        total, gazettes = self._search('"decreto orçamento"~7', excerpt_size=50)
        self.assertEqual(total, 1)
        self.assertEqual(gazettes[0].file_checksum, "slop-hit")
        self.assertTrue(gazettes[0].excerpts)
        excerpt = gazettes[0].excerpts[0].lower()
        self.assertTrue("decreto" in excerpt or "orçamento" in excerpt)
