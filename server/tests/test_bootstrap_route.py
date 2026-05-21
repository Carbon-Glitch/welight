from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.api.routes.bootstrap import bootstrap  # noqa: E402


class BootstrapRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_bootstrap_reports_runtime_counts_and_capabilities(self) -> None:
        with patch("app.api.routes.bootstrap.list_contacts", new=AsyncMock(return_value=[object(), object(), object()])), patch(
            "app.api.routes.bootstrap.list_channel_posts",
            new=AsyncMock(return_value=[object(), object(), object(), object(), object(), object(), object()]),
        ):
            payload = await bootstrap()

        self.assertEqual(payload["counts"]["contacts"], 3)
        self.assertEqual(payload["counts"]["channel_posts"], 7)
        self.assertTrue(payload["capabilities"]["tool_calling"])
        self.assertTrue(payload["capabilities"]["structured_character_context"])
        self.assertTrue(payload["capabilities"]["context_cache"])
