from __future__ import annotations

import sys
import types
import unittest
from importlib.machinery import ModuleSpec
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.services.image_pipeline_service import generate_and_store_images_batch  # noqa: E402


class ImagePipelineServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_generate_and_store_images_batch_raises_when_all_images_fail(self) -> None:
        with patch(
            "app.services.image_pipeline_service.grok_client.generate_images_batch",
            new=AsyncMock(return_value=[{"error": "provider rejected request", "image_url": "", "image_prompt": ""}]),
        ):
            with self.assertRaisesRegex(RuntimeError, "Image batch generation failed"):
                await generate_and_store_images_batch(
                    images=[
                        {
                            "prompt": "桌面放着旧胶片相机和海边攻略",
                            "role": "object",
                            "aspect_ratio": "1:1",
                            "resolution": "1k",
                        }
                    ],
                    key_prefix="moments/chenyu",
                )

    async def test_generate_and_store_images_batch_with_avatar_reference(self) -> None:
        mock_generate_batch = AsyncMock(return_value=[{
            "image_url": "data:image/jpeg;base64,dGVzdA==",
            "image_prompt": "revised prompt",
        }])
        with patch(
            "app.services.image_pipeline_service.grok_client.generate_images_batch",
            new=mock_generate_batch,
        ):
            results = await generate_and_store_images_batch(
                images=[
                    {
                        "prompt": "NPC is looking at the camera",
                        "role": "self_portrait",
                        "aspect_ratio": "1:1",
                        "resolution": "1k",
                        "use_avatar_reference": True,
                    }
                ],
                key_prefix="moments/chenyu",
                npc_avatar_url="https://assets.aitarotask.com/avatar.jpg",
                degradation_enabled=False,
            )
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["image_url"], "data:image/jpeg;base64,dGVzdA==")
            
            mock_generate_batch.assert_called_once()
            called_kwargs = mock_generate_batch.call_args[1]
            prompts = called_kwargs["prompts"]
            self.assertEqual(len(prompts), 1)
            self.assertEqual(prompts[0]["image_url"], "https://assets.aitarotask.com/avatar.jpg")
