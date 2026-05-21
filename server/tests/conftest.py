from __future__ import annotations

import sys
import types
from importlib.util import find_spec
from types import SimpleNamespace


def _install_instructor_stub() -> None:
    if "instructor" in sys.modules or find_spec("instructor") is not None:
        return
    module = types.ModuleType("instructor")
    module.Mode = SimpleNamespace(MD_JSON="MD_JSON")
    module.from_openai = lambda client, mode=None: SimpleNamespace(client=client, mode=mode)
    sys.modules["instructor"] = module


def _install_openai_stub() -> None:
    if "openai" in sys.modules or find_spec("openai") is not None:
        return
    module = types.ModuleType("openai")

    class _OpenAI:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

    module.OpenAI = _OpenAI
    sys.modules["openai"] = module


_install_instructor_stub()
_install_openai_stub()
