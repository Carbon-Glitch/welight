# NPC 单模型聊天 Agent 设计

## 目标

单模型模式不是“关闭军师后继续使用旧 NPC context”，而是一条独立聊天链路。

它用一个聊天 agent 同时完成策略判断、角色表达、连发编排和工具选择，适合测试 `doubao-seed-2-0-pro-260215`、OpenRouter 上的 `deepseek/deepseek-v4-pro` 等更通用、更容易结构化输出的模型。

## 与双模型模式的边界

| 模式 | 职责拆分 | 聊天模型输入 | 工具口径 |
| --- | --- | --- | --- |
| 双模型 | 军师生成 `[下一步建议]`，NPC 角色模型执行 | 角色卡、用户资料、短期记忆、你眼中的用户、你的记忆、下一步建议 | 主回复模型读取军师建议后决定是否调用工具 |
| 单模型 | 一个 agent 同时做策略和回复 | 单模型专属 context，不包含 `[下一步建议]`，不再重复写 `[可用动作]` | 单模型专属工具 schema，默认不使用工具，必要时稀疏调用 |

控制台字段：

- `聊天链路 = 双模型`：沿用军师 + NPC 回复模型。
- `聊天链路 = 单模型`：跳过军师，只调用聊天模型。
- `聊天模型`：单模型模式下就是这个 agent 的模型，可切到 Doubao / OpenRouter / MiniMax / Grok。
- `后台模型`：仍保留给记忆刷新、NPC 生成、朋友圈生成等后台任务，不参与单模型聊天军师分析。

## 单模型运行流程

```mermaid
sequenceDiagram
    autonumber
    participant U as 真实用户
    participant F as 前端聊天界面
    participant B as 后端 chat service
    participant A as 单模型聊天 agent
    participant S as 会话/消息存储

    U->>F: 发消息
    F->>B: 发送消息 / stream 请求
    B->>S: 落库用户消息
    B->>B: 聚合上一条 NPC 回复后的连续用户文本
    B->>B: 拼装单模型专属 context
    B->>A: 调用聊天模型，要求输出结构化回合计划
    A-->>B: 返回 MD_JSON/Pydantic 可校验的本轮计划
    B->>B: 从 items 数组取出 1-5 条最终气泡/动作
    B->>B: 执行可选工具调用
    B->>S: 落库 NPC 回复与非文本消息
    B-->>F: typing_start / reply_delta / reply_message / final
    F-->>U: 顶部栏显示“对方正在输入...”
```

## 输出协议

单模型暂时保留 `MD_JSON + Pydantic` 结构化计划链路。模型需要返回本轮计划：

```json
{
  "items": [
    {"class": "text", "text": "第一条", "delay_ms": 0},
    {"class": "sticker", "sticker_query": "轻轻叹气", "sticker_tone": "teasing", "delay_ms": 1200}
  ],
  "reply_mode": "multi_bubble"
}
```

后端按 `items` 顺序落库文本气泡、图片、表情包、红包等可见消息，最多取 5 条。这样模型可以稳定实现“短句接住 + 第二条推进 + 偶尔长段落”的真实连发效果。

非文本动作会被后端转换成真实工具调用并执行，例如图片、表情或红包。默认不使用工具；工具必须稀疏，避免每轮都配图或发表情。

保留旧版 `{"messages":[...]}` / `tool_actions` 解析作为兜底，但推荐链路是 `items` 结构化计划。

## 单模型 Context 结构

单模型 context 按以下顺序拼接：

1. `[你的完整角色卡]`
   只保留核心角色信息：名字、年龄、性别、身份、角色标签、公开身份、背景故事、社交存在感、视觉印象、真实动机、内在冲突、秘密画像、过去关键事件、边界设定。
2. `[输出规范]`
   来自 `server/prompts/chat/single_agent_chat.txt`，只保留短而硬的输出契约。
3. `[思维链方式]`
   根据 NPC 性别和聊天对象性别读取对应策略 prompt，并只作为内在回复策略准则：
   - 同性：`server/prompts/chat/同性聊天军师.txt`
   - 异性且 NPC 为女：`server/prompts/chat/女npc两性军师.txt`
   - 异性且 NPC 为男：`server/prompts/chat/男npc两性军师.txt`
4. `[聊天对象资料]`
5. `[朋友圈/聊天短期记忆]`
6. `[你眼中的用户]`
7. `[你的记忆]`

`[最近可见聊天]` 和 `[最新聊天对象消息]` 不再写入单模型 system context，避免和 Chat API 的 `messages` 历史重复。`[可用动作]` 也不写入文本 context，避免重复提示导致模型过度发图、发表情或发红包。

单模型 context 的窗口规则：

- Chat API 的 `messages` 保留最近 25 轮历史消息；system context 不再重复拼聊天原文。
- `[你的记忆]` 展示最近 10 条记忆摘要。
- 记忆仍按每 10 个用户回合触发一次刷新摘要。
- 摘要必须由后台模型读取本次刷新区间的完整聊天后智能提取；如果后台模型不可用，本轮不写入新的记忆摘要，禁止用代码截断最近消息伪造摘要。
- 目标效果是旧对话依赖摘要、近期对话保留原文，例如聊到 37 轮时，理想形态是旧区间摘要承接长期连续性，最近 21-37 轮尽量保留原文用于本轮回复判断。

## Doubao Seed 2.0 Pro 参数

单模型链路针对 `doubao-seed-2-0-pro-260215` 增加了更适合聊天编排的默认参数：

- `single_agent_chat_temperature = 0.85`
- `single_agent_chat_top_p = 0.9`
- `single_agent_chat_reasoning_effort = ""`（默认关闭；DeepSeek V4 Flash 如需开启只能使用 high / xhigh）
- `doubao_thinking = enabled`：明确开启 Doubao 思考模式，不再使用 auto。
- `doubao_max_output_tokens = 1200`：给多气泡、小作文和工具计划留足输出空间。
- `doubao_top_p = 0.8`：双模型/普通 Doubao 聊天默认值；单模型会用上面的 `single_agent_chat_top_p` 覆盖。
- `doubao_frequency_penalty = 0.0`：不额外压低口癖和重复句式，保留角色说话习惯。
- `doubao_presence_penalty = 0.35`：更明确鼓励推进新信息，避免只原地接话。
- 表情包执行层限制为相邻两轮最多 1 个，避免单 agent 高频发表情破坏微信真实感。
- `doubao_parallel_tool_calls = false`：聊天回合通常只需要一个稀疏非文本动作，避免同轮过度调用工具。

OpenRouter 聊天模型也走同一套结构化计划链路，并补齐对应采样参数：

- `openrouter_max_output_tokens = 1000`
- `openrouter_top_p = 0.8`：OpenRouter 默认值；单模型会用 `single_agent_chat_top_p` 覆盖。
- `openrouter_frequency_penalty = 0.2`
- `openrouter_presence_penalty = 0.1`
- `openrouter_parallel_tool_calls = false`

## 开发者预览

聊天窗口右上角“开发者预览”中的 `NPC 上下文` 会根据当前控制台模式显示实际送给聊天模型的 context。

单模型模式下，预览显示的是单模型专属 context；不会显示军师上下文 tab，也不会出现 `[下一步建议]`。
