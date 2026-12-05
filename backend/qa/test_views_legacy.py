from unittest.mock import patch

import fakeredis
from django.test import TestCase, Client, override_settings

from qa.models import Document
from qa.retrieval import retrieve_from_db, search_documents


@override_settings(QA_API_KEY="test-key")
class AskViewTests(TestCase):
    def setUp(self):
        # 所有请求都带上正确的 API Key，否则会被鉴权拒绝（403）
        self.client = Client(HTTP_X_API_KEY="test-key")

        # 接口测试换成 fakeredis，不连真实 Redis，每个测试一个新实例
        cache_patcher = patch("qa.cache.get_cache_client", return_value=fakeredis.FakeRedis())
        cache_patcher.start()
        self.addCleanup(cache_patcher.stop)

        # 默认固定为工具模式；需要基线模式的测试用方法级 @patch 覆盖
        mode_patcher = patch("qa.views.QA_MODE", "tools")
        mode_patcher.start()
        self.addCleanup(mode_patcher.stop)

    # patch 的路径写"被使用的地方"：视图里导入后的名字 qa.views.ask_with_tools
    @patch("qa.views.ask_with_tools", return_value={
        "refused": False,
        "answer": "测试回答",
        "sources": [{"n": 1, "doc_id": 7, "text": "资料"}],
    })
    def test_answerable(self, _mock):
        resp = self.client.post("/api/ask/", {"question": "怎么做缓存？"}, content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {
            "refused": False,
            "answer": "测试回答",
            "sources": [{"n": 1, "doc_id": 7, "text": "资料"}],
        })

    @patch("qa.views.ask_with_tools", return_value={
        "refused": True,
        "answer": "[NO_ANSWER]",
        "sources": [],
    })
    def test_refused(self, _mock):
        resp = self.client.post("/api/ask/", {"question": "今天股市怎么样？"}, content_type="application/json")
        self.assertEqual(resp.json(), {"refused": True, "answer": None, "sources": []})

    def test_empty_question(self):
        resp = self.client.post("/api/ask/", {"question": "  "}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    @patch("qa.views.QA_MODE", "baseline")
    @patch("qa.views.ask_with_db", return_value=(False, "基线回答"))
    def test_baseline_mode_dispatch(self, _mock):
        resp = self.client.post("/api/ask/", {"question": "怎么做缓存？"}, content_type="application/json")
        self.assertEqual(resp.json(), {"refused": False, "answer": "基线回答", "sources": []})


class RetrieveFromDbTests(TestCase):
    def setUp(self):
        # 测试数据库是临时的，每个测试开始前都是空表，不会污染 db.sqlite3
        # 两条极简向量：[1,0] 与问题同向（分数 1.0），[0,1] 与问题正交
        Document.objects.create(content="与问题同向的文档", embedding=[1.0, 0.0])
        Document.objects.create(content="与问题正交的文档", embedding=[0.0, 1.0])

    def test_returns_most_similar_first(self):
        hits = retrieve_from_db([1.0, 0.0], top_k=2)
        self.assertEqual(hits[0][0], "与问题同向的文档")
        self.assertAlmostEqual(hits[0][1], 1.0, places=5)

    def test_skips_documents_without_embedding(self):
        # 没有向量的文档不参与检索，也不报错
        Document.objects.create(content="尚未计算向量的文档", embedding=None)
        hits = retrieve_from_db([1.0, 0.0], top_k=5)
        self.assertNotIn("尚未计算向量的文档", [text for text, _ in hits])

    def test_search_documents_returns_doc_id(self):
        # 新接口必须带上块的 id，引用追溯依赖它
        hits = search_documents([1.0, 0.0], top_k=1)
        self.assertEqual(len(hits), 1)
        self.assertEqual(set(hits[0].keys()), {"doc_id", "content", "score"})
        self.assertEqual(hits[0]["content"], "与问题同向的文档")
        self.assertIsInstance(hits[0]["doc_id"], int)