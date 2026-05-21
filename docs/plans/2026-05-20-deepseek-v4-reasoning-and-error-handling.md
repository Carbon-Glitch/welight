# DeepSeek V4 Reasoning & Tool Error Handling Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Provide full reasoning round-trip context preservation for DeepSeek V4 Flash in multi-turn tool calling through OpenRouter, and implement graceful error-returning mechanics for WeChat tools to ensure high system reliability and immersive NPC recovery dialogues.

**Architecture:** 
1. Capture `reasoning` and `reasoning_details` in OpenRouter client responses.
2. Extend `LLMTextResult` data container to hold these fields.
3. Pass `reasoning` and `reasoning_details` back in the `assistant` message during multi-turn tool completion.
4. Catch tool exceptions in `execute_tool_calls` and yield a descriptive, sanitized error dict back to the LLM context.

**Tech Stack:** Python 3.12, Pydantic, pytest

---

### Task 1: Extend LLMTextResult and OpenRouter Client Response Parsing

**Files:**
- Modify: `d:/project/yj/server/app/services/llm_adapter.py`
- Modify: `d:/project/yj/server/app/services/openrouter_client.py`
- Test: `d:/project/yj/server/tests/test_doubao_client.py` (or new test file)

**Step 1: Write the failing test for OpenRouter client reasoning extraction**
Add a test in `d:/project/yj/server/tests/test_doubao_client.py` (or a dedicated test file) simulating an OpenRouter payload with `reasoning` and verifying its extraction.

```python
def test_openrouter_extract_reasoning():
    from app.services.openrouter_client import extract_reasoning
    mock_payload = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "Hello",
                    "reasoning": "Thinking process...",
                    "reasoning_details": {"type": "detailed"}
                }
            }
        ]
    }
    reasoning, details = extract_reasoning(mock_payload)
    assert reasoning == "Thinking process..."
    assert details == {"type": "detailed"}
```

**Step 2: Run test to verify it fails**
Run: `pytest tests/test_doubao_client.py -k "test_openrouter_extract_reasoning" -v`
Expected: FAIL (extract_reasoning not found or raises AttributeError)

**Step 3: Write minimal implementation in openrouter_client.py & llm_adapter.py**

Modify `openrouter_client.py` (around L108-115) to add `extract_reasoning`:
```python
def extract_reasoning(payload: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None]:
    for choice in payload.get("choices", []):
        message = choice.get("message", {})
        reasoning = message.get("reasoning") or message.get("reasoning_content")
        reasoning_details = message.get("reasoning_details")
        if reasoning or reasoning_details:
            return (
                reasoning if isinstance(reasoning, str) else None,
                reasoning_details if isinstance(reasoning_details, dict) else None
            )
    return None, None
```

Modify `llm_adapter.py` (L36-46) to extend `LLMTextResult`:
```python
@dataclass(frozen=True)
class LLMTextResult:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    preexecuted_used_tools: list[str] = field(default_factory=list)
    preexecuted_metadata: dict[str, Any] = field(default_factory=dict)
    reasoning: str | None = None
    reasoning_details: dict[str, Any] | None = None
```

Modify `llm_adapter.py` (L610-651) to capture reasoning in `_generate_openrouter_reply`:
```python
        # Import extract_reasoning inside or at imports
        from app.services.openrouter_client import extract_reasoning as extract_openrouter_reasoning
        
        # ... generate payload ...
        # after parsing openrouter response:
        text = extract_openrouter_text(payload)
        tool_calls = extract_openrouter_tool_calls(payload)
        prompt_tokens, completion_tokens = extract_openrouter_usage(payload)
        reasoning, reasoning_details = extract_openrouter_reasoning(payload)
        
        # ... return LLMTextResult ...
        return LLMTextResult(
            text=text.strip(),
            provider="openrouter",
            model=self.settings.openrouter_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            tool_calls=tool_calls,
            reasoning=reasoning,
            reasoning_details=reasoning_details,
        )
```

**Step 4: Run test to verify it passes**
Run: `pytest tests/test_doubao_client.py -k "test_openrouter_extract_reasoning" -v`
Expected: PASS

**Step 5: Commit**
```bash
git add server/app/services/llm_adapter.py server/app/services/openrouter_client.py
git commit -m "feat: extract and preserve reasoning content from OpenRouter DeepSeek responses"
```

---

### Task 2: Implement Reasoning Preservation in Chat Service Tool Loop

**Files:**
- Modify: `d:/project/yj/server/app/services/chat_service.py:848-883`
- Test: `d:/project/yj/server/tests/test_chat_service.py`

**Step 1: Write failing test**
In `test_chat_service.py`, assert that when executing `_complete_single_agent_tool_loop` with a `tool_result` that has `reasoning`, the resulting call to `llm_adapter.agenerate_reply` includes `reasoning` in the assistant history message.

**Step 2: Run test to verify it fails**
Expected: FAIL (reasoning is omitted from assistant message)

**Step 3: Modify chat_service.py**
Locate `_complete_single_agent_tool_loop` around L858-869:
```python
    assistant_msg = {
        "role": "assistant",
        "content": tool_result.text or "",
        "tool_calls": normalized_tool_calls,
    }
    if tool_result.reasoning:
        assistant_msg["reasoning"] = tool_result.reasoning
    if tool_result.reasoning_details:
        assistant_msg["reasoning_details"] = tool_result.reasoning_details

    loop_history = [
        *history_messages,
        {"role": "user", "content": user_content},
        assistant_msg,
        *tool_messages,
    ]
```

**Step 4: Run test to verify it passes**
Expected: PASS

**Step 5: Commit**
```bash
git add server/app/services/chat_service.py
git commit -m "feat: carry back reasoning content to OpenRouter API in subsequent tool loops"
```

---

### Task 3: Graceful Error-Returning for WeChat Tools

**Files:**
- Modify: `d:/project/yj/server/app/services/character_tools.py:311-546`
- Test: `d:/project/yj/server/tests/test_character_tools_moment.py`

**Step 1: Write failing test for image generation failure**
Add a test in `test_character_tools_moment.py` that mocks `generate_and_store_image` raising an exception during tool calling, and verifies that `execute_tool_calls` succeeds, returns standard metadata with a sanitized error block in `tool_results`.

**Step 2: Run test to verify it fails**
Expected: FAIL (Raises exception or skips error logging payload)

**Step 3: Modify character_tools.py to catch failures in execute_tool_calls**
For non-fatal user experience features such as image generation (`generate_chat_image`):
```python
        elif name == "generate_chat_image":
            caption = str(arguments.get("caption", "")).strip()
            image_prompt = str(arguments.get("image_prompt", "")).strip()
            if caption:
                dispatches.append(ToolDispatch(content_type="text", text=caption))
            if image_prompt:
                try:
                    generated = await asyncio.to_thread(generate_and_store_image, prompt=image_prompt, key_prefix=f"chat-images/{npc_id}")
                    dispatches.append(
                        ToolDispatch(
                            content_type="image",
                            payload={
                                "asset_label": str(arguments.get("image_style", "聊天图片")) or "聊天图片",
                                "asset_tone": "generated",
                                "image_url": str(generated.get("image_url", "")),
                                "image_prompt": str(generated.get("image_prompt", image_prompt)),
                                "asset_emoji": "🖼️",
                            },
                        )
                    )
                except Exception as exc:
                    logger.warning("image_generation_failed npc_id=%s error=%s", npc_id, exc)
                    # ─── 新增: Error-returning standard payload ───
                    metadata.setdefault("tool_results", []).append(
                        _tool_result_payload(
                            tool_call=tool_call,
                            name="generate_chat_image",
                            payload={
                                "is_error": True,
                                "error_code": "IMAGE_PIPELINE_ERROR",
                                "recoverable": True,
                                "user_safe_summary": "图片暂时没有生成成功"
                            },
                        )
                    )
```

Apply similar logic to `search_moments` and `create_moment_post_task` tool-call blocks within `execute_tool_calls` so that transient schema or functional exceptions yield standardized tool result payloads instead of crashing the turn.

**Step 4: Run test to verify it passes**
Expected: PASS

**Step 5: Commit**
```bash
git add server/app/services/character_tools.py
git commit -m "feat: return sanitized structural error details for non-fatal tool failures"
```

---

### Task 4: High-Safety Cleanups for Recursive _dispatches_from_send_chat_message

**Files:**
- Modify: `d:/project/yj/server/app/services/character_tools.py:610-685`

**Step 1: Safely audit and extract recursive calls**
Refactor the repetitive calling inside `_dispatches_from_send_chat_message` to extract atomic calls directly, preventing faux dictionary round-trips for internal stickers and red packets.

**Step 2: Run all 134 regression tests**
Expected: 100% PASS

**Step 3: Commit**
```bash
git commit -am "refactor: simplify dispatch logic and eliminate faux recursive tool call nesting"
```
