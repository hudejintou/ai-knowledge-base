"""鉴权测试：缺失、错误、未配置三种情况都应被拒绝；正确密钥应通过鉴权。"""

from django.test import TestCase, override_settings

ASK_BODY = {"question": "怎么做缓存？"}


@override_settings(QA_API_KEY="test-key")
class ApiKeyTests(TestCase):
    def test_missing_key_is_forbidden(self):
        resp = self.client.post("/api/ask/", ASK_BODY, content_type="application/json")
        self.assertEqual(resp.status_code, 403)

    def test_wrong_key_is_forbidden(self):
        resp = self.client.post(
            "/api/ask/", ASK_BODY, content_type="application/json", HTTP_X_API_KEY="wrong"
        )
        self.assertEqual(resp.status_code, 403)

    def test_get_document_requires_key(self):
        resp = self.client.get("/api/documents/1/")
        self.assertEqual(resp.status_code, 403)

    def test_correct_key_passes_auth(self):
        # 用一个不存在的文档 id：正确密钥通过鉴权后应返回 404，而不是 403
        resp = self.client.get("/api/documents/999999/", HTTP_X_API_KEY="test-key")
        self.assertEqual(resp.status_code, 404)


@override_settings(QA_API_KEY="")
class UnconfiguredKeyTests(TestCase):
    def test_unconfigured_rejects_everything(self):
        resp = self.client.get("/api/documents/1/", HTTP_X_API_KEY="")
        self.assertEqual(resp.status_code, 403)
