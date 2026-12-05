"""接口鉴权：请求头 X-API-Key 必须与 settings.QA_API_KEY 一致。

- 未配置 QA_API_KEY 时拒绝所有请求（fail closed），避免"忘了配置就裸奔"。
- 使用 hmac.compare_digest 做常量时间比较，避免通过响应时间猜测密钥。
"""

import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission


class ApiKeyPermission(BasePermission):
    message = "缺少或错误的 API Key"

    def has_permission(self, request, view):
        expected = getattr(settings, "QA_API_KEY", "")
        if not expected:
            return False
        provided = request.headers.get("X-API-Key", "")
        return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))