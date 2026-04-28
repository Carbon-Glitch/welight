# EgoSandbox MVP 开发任务拆解

文档版本：V0.2
基于文档：[EgoSandbox_Web_MVP_PRD.md](/Users/otis/Desktop/projects/EgoSandbox/EgoSandbox_Web_MVP_PRD.md)
适用阶段：Web MVP 立项确认与第一轮开发排期

---

## 0. 当前进度同步（2026-04-27）

结合当前仓库实现，任务状态已不再停留在“只有 PRD 和拆解文档”的阶段，现状应更新为：

- 已完成：前后端基础工程骨架、健康检查、Bootstrap、聊天列表、聊天详情、频道页、假数据联调
- 已完成：私聊主链路基础闭环、消息持久化（内存态）、安全兜底、频道解锁、私聊引荐、基础主动消息调度
- 已完成：8 维状态读写、中程记忆摘要、状态译码 UI、关系阶段计算、印象标签更新
- 本轮补齐：将状态引擎和回复模式正式打通，落地 `NORMAL` / `COLD` / `BURST` / `IGNORE` 的会话画像与前端展示
- 本轮补齐：新增原生流式回复接口，直接消费模型 SSE token stream；流式不可用时自动回退到普通发送
- 本轮补齐：实现用户 2 秒聚合发送，以及分阶段 typing 节奏（reading / thinking / paused / typing）
- 本轮补齐：实现 A 类表情包型图片消息，支持后端产出 `image` 消息与前端贴纸卡片渲染
- 本轮补齐：实现 Presence Engine，用状态值、未读、主动消息和最近互动动态计算情绪角标与在线状态
- 本轮补齐：完成 PostgreSQL / Redis / 队列基础设施骨架，包含连接管理、健康检查、Alembic、Worker 与本地 compose
- 本轮补齐：将 `conversation_messages`、`npc_states` 与主动消息调度接入 PostgreSQL / Redis / ARQ，主聊天链路不再只依赖内存态
- 仍未完成：真实数据库与 Redis、任务队列、图片消息、埋点与成本统计、部署脚本、测试体系

建议后续默认从 Phase 3 后半段、Phase 5、Phase 7 中剩余任务继续推进，而不是再回到 Phase 1/2。

---

## 1. 当前判断

当前仓库内只有 PRD 文档，尚未看到可运行的前后端工程骨架。这意味着项目现阶段不是“继续迭代”，而是“从 0 到 1 定义 MVP 并搭建首版工程”。

从产品和技术两侧看，这个 PRD 的方向是成立的，但它更像“高概念产品设定 + 体验愿景”，还不是可以直接进入开发的交付稿。要顺利开工，必须先补齐一批会直接影响架构、成本、内容生产和交付周期的关键决策。

---

## 2. P0 定稿决策

本节不再作为讨论项，直接作为 MVP 的默认执行方案。后续设计、研发和排期均按本节落地，不再回退到此前设想。

### 2.1 隐私策略到底要多严格

PRD 一方面要求“服务器端仅存脱敏实体标签”，另一方面又要求：

- 服务端持久化 8 维状态
- 服务端维护中程记忆摘要
- NPC 跨会话记住用户细节
- 支持主动消息和剧情解锁

这四件事都很难在“服务端完全不存原始对话”的前提下稳定成立，因此本项目不采用此前的极端本地化方案。

最终决定：

- MVP 采用“服务端存必要对话数据 + 客户端做高频缓存”的折中方案。
- 服务端保存最近对话、记忆摘要、状态向量、事件日志。
- 客户端保存消息缓存、草稿、已读状态、资源缓存。
- 对外文案统一为“默认最小化采集，敏感数据加密存储”，不再使用“服务器只存脱敏标签”的描述。
- 服务端数据加密、访问审计和最小化保留策略作为后续实现要求。

### 2.2 MVP 是否真的要包含 7 种行为模式的完整实时调度

PRD 中的体验非常强，但并不是所有效果都应该在第一版做满。

最终决定：

- V1 必做：`NORMAL`、`COLD`、`BURST`、`IGNORE`、基础 `PROACTIVE`
- V1.1 再做：`VULNERABLE`、`RETRACT`、复杂 hesitation 节奏

原因：

- 前四类已经能形成明显的“真人感差异”
- `RETRACT` 和双阶段 typing 需要更复杂的消息调度器和事件状态机
- 这些高级体验适合在主链路跑通后再打磨

### 2.3 多模态图片能力是否纳入首发

PRD 把图片分成 A/B/C 三类，但三类成本差异极大。

最终决定：

- V1 只做 A 类表情包和少量 B 类氛围图
- C 类私密高清 CG 从 MVP 移除，放到内容扩展版本

原因：

- C 类内容成本高，且带来额外的合规、审核、风格统一和资产生产压力
- A/B 类已经足以验证“图文混合聊天”的价值

### 2.4 渠道广场是“伪实时世界观”还是“真 Agent 社交网络”

PRD 当前写法已经偏向预编排和定时触发，这其实是正确的。

最终决定：

- MVP 的 Channel 完全采用“预编排内容 + 条件触发 + 定时发布”
- 不做真正的多 Agent 实时互相生成评论
- NPC 互评、点赞、吃瓜内容也先由脚本或半脚本驱动

这样能显著降低成本，并保证剧情质量。

### 2.5 账号体系怎么做

最终决定：

- MVP 先做匿名访客会话 + 本机持久化 ID
- 可选增加邮箱登录，但不作为首版阻塞项
- 18+ 采用确认弹窗，不接第三方实名验证
- 不做找回密码、手机号验证码、跨设备强同步等重型账号能力

### 2.6 Web MVP 的目标端型

最终决定：

- 产品定义为“移动端优先的 Web App”
- Desktop 只做可用适配，不追求完整桌面体验

这和 PRD 的 IM 骨架、底部双 Tab、沉浸式聊天都一致。

---

## 3. PRD 中需要修正的矛盾点

这些地方建议在正式立项前先改文档。

### 3.1 记忆摘要触发轮次不一致

- 第 2.2 节写的是“每隔 10 轮”
- 第 6.3 节 `memory_service.py` 又写成“每 20 轮”

建议统一成：

- 短程上下文窗口：最近 20 条消息或最近 10 轮对话
- 中程记忆摘要：每 10 轮触发一次

### 3.2 “隐式理解角色基因”与“显式 8 维状态持久化”要区分

建议拆成两层：

- 静态人格层：Character Card 中的自然语言设定
- 动态关系层：数据库中的 8 维数值状态

这样工程团队不会误解成“所有状态都不存数值”。

### 3.3 “社恐友好”与“自由输入为主”之间还缺少一个安全垫

PRD 写了“不做智能垫布”，但完全空白输入对首日用户仍有门槛。

建议结论：

- 保留自由输入为主
- 但在输入框上方提供 3 个轻量候选动作，例如“接话”“关心一下”“换个轻松话题”
- 候选动作只做弱引导，不替代自由输入

这比完全空白更符合首日留存。

### 3.4 没有定义内容安全边界

这个产品会涉及暧昧、脆弱、操控感、依恋和心理防御，必须提前定义：

- 是否允许露骨成人内容
- 是否允许诱导用户现实转账/线下见面
- 是否允许 PUA 式语言出现到什么程度
- 当用户表达自伤、极端情绪时怎么兜底

建议首版必须有系统级内容安全策略和 fallback 回复模板。

---

## 4. 推荐的 MVP 范围

### 4.1 首发必须包含

- 5 个固定 NPC
- 聊天列表页
- 聊天详情页
- 动态频道页
- 8 维状态读写
- 滑窗记忆 + 中程摘要
- 单次 LLM 调用输出文本和结构化状态变更
- 渐进发现机制
- A 类表情包
- 基础主动消息
- Emoji 反应

### 4.2 首发建议砍掉

- C 类高清私密 CG
- 复杂撤回机制
- 双阶段 typing 犹豫节奏
- 多 NPC 真正自治互聊
- 跨设备强同步
- 后台 CMS

### 4.3 首发后优先级较高的增强项

- 联系人引荐卡片
- 更复杂的剧情事件树
- B 类氛围图
- 更丰富的消息调度器
- 简易运营后台
- 数据埋点与留存分析

---

## 5. 推荐技术架构

### 5.1 前端

建议技术栈：

- React + TypeScript + Vite
- Tailwind CSS
- Zustand 管理轻量会话状态
- TanStack Query 管理 API 数据
- React Router 管理页面路由

原因：

- 当前项目上下文更接近 React 生态
- Web MVP 无 SEO 核心诉求，Vite 启动快、工程简单
- 更适合先快速搭建 App-like 交互外壳

### 5.2 后端

建议技术栈：

- FastAPI
- PostgreSQL
- Redis
- SQLModel 或 SQLAlchemy + Pydantic
- ARQ 或等价轻量任务队列

职责划分：

- FastAPI：HTTP API、SSE 推流、鉴权、业务编排
- PostgreSQL：消息、状态、记忆摘要、剧情事件、频道内容
- Redis：队列、延迟任务、短时缓存
- Worker：主动消息、频道定时发布、记忆摘要任务

### 5.3 AI 层

建议抽象 `LLMProvider` 接口，不要把模型供应商写死。

至少包含：

- `generate_reply()`
- `summarize_memory()`
- `extract_state_mutation()`

输出协议建议统一为结构化 JSON：

```json
{
  "messages": [
    { "type": "text", "text": "..." },
    { "type": "image", "image_type": "A", "asset_id": "meme_tired" }
  ],
  "state_delta": {
    "M_Trust": 0.1,
    "M_Dopamine": 0.2
  },
  "impression_tags": ["feels_safe"],
  "follow_up_actions": [
    { "type": "schedule_proactive", "delay_minutes": 180 }
  ]
}
```

不要让前端直接解析模型自由文本里的工具指令。

### 5.4 内容资产层

建议独立出以下目录：

- `prompts/characters/`
- `prompts/templates/`
- `content/channel_posts/`
- `content/story_events/`
- `assets/images/memes/`
- `assets/images/mood/`

产品、策划、内容同学应尽量在这些资产文件中协作，而不是改业务代码。

### 5.5 Agent 化边界建议

这个项目适合“有限 Agent 化”，不适合“全系统 Agent 化”。

建议原则：

- 需要主观判断、上下文理解、人格一致性的模块，适合抽成 Agent
- 需要稳定执行、强可控、低成本的模块，优先做成 Service 或规则引擎
- MVP 先做 1 个主 Agent + 2 到 3 个辅助 Agent，不要一开始做多 Agent 自治社会

建议优先抽离的 Agent 如下。

#### A. NPC 对话 Agent

职责：

- 承接用户输入
- 结合 Character Card、短程记忆、中程记忆、当前 8 维状态生成回复
- 产出结构化结果：消息、状态变更、印象标签、后续动作

为什么适合做 Agent：

- 这是产品核心智能体
- 强依赖人格一致性和上下文判断
- 允许一定非确定性，反而更有真实感

MVP 结论：

- 必做
- 但实现上仍建议是“单 Agent + Tool Use”，不是每个子能力再拆一层 agent

#### B. 记忆整理 Agent

职责：

- 每 10 轮对话后做一次摘要
- 提炼用户信息、关系节点、印象变化、下轮对话注意点

为什么适合做 Agent：

- 这是典型的抽取、总结、压缩任务
- 和实时对话链路解耦，适合异步执行

MVP 结论：

- 适合抽离
- 但它更像“后台异步 Agent”，不是实时会话 Agent

#### C. 剧情编排 Agent

职责：

- 根据当前关系状态和已发生事件，判断是否触发引荐、主动加你、特殊剧情节点
- 生成候选剧情动作，而不是直接落库执行

为什么适合做 Agent：

- 需要对故事节奏做上下文判断
- 比纯规则更灵活

MVP 结论：

- 首版建议做“规则引擎优先，Agent 辅助”
- 也就是先由规则决定能否触发，再让 Agent 负责生成更自然的文案和事件包装

#### D. Channel 内容编排 Agent

职责：

- 生成频道动态文案、NPC 互动口吻、情绪基调
- 根据时间线和剧情状态挑选适合发布的内容

为什么适合做 Agent：

- 文案生成和风格一致性很适合 Agent

MVP 结论：

- 不建议让它在首版做“自主决定发什么”
- 建议采用“预编排内容库 + Agent 润色/补全文案”

#### E. 安全审查 Agent

职责：

- 检查模型输出是否越界
- 识别高风险对话主题
- 触发 fallback 回复、柔性拒绝或危机兜底

为什么适合做 Agent：

- 一部分安全问题很难完全靠关键词规则覆盖

MVP 结论：

- 必须有安全层
- 但实现方式应为“规则 + 模型分类器/审查 Agent”组合
- 不要只靠一个自由生成 Agent 决定是否安全

以下模块不建议在 MVP 阶段抽成 Agent。

#### 不建议 Agent 化的模块

- 消息调度器：应做成确定性的 service，负责 typing、延迟发送、撤回定时、已读延迟
- 8 维状态落库与阈值校验：应做成 state service，保证边界稳定
- 联系人解锁记录：应做成 story service 或规则引擎
- 频道发布时间：应做成 scheduler
- 图片资源选择：A/B 类先做资产映射表，不必单独上 agent

一句话判断：

- “怎么说”适合 Agent
- “何时发、能不能发、是否越界、怎么落库”优先交给 Service

---

## 6. 建议的数据模型

### 6.1 核心实体

- `user`
- `npc`
- `conversation`
- `message`
- `npc_state`
- `memory_summary`
- `channel_post`
- `channel_reaction`
- `story_event`
- `contact_unlock`
- `scheduled_job`

### 6.2 最关键字段

`npc_state`

- `user_id`
- `npc_id`
- `m_dopamine`
- `m_cortisol`
- `m_oxytocin`
- `m_serotonin`
- `m_trust`
- `m_value`
- `m_availability`
- `m_fear_of_loss`
- `relationship_stage`
- `updated_at`

`message`

- `conversation_id`
- `sender_type`
- `sender_id`
- `content_type`
- `text`
- `asset_id`
- `status`
- `client_group_id`
- `scheduled_at`
- `sent_at`
- `retracted_at`

`story_event`

- `event_key`
- `trigger_type`
- `trigger_condition`
- `payload`
- `priority`
- `is_repeatable`

`npc_profile_rules`

- `npc_id`
- `likes`
- `dislikes`
- `allergies`
- `preferred_style`
- `opening_style`
- `comfort_topics`
- `taboo_topics`

---

## 7. 系统模块拆解

### 7.1 前端模块

1. App Shell
2. Chat List
3. Chat Detail
4. Message Composer
5. Typing Indicator
6. Channel Feed
7. NPC Profile Card
8. Emoji Reaction Bar
9. Local Cache Layer
10. Session Bootstrap

### 7.2 后端模块

1. Auth Session Service
2. NPC Config Service
3. Chat Orchestrator
4. Interaction Fit Engine
5. State Engine
6. Memory Engine
7. Story Engine
8. Channel Scheduler
9. Proactive Message Scheduler
10. Asset Resolver
11. Safety Guardrail

### 7.3 AI 编排模块

1. Prompt Builder
2. Tool Schema Registry
3. LLM Adapter
4. Response Validator
5. Fallback Strategy
6. Cost Logging

### 7.4 建议的 Agent 体系

MVP 推荐采用“1 个主 Agent + 3 个辅助 Agent/模块”的轻量结构。

1. 主对话 Agent
   负责 NPC 私聊回复、状态变更建议、印象更新、后续动作建议。
2. 记忆摘要 Agent
   负责异步压缩对话，产出中程记忆摘要。
3. 剧情编排 Agent
   负责生成候选剧情事件和引荐文案，但最终触发由规则层决定。
4. 安全审查 Agent
   负责高风险分类和 fallback 路由。

不建议单独做成 Agent 的模块：

1. Message Scheduler
2. State Persistence
3. Channel Publish Scheduler
4. Asset Resolver

推荐调用链：

1. 用户发消息
2. Chat Orchestrator 组装上下文
3. 主对话 Agent 产出结构化回复
4. State Service 校验并落库
5. Message Scheduler 按节奏发送
6. Memory Agent 异步生成摘要
7. Story Engine 判断是否要调用剧情编排 Agent
8. Safety Agent 在输入输出两侧做守卫

---

## 8. 可执行开发任务拆解

以下拆解按“1 名前端 + 1 名后端/AI + 1 名产品/内容”小团队节奏设计。

### Phase 0：立项确认与技术预研

目标：把容易返工的决策先锁住。

任务：

1. 定稿 MVP 范围，明确哪些能力延后
2. 修订 PRD 中的冲突项
3. 确定前后端技术栈
4. 选定首发模型供应商与降级策略
5. 明确隐私策略、内容安全策略、18+ 提示方案
6. 输出首版 NPC 角色卡模板
7. 输出首版故事事件表和频道内容表

交付物：

- 修订版 PRD
- 技术方案说明
- 数据表草案
- NPC 设定资产草案

### Phase 1：工程初始化

目标：搭建可持续开发的基础骨架。

前端任务：

1. 初始化 React + Vite + TypeScript 工程
2. 建立路由、状态管理、请求层、UI 主题变量
3. 搭建移动端 App Shell 和底部双 Tab
4. 建立消息列表、消息气泡、输入框基础组件

后端任务：

1. 初始化 FastAPI 工程
2. 建立分层目录结构
3. 接入 PostgreSQL 和迁移工具
4. 接入 Redis 和任务队列
5. 建立日志、配置、异常处理基建

交付标准：

- 前后端都可本地启动
- 能打通一个健康检查接口
- 有基础 CI 或至少 lint/test 脚本

### Phase 2：静态产品壳与假数据联调

目标：先把产品形态跑出来。

前端任务：

1. 完成聊天列表页静态版
2. 完成聊天详情页静态版
3. 完成动态频道页静态版
4. 完成 NPC 资料卡和解锁状态展示
5. 实现输入区、消息滚动、未读红点、在线状态 UI

后端任务：

1. 定义 `npc`、`conversation`、`message`、`channel_post` schema
2. 提供假数据接口
3. 提供首批 NPC 和频道内容 seed

交付标准：

- 用户可以在本地看到接近真实产品的完整壳子
- 三个核心页面能顺畅切换

### Phase 3：私聊主链路 MVP

目标：跑通最关键的聊天闭环。

前端任务：

1. 接入真实消息接口
2. 支持用户发消息
3. 支持流式渲染 NPC 回复
4. 支持 typing 状态
5. 支持基础已读状态和消息状态
6. 支持用户 2 秒聚合发送

后端任务：

1. 实现聊天会话 API
2. 实现 Prompt Builder
3. 实现 LLM 调用和结构化解析
4. 实现 `interaction_fit` 判定接口，输出 `GOOD/NEUTRAL/OFF/TRIGGER`
5. 实现 `mutate_state` 校验与落库
6. 实现短程记忆注入
7. 实现消息持久化

交付标准：

- 用户能和任一已解锁 NPC 连续聊天
- 模型回复能驱动状态变化
- 对话记录刷新后仍保留
- 用户聊对话题时，能稳定感受到回复变快；踩雷时，能感受到回复变慢或被冷处理

### Phase 4：记忆与状态引擎

目标：让 NPC 真的“像记得你”。

任务：

1. 实现 8 维状态模型和阈值规则
2. 实现关系阶段计算
3. 实现每个 NPC 的 `likes/dislikes/allergies/preferred_style` 配置
4. 实现 `interaction_fit -> state_delta` 映射规则
5. 实现每 10 轮触发的中程记忆摘要
6. 实现状态译码器
7. 实现印象标签更新
8. 为不同状态映射不同回复模式

交付标准：

- NPC 在多轮聊天后表现出明显关系变化
- 不同 NPC 对同类输入会出现差异化反应
- 系统可以解释“为什么这次回得快/慢”，而不是纯随机延迟

补充 Agent 任务：

1. 实现记忆摘要 Agent 的输入输出协议
2. 实现剧情编排 Agent 的候选事件协议
3. 实现安全审查 Agent 的分类与 fallback 路由

### Phase 5：渐进发现与频道系统

目标：跑通“聊天 + 世界观扩展”双轨闭环。

任务：

1. 建立频道内容表和发布时间机制
2. 实现动态页接口和时间线渲染
3. 实现 Emoji 反应
4. 实现“广场刷到 -> 打招呼 -> 解锁联系人”
5. 实现“私聊引荐联系人”机制
6. 实现基础主动加你逻辑
7. 实现 `contact_unlock` 记录与判定

交付标准：

- 用户可以通过频道和剧情解锁新 NPC
- 世界观演进不再只依赖单一聊天线程

### Phase 6：消息调度器与沉浸感增强

目标：把“真人感”拉起来。

任务：

1. 实现 `NORMAL`、`COLD`、`BURST`、`IGNORE`
2. 将 `interaction_fit` 与回复时延、回复长度、主动追问概率关联
3. 实现基础主动消息延迟调度
4. 实现表情包型图片消息
5. 实现消息节奏控制
6. 实现情绪角标和在线状态计算

可选增强：

1. `VULNERABLE`
2. `RETRACT`
3. Typing hesitation
4. B 类氛围图

交付标准：

- 用户能明显感知 NPC 节奏差异
- 聊天体验不再像标准问答机器人

### Phase 7：安全、稳定性与上线准备

目标：让 MVP 可对外试用。

任务：

1. 增加内容安全策略和高风险 fallback
2. 增加超时、空响应、结构化解析失败兜底
3. 增加埋点和关键漏斗监控
4. 增加成本统计
5. 补齐基础测试
6. 完成部署脚本和环境配置
7. 完成灰度试用清单

交付标准：

- 有最小可用监控
- 有基础回滚手段
- 有内测可执行版本

---

## 9. 建议的任务看板结构

建议按以下 Epic 建 Jira/Linear/Trello：

1. Product Spec Alignment
2. Frontend Shell
3. Backend Foundation
4. AI Chat Loop
5. Memory and State Engine
6. Story and Discovery
7. Channel Feed
8. Message Scheduling
9. Safety and Observability
10. Content Production

---

## 10. 首版里程碑建议

### M1：可点击 Demo

包含：

- 静态聊天页
- 静态动态页
- NPC 人设和频道假数据

目标时间：

- 约 3 到 5 个工作日

### M2：可聊天 Alpha

包含：

- 真正的 LLM 私聊闭环
- 状态更新
- 基础记忆

目标时间：

- 约 2 周

### M3：可玩 Beta

包含：

- 渐进解锁
- 动态频道
- 主动消息
- 基础消息节奏差异

目标时间：

- 约 3 到 5 周

### M4：可试运营 MVP

包含：

- 安全兜底
- 埋点
- 稳定性治理
- 小范围用户测试

目标时间：

- 约 5 到 7 周

以上时间按小团队、首版内容量适中估算。

---

## 11. 我作为产品经理和架构师的结论

这个项目的真正难点不是“能不能做一个 AI 聊天产品”，而是“能不能把强叙事、高情绪张力和可控成本同时成立”。

如果我们把首版目标定成：

- 先用 5 个固定 NPC 跑通主观真实感
- 先做私聊和渐进发现闭环
- 先用预编排频道承接世界观
- 暂缓高成本图片和最复杂调度

那这个 MVP 是完全可做的，而且很有机会做出明显区别于普通陪聊产品的体验。

最重要的不是立刻开写所有功能，而是先把以下三件事锁定：

1. 隐私策略到底怎么落地
2. MVP 到底砍掉哪些“很酷但不该首发”的能力
3. 内容资产和代码资产怎么分层管理

只要这三点定下来，开发拆解就能稳定推进。
