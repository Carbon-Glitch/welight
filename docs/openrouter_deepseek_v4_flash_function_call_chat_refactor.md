# OpenRouter DeepSeek V4 Flash 聊天系统 Function Call 改造方案

## 结论

建议把聊天主链从“模型直接输出结构化 JSON”改为“tool-first action protocol”：

```text
聊天模型
  -> OpenRouter tool call
  -> 后端解析 tool arguments
  -> Pydantic 校验
  -> 领域校验
  -> chat / channel / explore / npc service 执行
  -> State Tracker 独立更新 narrative_state
```

普通聊天回复也不再要求模型直接吐 JSON，而是强制调用 `send_chat_message`。朋友圈查询和朋友圈发布任务仍然是独立 tool。这样比 `response_format + tools` 双开更稳，也更贴合当前架构里的“LLM 决策，系统校验和调度”原则。

OpenRouter 上的 `deepseek/deepseek-v4-flash` 适合这个方案：模型元数据支持 `tools` 和 `tool_choice`，付费版还声明支持 `response_format` / `structured_outputs`。但本方案不依赖结构化输出双开，只依赖 tool calling。免费版 `deepseek/deepseek-v4-flash:free` 不建议承载生产主链。

参考资料：

- OpenRouter Tool Calling: https://openrouter.ai/docs/guides/features/tool-calling
- OpenRouter API Parameters: https://openrouter.ai/docs/api/reference/parameters
- OpenRouter DeepSeek V4 Flash: https://openrouter.ai/deepseek/deepseek-v4-flash/api
- OpenRouter Models API: https://openrouter.ai/api/v1/models
- DeepSeek Tool Calls: https://api-docs.deepseek.com/guides/tool_calls
- DeepSeek Chat Completion: https://api-docs.deepseek.com/api/create-chat-completion

## 目标

1. 降低模型 JSON 格式错误率。
2. 避免依赖 `response_format + function call` 同时生效。
3. 把 NPC 输出统一成可验证、可审计、可扩展的动作协议。
4. 为朋友圈查询、朋友圈发布、图片、表情包、红包等动作预留扩展位。
5. 删除 system prompt 里大量格式 JSON 说明，减少提示词噪声。

## 非目标

1. 不让 LLM 直接操作数据库。
2. 不让 LLM 直接改完整 `narrative_state`。
3. 不在业务代码中新增硬编码情感规则，例如 `if trust > 50 then ...`。
4. 不把所有行为塞进一个万能 `output_json`。
5. 不承诺 function call 100% 成功；成功率由强制 tool、校验、重试和本地失败处理组合保证。

## 推荐工具集

第一阶段只保留 3 个 tool：

```text
send_chat_message
search_moments
create_moment_post_task
```

不建议拆成 `send_text` / `send_image` / `send_sticker` / `send_red_packet`。文本、图片、表情包、红包都属于“发送一条聊天消息”的不同内容块，应该放在 `send_chat_message.content_parts` 里。这样可以避免 tool 数量爆炸，也能保留一条消息里同时有文本和红包、文本和表情的真实聊天形态。

也不建议保留独立 `schedule_followup`。延迟发送先收进 `send_chat_message.delivery`：

```json
{
  "mode": "delayed",
  "delay_seconds": 900,
  "reason": "natural_pause"
}
```

后端仍然通过 Redis 队列或现有延迟接触调度执行，LLM 只提出延迟发送意图。

## Tool Schema 草案

### send_chat_message

用于所有私聊可见输出。最终回复阶段必须强制调用这个 tool。

```json
{
  "type": "function",
  "function": {
    "name": "send_chat_message",
    "description": "生成 NPC 在私聊中要发送给用户的一条或多条可见消息。",
    "parameters": {
      "type": "object",
      "additionalProperties": false,
      "required": ["content_parts", "delivery", "intent", "tone", "state_delta_hint"],
      "properties": {
        "content_parts": {
          "type": "array",
          "minItems": 1,
          "maxItems": 5,
          "items": {
            "type": "object",
            "additionalProperties": false,
            "required": ["type"],
            "properties": {
              "type": {
                "type": "string",
                "enum": ["text", "sticker", "image", "red_packet"]
              },
              "text": {
                "type": "string",
                "description": "type=text 时必填。"
              },
              "sticker_intent": {
                "type": "string",
                "description": "type=sticker 时必填，描述表情包意图，不直接编造素材 URL。"
              },
              "image_intent": {
                "type": "string",
                "description": "type=image 时必填，描述图片意图，不直接编造图片 URL。"
              },
              "caption": {
                "type": "string",
                "description": "图片或红包的可选说明。"
              },
              "amount": {
                "type": "number",
                "description": "type=red_packet 时使用。第一阶段后端默认可拒绝。"
              },
              "blessing": {
                "type": "string",
                "description": "红包祝福语。"
              },
              "delay_ms": {
                "type": "integer",
                "description": "同一批 content_parts 内部气泡间隔。"
              }
            }
          }
        },
        "delivery": {
          "type": "object",
          "additionalProperties": false,
          "required": ["mode", "delay_seconds", "reason"],
          "properties": {
            "mode": {
              "type": "string",
              "enum": ["immediate", "delayed"]
            },
            "delay_seconds": {
              "type": "integer"
            },
            "reason": {
              "type": "string"
            }
          }
        },
        "intent": {
          "type": "string",
          "description": "本轮回复意图，例如 comfort / tease / ask_followup / change_topic。"
        },
        "tone": {
          "type": "string",
          "description": "语气，例如 gentle / playful / distant / casual。"
        },
        "state_delta_hint": {
          "type": "string",
          "description": "给 State Tracker 的状态变化提示，不直接写入 narrative_state。"
        }
      }
    }
  }
}
```

注意：DeepSeek strict tool schema 对 JSON Schema 子集有限制。实际落地时可以先不用 `minItems`、`maxItems` 等复杂约束，而是交给 Pydantic 和业务校验处理。schema 越小，跨 provider 越稳。

### search_moments

用于 NPC 需要查询用户或自己能看到的朋友圈动态。

```json
{
  "type": "function",
  "function": {
    "name": "search_moments",
    "description": "查询 NPC 当前可见的朋友圈动态，用于理解上下文或引用近期动态。",
    "parameters": {
      "type": "object",
      "additionalProperties": false,
      "required": ["query", "scope", "limit", "reason"],
      "properties": {
        "query": {
          "type": "string"
        },
        "scope": {
          "type": "string",
          "enum": ["user", "npc", "visible_contacts", "all_visible"]
        },
        "limit": {
          "type": "integer"
        },
        "reason": {
          "type": "string"
        }
      }
    }
  }
}
```

### create_moment_post_task

用于创建朋友圈发布任务，而不是直接发布。发布属于强副作用，应该进入任务队列、素材生成和审核链路。

```json
{
  "type": "function",
  "function": {
    "name": "create_moment_post_task",
    "description": "为 NPC 创建一条朋友圈发布任务，后端决定是否审核、延迟、生成图片和最终发布。",
    "parameters": {
      "type": "object",
      "additionalProperties": false,
      "required": ["topic", "copy_intent", "media_intent", "publish_timing", "reason"],
      "properties": {
        "topic": {
          "type": "string"
        },
        "copy_intent": {
          "type": "string"
        },
        "media_intent": {
          "type": "string"
        },
        "publish_timing": {
          "type": "string",
          "enum": ["now", "delayed", "background"]
        },
        "reason": {
          "type": "string"
        }
      }
    }
  }
}
```

## 调用流程

### 普通聊天

```text
用户消息
  -> Context Builder 构建上下文
  -> OpenRouter DeepSeek V4 Flash
     tools = [send_chat_message]
     tool_choice = send_chat_message
     parallel_tool_calls = false
  -> 后端解析 tool_calls[0].function.arguments
  -> Pydantic 校验
  -> 业务校验
  -> chat service 落库 / 推送 / 延迟队列
  -> State Tracker 根据消息和 state_delta_hint 独立更新 narrative_state
```

### 需要朋友圈查询

```text
用户消息
  -> 第一轮 LLM
     tools = [search_moments, create_moment_post_task, send_chat_message]
     tool_choice = required
  -> 如果调用 search_moments
     后端执行查询
     tool result 回填 messages
  -> 第二轮 LLM
     tools = [send_chat_message]
     tool_choice = send_chat_message
  -> 生成最终聊天回复
```

### 需要创建朋友圈发布任务

```text
用户消息 / 后台触发
  -> 第一轮 LLM
     tools = [create_moment_post_task, send_chat_message]
     tool_choice = required
  -> 如果调用 create_moment_post_task
     后端创建任务，不直接发布
     tool result 回填 messages
  -> 第二轮 LLM
     tools = [send_chat_message]
     tool_choice = send_chat_message
  -> NPC 给用户自然回复，或后台链路静默结束
```

原则：任何非聊天 tool 执行完，如果当前场景需要用户可见回复，都 loop 回 `send_chat_message`，并强制最终回复必须是 `send_chat_message`。

## OpenRouter 请求参数建议

最终回复阶段：

```json
{
  "model": "deepseek/deepseek-v4-flash",
  "tools": ["send_chat_message"],
  "tool_choice": {
    "type": "function",
    "function": {
      "name": "send_chat_message"
    }
  },
  "parallel_tool_calls": false,
  "temperature": 0.35,
  "top_p": 0.8,
  "max_tokens": 800
}
```

工具探索阶段：

```json
{
  "model": "deepseek/deepseek-v4-flash",
  "tools": ["search_moments", "create_moment_post_task", "send_chat_message"],
  "tool_choice": "required",
  "parallel_tool_calls": false,
  "temperature": 0.35,
  "top_p": 0.8,
  "max_tokens": 900
}
```

探索阶段统一用 `tool_choice: "required"`，确保 DeepSeek V4 Flash 每轮必须返回一个 tool call。如果必须最终回复用户，用指定函数形式强制 `send_chat_message`。

## 如何提高 function call 成功率

OpenRouter 可以通过 `tool_choice` 强制模型必须调用指定 tool，但不能保证 arguments 永远合法。因此后端必须做完整防线：

```text
1. 强制 tool_choice
2. 检查 response 是否包含 tool_calls
3. JSON parse function.arguments
4. Pydantic 模型校验
5. 业务规则校验
6. 校验失败后重试一次
7. 重试仍失败则进入延迟重试队列或返回可审计的安全失败
```

重试时只开放 `send_chat_message`，并把校验错误压缩成短消息给模型：

```text
上一轮工具参数未通过校验：content_parts[0].text 不能为空。
请只调用 send_chat_message，输出 1-3 条自然聊天消息，不要调用其他工具。
```

失败兜底策略：

1. 轻微格式错误：本地 JSON 修复后再 Pydantic 校验。
2. 缺少 tool call：同模型重试一次，强制 `send_chat_message`。
3. 参数不合格：同模型重试一次，附校验错误。
4. 连续失败：进入延迟重试队列，或返回安全短句。
5. 记录错误堆栈和模型响应摘要，禁止静默吞掉失败。

日志必须遵守项目规范：记录模型、耗时、token、tool 名称、校验错误摘要、状态变更，不打印原始 prompt 全文和完整对话历史。

## System Prompt 精简方案

改造后可以删除或大幅缩短以下内容：

1. 要求模型“必须输出 JSON”的长篇格式说明。
2. `items/messages/tool_actions` 等旧结构化输出协议说明。
3. JSON 示例里的复杂嵌套字段解释。
4. “不要输出 Markdown，不要输出解释文字”等重复格式警告。
5. 文本 prompt 里的 `[可用动作]` 长列表；动作应由 `tools` 参数提供。

保留的 system prompt 应只描述角色、行为边界和决策原则：

```text
你是 NPC 的聊天决策与表达模型。
你必须根据角色卡、narrative_state、聊天上下文和可用工具决定本轮动作。
不要在文本里输出 JSON。
当需要回复用户时，调用 send_chat_message。
当需要查询朋友圈时，调用 search_moments。
当 NPC 自然需要发布朋友圈时，调用 create_moment_post_task。
不要直接改 narrative_state，只能在工具参数中给出 state_delta_hint。
不要编造图片 URL、表情包 ID、数据库 ID。
```

关键点：格式约束交给 tool schema 和 Pydantic，不再靠 prompt 反复强调。

## 后端 Pydantic 模型建议

建议每个 tool 有独立输入模型，再用统一 Action Envelope 包装执行结果。

```python
from typing import Literal, Union
from pydantic import BaseModel, Field


class TextPart(BaseModel):
    type: Literal["text"]
    text: str
    delay_ms: int = 0


class StickerPart(BaseModel):
    type: Literal["sticker"]
    sticker_intent: str
    delay_ms: int = 0


class ImagePart(BaseModel):
    type: Literal["image"]
    image_intent: str
    caption: str | None = None
    delay_ms: int = 0


class RedPacketPart(BaseModel):
    type: Literal["red_packet"]
    amount: float
    blessing: str
    delay_ms: int = 0


ContentPart = Union[TextPart, StickerPart, ImagePart, RedPacketPart]


class Delivery(BaseModel):
    mode: Literal["immediate", "delayed"]
    delay_seconds: int = Field(ge=0, le=86400)
    reason: str


class SendChatMessageArgs(BaseModel):
    content_parts: list[ContentPart] = Field(min_length=1, max_length=5)
    delivery: Delivery
    intent: str
    tone: str
    state_delta_hint: str
```

业务校验补充：

1. `text` 不能为空，长度限制按聊天气泡处理。
2. `content_parts` 最多 5 条。
3. 表情包相邻两轮最多 1 个。
4. 图片不能直接接受模型 URL，只接受 `image_intent`。
5. 红包第一阶段默认禁用或只允许测试环境。
6. `delivery.mode=delayed` 时必须进入 Redis 队列，不立即推送。
7. `delay_seconds` 不允许过短刷屏，也不允许超过产品上限。

## 与现有架构的关系

Context Builder：

- 继续负责拼接角色卡、用户资料、短期记忆、NPC 记忆和 narrative_state。
- 不再拼接大段 JSON 输出格式说明。
- 不在 system context 重复最近聊天原文，聊天历史仍由 Chat API messages 承载。

聊天模型：

- 负责判断当前应回复、查询朋友圈还是创建朋友圈任务。
- 通过 tool call 输出动作。
- 不直接调用领域 service，不直接写数据库。

State Tracker：

- 读取用户消息、NPC 最终消息、tool result 和 `state_delta_hint`。
- 独立决定 narrative_state 变化。
- 不能被聊天模型的 `state_delta_hint` 直接覆盖。

领域 service：

- `chat service` 执行 `send_chat_message`。
- `channel/explore service` 执行 `search_moments`。
- `channel service` 或朋友圈任务服务执行 `create_moment_post_task`。
- 禁止跨模块直接操作数据库表。

## 迁移步骤

### 第 1 步：只改普通聊天最终输出

1. 新增 `send_chat_message` tool schema。
2. 新增 Pydantic 校验模型。
3. OpenRouter 最终回复阶段强制 `tool_choice=send_chat_message`。
4. 旧 MD_JSON / Pydantic 输出只作为迁移期兼容路径，后续删除。
5. 删除或精简聊天 system prompt 中的 JSON 格式说明。

验收标准：

1. 100 轮普通聊天中，最终回复都走 `send_chat_message`；迁移期兼容路径必须有日志标记。
2. 不打印完整 prompt 和完整历史。
3. 表情包、图片、红包不会被高频误触发。

### 第 2 步：接入朋友圈查询 loop

1. 新增 `search_moments` tool。
2. 第一轮允许 `search_moments` 和 `send_chat_message`。
3. 如果调用查询，执行后把 tool result 回填。
4. 第二轮强制 `send_chat_message`。

验收标准：

1. 查询结果不会原样泄露内部字段。
2. 查询后 NPC 回复能自然引用朋友圈内容。
3. 查询失败时能回退成普通回复。

### 第 3 步：接入朋友圈发布任务

1. 新增 `create_moment_post_task`。
2. tool 只创建任务，不直接发布。
3. 发布任务进入审核、图片生成或延迟队列。
4. 当前聊天场景需要回复时，loop 回 `send_chat_message`。

验收标准：

1. 不会绕过任务队列直接发布。
2. 发布理由、主题、媒体意图可审计。
3. 失败不会影响当前聊天主链。

### 第 4 步：逐步开放富媒体

1. 先开放 text + sticker。
2. 再开放 image_intent。
3. 红包默认不开，等风控、余额、频控和测试环境完整后再灰度。

验收标准：

1. 富媒体使用频率符合真实聊天。
2. LLM 不编造素材 URL。
3. 后端素材匹配失败能降级为文本。

## 风险与对策

| 风险 | 对策 |
| --- | --- |
| 模型没有返回 tool call | 强制 `tool_choice`，失败后重试一次 |
| arguments 不是合法 JSON | parse 修复 + Pydantic 校验 + 重试 |
| 模型选错 tool | 场景化 toolset，每轮只暴露必要工具 |
| schema 太复杂导致跨 provider 不稳 | 小 schema，复杂约束放到 Pydantic |
| 非文本动作过度使用 | 后端频控和相邻轮限制 |
| 发布朋友圈副作用过强 | 只创建任务，不直接发布 |
| state_delta_hint 污染状态 | State Tracker 独立判断，不直接覆盖 |
| DeepSeek 波动 | 记录失败摘要，进入延迟重试或安全短句路径 |

## 最终推荐

短期最优方案：

```text
tools = [
  send_chat_message,
  search_moments,
  create_moment_post_task
]
```

普通聊天最终阶段强制：

```text
tool_choice = send_chat_message
parallel_tool_calls = false
```

探索阶段按场景开放少量工具。任何非聊天工具执行完，如果需要用户可见回复，都 loop 回最终回复阶段，并强制 `send_chat_message`。

这套方案比当前直接结构化 JSON 输出更稳，也比 `response_format + tools` 双开更少依赖模型/provider 的特殊兼容性。它不会让 function call 变成 100% 不出错，但能把错误集中到可校验、可重试、可审计处理的后端协议层。
