# EgoSandbox 后端开发方案 v1.1

> **文档性质**：后端开发技术方案  
> **目标读者**：后端研发、前端、产品、Prompt 设计  
> **更新日期**：2026-05-11  
> **版本说明**：本版已按 `EgoSandbox_doubao_seed_character_redesign_v1.md` 清理旧版过时和冲突内容。凡与旧方案矛盾处，一律以重设计稿为准。

---

## 1. 概述

### 1.1 产品定位

EgoSandbox 的后端目标，不是做一个“规则引擎控制的 AI 聊天器”，而是给角色模型持续提供高密度、可见性正确、关系连续的生活上下文，让 NPC 像活在微信世界里的人。

### 1.2 本文档范围

本文只保留当前后端仍然成立的设计：

| 保留 | 删除或降级 |
|------|-------------|
| 结构化 NPC 数据模型 | 以 `system_prompt` 作为人格事实源 |
| Context Builder / State Tracker / Character Runtime 三层分工 | 旧版 7 层 Prompt 细分法 |
| 用户私有关系、私有记忆、社会面信号 | `GOOD/OFF/TRIGGER` 先裁决回复 |
| Channel Feed、主动消息、延迟调度 | `BURST/COLD/IGNORE` 预设回复模式 |
| 摇一摇、推荐、联系人解锁 | 旧版内嵌的完整 YAML 角色卡正文 |
| Tool Calling 驱动非文本动作 | 文本协议模拟所有非文本动作 |

### 1.3 本次已处理掉的旧信息

以下内容已不再作为当前方案依据：

1. `MiniMax M2-her / M2.7` 作为固定主模型与固定辅助模型。
2. “主链路先做 `InteractionFit`，再做 `ResponseProfile`，最后让模型润色”的设计。
3. `user_npc_states / messages / npc_relationships` 这一套旧表命名与旧字段语义。
4. `current_preoccupations` 中夹带系统视角元话语的写法。
5. 旧版“初版 5 个 NPC 全文角色卡”作为后端实现依据的做法。

### 1.4 当前源头约束

1. 角色事实源来自结构化字段，不来自长 `system_prompt`。
2. 主私聊回复由角色模型直接判断，系统不预先强行决定热、冷、不回。
3. 社会面信息、可见性边界、时间感、关系摘要与记忆锚点必须进入主 Context。
4. 首批种子角色的具体名单和文案，不再在本文写死；以后以独立角色卡资料和数据库回填结果为准。

---

## 2. 总体架构

### 2.1 架构原则

1. **模型优先，系统降级**：模型决定“她现在怎么说”，系统只负责“她是谁、看到了什么、和你是什么关系”。
2. **结构化优先**：数据库是角色事实源，Prompt 只是运行时拼装产物。
3. **社会感优先**：比起心理学标签和阈值判断，更重要的是真实的人际网络、公共线索、时间间隔和微信语气。
4. **状态引导，不做规则引擎强控**：State Tracker 保留关系状态，但不直接裁决回复模式。
5. **只保留少量硬逻辑**：安全策略、权限边界、延迟调度、可见性过滤、数据读写。

### 2.2 整体架构

```text
前端
  聊天 / 通讯录 / 发现 / 城市漫步 / 我
        ↓↑
API 层（FastAPI）
  /chat /npc /channel /shake /profile /analytics
        ↓↑
服务层
  Context Builder
  State Tracker
  Character Runtime
  Memory Refresh
  Feed & Scheduler
        ↓↑
数据层
  PostgreSQL / Redis / 对象存储
        ↓↑
模型层
  doubao-seed-character-251128
  可配置辅助模型（总结/推荐/生成公共信号时按配置选择）
```

### 2.3 三层 Agent 分工

| 层级 | 职责 | 不能做什么 |
|------|------|------------|
| `Context Builder` | 读取结构化角色卡、关系、记忆、社会面、最近聊天，拼装主 Context | 不替角色决定“这轮必须冷淡/热情” |
| `State Tracker` | 维护关系状态、关系摘要、断点、记忆刷新触发 | 不把状态直接映射成固定话术 |
| `Character Runtime` | 调用角色模型生成下一步文本或工具调用 | 不绕过可见性边界和数据权限 |

### 2.4 模型路由

| 用途 | 模型策略 |
|------|----------|
| 核心私聊回复 | `doubao-seed-character-251128`（以控制台可用模型名为准） |
| 总结、推荐、公共信号生成 | 使用后端模型配置中的辅助模型，不在本文写死供应商与型号 |
| 状态计算、调度、过滤 | Python 服务逻辑 |

### 2.5 Context Cache 原则

只缓存**稳定前缀**，不缓存实时关系和最近聊天：

1. 可缓存：角色核心、过去事件、剧情线推荐、说话方式、输出规约、可选可见性边界。
2. 不缓存：当前时间、关系摘要、秘密状态、社会面信号、最近聊天、用户当前输入。

---

## 3. 最终数据模型

### 3.1 四层事实结构

重构后，NPC 相关事实分成四层：

1. **角色静态层**：这个人本身是谁。
2. **社会关系层**：她认识谁、如何看待谁、会从外部世界看到什么。
3. **用户私有关系层**：她和当前用户现在是什么关系。
4. **会话运行层**：这次对话刚刚发生了什么。

### 3.2 首期必须落地的表

1. `npcs`
2. `npc_secret_layers`
3. `npc_social_edges`
4. `user_npc_relationships`
5. `user_npc_memories`
6. `conversation_messages`
7. `npc_feed_posts`
8. `scheduled_npc_actions`

### 3.3 `npcs`：角色静态层（NpcCore）

`npcs` 不再只是一个扁平人设对象，而是结构化角色卡。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | uuid/text | 主键 |
| `slug` | text unique | 稳定代码名 |
| `name` | text | 展示名 |
| `age` | int | 年龄 |
| `occupation` | text | 身份/职业 |
| `role_label` | text | 例如“克制的职场前辈” |
| `core_tag_profile_json` | jsonb | 高密度多维角色标签簇，是角色核心主燃料 |
| `public_identity` | text | 别人眼中的她 |
| `background_story` | text | 原点创伤/长期底色 |
| `past_key_events_json` | jsonb | 重大过去事件 |
| `secret_profile_json` | jsonb | 隐藏动机和秘密素材，不直接等于主 Context 全量注入 |
| `true_motivation` | text | 当前阶段真正想要的东西 |
| `inner_conflict` | text | 人物矛盾 |
| `plotline_recommendations_json` | jsonb | 仅保留 5 条剧情线名称 |
| `interaction_style` | text | 微信里怎么说话 |
| `caring_style` | text | 怎么表达关心 |
| `social_presence` | text | 在公共场域给人的感觉 |
| `visual_impression` | text | 视觉气质描述 |
| `topic_profile_json` | jsonb | 喜好、边界、擅长、盲区 |
| `availability_profile_json` | jsonb | 回复时间窗和常见延迟风格 |
| `visibility_boundary_json` | jsonb nullable | 多 NPC / 公共线索场景下的认知边界 |
| `asset_profile_json` | jsonb | 头像和媒体策略，不参与人格判断 |
| `is_active` | bool | 是否启用 |
| `version` | int | 角色卡版本号 |
| `created_at` / `updated_at` | timestamptz | 时间戳 |

#### `core_tag_profile_json` 推荐结构

```json
{
  "display_tags": ["年上御姐", "职场前辈", "清冷气质", "强势爱"],
  "identity_tags": ["29岁", "互联网产品经理", "带团队"],
  "archetype_tags": ["可靠前辈", "慢热高段位", "冷面照顾型"],
  "relationship_tags": ["只对你破例", "边界感拉扯", "未确认关系"],
  "desire_tags": ["被看穿", "被偏心照顾", "晚回解释"],
  "personality_tags": ["高自控", "结果导向", "嘴硬心软"],
  "attachment_tags": ["行动型关心", "不说想念", "回避型外壳"],
  "voice_tags": ["短句", "低温", "不撒娇", "解释少但很重"],
  "search_tags": ["御姐", "年上", "职场", "清冷", "照顾型"]
}
```

### 3.4 `npc_secret_layers`：秘密层

秘密从 `npcs` 主表拆出，单独维护。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | uuid | 主键 |
| `npc_id` | uuid | 外键 |
| `sort_order` | int | 解锁顺序 |
| `dimension` | text | 家庭/事业/情感等 |
| `shadow_hint` | text | 未解锁时给模型的行为线索 |
| `full_secret` | text | 解锁后可进入 Context 的真相 |
| `unlock_rule_json` | jsonb | 解锁建议，不直接写死台词 |
| `created_at` | timestamptz | 时间戳 |

规则：

1. 未解锁时只注入 `shadow_hint`。
2. 已解锁后才能暴露 `full_secret`。
3. 即使已解锁，也不能强迫角色当场自曝。

### 3.5 `npc_social_edges`：社会关系层

用于构建“她认识谁、怎么看谁、她会从谁那里间接看到什么”。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | uuid | 主键 |
| `source_npc_id` | uuid | 认知发出方 |
| `target_npc_id` | uuid | 被认知对象 |
| `relationship_type` | text | 同事/朋友/前任/客户/认识的人 |
| `public_summary` | text | 公开印象 |
| `private_bias` | text | 私下偏见或微妙态度 |
| `visibility_level` | text | public / semi_public / private |
| `shared_context_json` | jsonb | 共同事件、共同场域、共同好友 |
| `created_at` / `updated_at` | timestamptz | 时间戳 |

### 3.6 `user_npc_relationships`：用户私有关系层

这是聊天真实性的核心状态层。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | uuid | 主键 |
| `user_id` | uuid | 用户 |
| `npc_id` | uuid | NPC |
| `relationship_stage_code` | text | 系统内部阶段码 |
| `relationship_stage_label` | text | 例如“克制的职场前辈” |
| `trust` | float | 信任 |
| `affinity` | float | 靠近/亲密倾向 |
| `tension` | float | 张力/防备 |
| `mystery` | float | 神秘感/未解感 |
| `relationship_summary` | text | 给模型看的自然语言关系摘要 |
| `last_breakpoint_summary` | text | 上次停在哪里 |
| `last_breakpoint_at` | timestamptz | 上次停住时间 |
| `last_visible_status` | text | 例如“刚开完会”“还在路上” |
| `unlocked_secret_ids_json` | jsonb | 已解锁秘密 |
| `created_at` / `updated_at` | timestamptz | 时间戳 |

约束：

1. 保留 4 维状态，但它们只是关系温度参考，不是硬编码回复路由。
2. 主 Context 优先吃 `relationship_summary`，数值是补充事实。

### 3.7 `user_npc_memories`：用户私有记忆层

这层回答两个问题：她记得你什么，她最近在挂心什么。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | uuid | 主键 |
| `user_id` | uuid | 用户 |
| `npc_id` | uuid | NPC |
| `memory_summary` | text | 中程自然语言摘要 |
| `ta_perception` | text | 她眼中的你 |
| `memory_anchors_json` | jsonb | 4-8 条长期锚点 |
| `experienced_events_json` | jsonb | 共同经历句子 |
| `current_preoccupations_json` | jsonb | NPC 最近真的在意的事 |
| `refresh_source_turn` | int | 上次刷新对应轮次 |
| `updated_at` | timestamptz | 时间戳 |

`current_preoccupations_json` 的正确语义：

- 正确：`周一要带团队过评审`、`最近在躲一个持续越界的合作方`
- 错误：`继续聊下去`、`观察你会不会展开`

### 3.8 `conversation_messages`：会话层

消息表只存“发生了什么”，不再承担人格事实存储。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | uuid | 主键 |
| `user_id` | uuid | 用户 |
| `npc_id` | uuid | NPC |
| `session_id` | uuid | 会话 |
| `sender_type` | text | `user` / `npc` / `system` |
| `content_type` | text | `text` / `image` / `system_signal` |
| `text` | text | 文本内容 |
| `media_payload_json` | jsonb | 图片等 |
| `visible_to_npc` | bool | 是否属于 NPC 可见上下文 |
| `metadata_json` | jsonb | 轻量元数据 |
| `created_at` | timestamptz | 时间戳 |

### 3.9 `npc_feed_posts`：公共信号层

这是 Context 中“她最近看到什么”的主要来源之一。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | uuid | 主键 |
| `author_npc_id` | uuid | 发帖 NPC |
| `visible_user_id` | uuid nullable | 对某用户可见或全局可见 |
| `content` | text | 动态文案 |
| `signal_summary` | text | 给 Context 用的一句摘要 |
| `content_type` | text | text/image |
| `published_at` | timestamptz | 发布时间 |
| `metadata_json` | jsonb | 点赞、评论、共同好友、图像提示等 |

### 3.10 `scheduled_npc_actions`：调度层

调度层只负责时间和动作，不负责人格。

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | uuid | 主键 |
| `user_id` | uuid | 用户 |
| `npc_id` | uuid | NPC |
| `action_type` | text | `delayed_reply` / `proactive_message` / `feed_post` |
| `scheduled_for` | timestamptz | 计划执行时间 |
| `payload_json` | jsonb | 执行参数 |
| `status` | text | queued / done / cancelled |
| `created_at` | timestamptz | 时间戳 |

### 3.11 明确废弃或降级的旧概念

| 旧概念 | 处理方式 |
|--------|----------|
| `system_prompt` | 废弃为人格主存储，只保留迁移兼容 |
| `user_npc_states` | 拆分为 `user_npc_relationships` 与 `user_npc_memories` |
| `messages.mode` | 删除“人格预裁决”语义，消息只描述发生事实 |
| `interaction_fit` | 降级为观测指标或安全辅助，不参与主回复裁决 |
| `response_hint` / `preferred_style` | 并入 `interaction_style` / `caring_style` |
| `proactive_templates` | 不再作为角色事实源 |

---

## 4. Context Builder 最终形态

### 4.1 设计目标

主 Context 必须回答清楚六件事：

1. 你是谁。
2. 你能看见什么，不能看见什么。
3. 你和这个用户现在是什么关系。
4. 你最近在意什么，外部世界发生了什么。
5. 你们刚刚聊到了哪里，隔了多久。
6. 你现在在微信里应该怎么发下一句。

### 4.2 Context Packet 三层

#### A. 稳定前缀

包含：

1. 角色核心
2. 过去事件
3. 剧情线推荐
4. 说话方式
5. 关心表达方式
6. 输出规约
7. 可选可见性边界

#### B. 动态关系层

包含：

1. 当前时间
2. 关系摘要
3. 4 维状态简表
4. `ta_perception`
5. `memory_summary`
6. `memory_anchors`
7. `current_preoccupations`
8. 秘密状态
9. 最近外部线索

#### C. 波动输入层

包含：

1. 最近 8-12 条 NPC 可见聊天
2. 用户当前输入

### 4.3 主包结构

运行时 Context 建议保持如下结构：

```text
[角色核心]
[过去发生过的事]
[适合发展的剧情线]
[说话方式]
[可见性边界（仅需要时）]
[当前社会面]
[当前关系]
[秘密状态]
[最近可见聊天]
[输出规则]
```

要求：

1. `[角色核心]` 以结构化字段和高密度标签为主，不再堆大段散文设定。
2. `[最近可见聊天]` 必须带时间感，不只拼纯文本。
3. `[输出规则]` 只约束微信说话方式和安全边界，不替角色做内容分析。

### 4.4 最近可见聊天格式

推荐格式：

```text
- 刚刚 沈昭：刚到楼下。你要是还没吃饭，我可以顺路带一份上来。
- 3分钟前 用户：我刚到楼下，还没吃
- 今天 12:14 沈昭：先把要点写出来，别在会里现想。
- 昨天 23:48 用户：我脑子还在转，睡不着。
```

时间渲染建议：

| 条件 | 显示 |
|------|------|
| 0-1 分钟 | 刚刚 |
| 1-30 分钟 | X分钟前 |
| 当天更早 | 今天 HH:MM |
| 昨天 | 昨天 HH:MM |
| 更早 | MM/DD HH:MM |

### 4.5 秘密注入规则

1. 默认不把静态秘密整段塞进主 Context。
2. 未解锁秘密只放 `shadow_hint`，表达成“她自己也解释不清的习惯/反应”。
3. 已解锁秘密才允许放 `full_secret`，但也不能强迫角色立刻自曝。

### 4.6 可见性边界规则

`visibility_boundary_json` 只在以下场景加入：

1. 当前 Context 出现共同好友或公共动态。
2. 多 NPC 之间存在有限认知差。
3. 需要严格防止角色知道用户与其他 NPC 的私聊。

单 NPC 纯私聊场景下，这一段可以不拼。

### 4.7 Tool Calling 规则

非文本动作优先走 Tool Calling，不再把它们伪装成文本协议。

推荐按场景动态暴露：

| 工具名 | 用途 |
|--------|------|
| `generate_chat_image` | 发送聊天图片 |
| `send_sticker` | 发送表情包/贴纸 |
| `send_red_packet` | 发送红包 |
| `share_contact_card` | 发送好友名片 |
| `share_post` | 分享公共动态 |
| `unlock_referral_contact` | 解锁联系人引荐 |

约束：

1. `tools` 通过 API 配置传入，不写进自然语言 Context 正文。
2. 不要每轮全量暴露所有工具。
3. 延迟多久回、是否显示正在输入、已读状态不交给角色模型主动调用。

---

## 5. 主链路与状态系统

### 5.1 主私聊链路

重构后的推荐链路：

1. 读取 `npcs`
2. 读取 `user_npc_relationships`
3. 读取 `user_npc_memories`
4. 读取 `npc_feed_posts` 与相关 `npc_social_edges`
5. 读取最近 `conversation_messages`
6. 拼一次主 Context
7. 调 `doubao-seed-character-251128`
8. 写回消息、状态、调度事件

### 5.2 State Tracker 保留什么

State Tracker 仍然保留以下责任：

1. 更新 `trust / affinity / tension / mystery`
2. 刷新 `relationship_summary`
3. 刷新 `last_breakpoint_summary`
4. 触发中程记忆刷新
5. 写入下一次可能的调度信号

### 5.3 State Tracker 不再做什么

以下旧逻辑不再作为主链路前置裁决：

1. 关键词命中驱动的 `InteractionFit -> GOOD/OFF/TRIGGER`
2. 阈值驱动的 `ResponseProfile -> BURST/COLD/IGNORE`
3. “这轮一定不回/一定热情/一定连发”的系统硬编码

如果仍需要这些概念，只允许作为：

1. 观测指标
2. 安全辅助
3. 调度层的弱提示

### 5.4 真实感行为应该放在哪

真实感仍然需要，但应归到调度层或前端表现层：

1. typing 指示器
2. 已读延迟
3. 撤回调度
4. 用户 2 秒聚合窗口
5. 主动消息时间窗

原则：

1. 这些机制可以影响节奏。
2. 这些机制不能替角色决定内容。

---

## 6. 记忆、公共信号与主动消息

### 6.1 记忆刷新

建议每 10 轮对话刷新一次中程记忆：

1. 更新 `memory_summary`
2. 覆盖式更新 `ta_perception`
3. 提炼 4-8 条 `memory_anchors_json`
4. 提炼 `experienced_events_json`
5. 更新真正生活化的 `current_preoccupations_json`

### 6.2 Channel Feed 的定位

Channel Feed 现在首先是**公共信号层**，其次才是内容分发层。

它的作用：

1. 给用户看见 NPC “在外部世界发生了什么”
2. 给 Context Builder 提供 `visible_signals`
3. 为联系人解锁、主动消息、关系推进提供公共理由

实现建议：

1. 可以批量生成，也可以事件触发生成。
2. 写入 `npc_feed_posts` 时保存对用户可见的一句 `signal_summary`。
3. 主 Context 只取少量最近且相关的公共信号，不堆满全文。

### 6.3 主动消息链路

主动消息保留，但应改成“一次轻量规划 + 一次角色生成”：

1. 输入重点放在 `current_preoccupations + last_breakpoint_summary`
2. 社会面只取 1-3 条最近相关线索
3. 执行层通过 `scheduled_npc_actions` 调度
4. 不保留双 Agent 串联的重控制架构

---

## 7. 推荐、摇一摇与联系人解锁

### 7.1 推荐系统原则

推荐仍可保留，但输出必须直接对接新数据模型：

1. 优先推荐已有 NPC。
2. 如果生成新 NPC，输出必须能直接映射到 `npcs + npc_secret_layers`。
3. 不再生成“一个长 `system_prompt` 角色”作为落库产物。

### 7.2 推荐输入与输出

推荐输入可包含：

1. 用户显式选择的标签
2. 历史互动摘要
3. 公开偏好和反馈信号
4. 已有角色池的高密度标签摘要

推荐输出至少包含：

1. 命中的已有 NPC，或新的结构化角色卡最小集
2. 匹配理由
3. 惊喜点
4. 联系人解锁或延迟接触所需的调度信息

### 7.3 摇一摇

摇一摇保留，但不再绑死旧模型和旧字段：

1. 入口仍在通讯录。
2. 每日次数限制仍可保留。
3. 匹配逻辑读取现有角色池和轻量画像，不参与主私聊内容裁决。
4. “打招呼”后直接创建 `user_npc_relationships`，进入正常私聊链路。

---

## 8. API 设计

### 8.1 核心接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/chat` | POST | 发送消息，SSE 流式返回 |
| `/api/chat/history` | GET | 获取最近对话历史 |
| `/api/npcs` | GET | 获取用户可见 NPC 列表 |
| `/api/npcs/:id` | GET | 获取 NPC 基础资料 |
| `/api/npcs/:id/profile` | GET | 获取关系档案 |
| `/api/channel/feed` | GET | 获取公共信号流 |
| `/api/shake/match` | POST | 摇一摇匹配 |
| `/api/shake/skip` | POST | 换一个人 |
| `/api/initiative/check` | GET | 检查主动消息 |
| `/api/analytics/events` | POST | 上报行为事件 |

### 8.2 聊天接口建议

请求：

```json
{
  "npc_id": "uuid",
  "message": "用户输入文本",
  "client_timestamp": 1234567890
}
```

SSE 事件建议：

```text
event: typing
data: {"status":"started","estimated_duration_ms":1800}

event: tool_call
data: {"tool":"send_sticker","status":"started"}

event: message_complete
data: {
  "message_id":"uuid",
  "content_type":"text",
  "text":"先吃饭。别空着肚子想。",
  "created_at":"2026-05-11T22:14:03+08:00"
}

event: state_patch
data: {
  "relationship_stage_label":"克制的职场前辈",
  "relationship_summary":"她已经开始把偏心包装成前辈式照看，但还不愿承认这是私人关心。",
  "trust":0.50,
  "affinity":0.46,
  "tension":0.35,
  "mystery":0.54
}
```

不再默认返回这些旧字段：

1. `interaction_fit`
2. `behavior_mode`
3. `voiceover`
4. `action_tags`
5. 用文本协议伪装的非文本动作

### 8.3 资料与关系接口

`/api/npcs/:id/profile` 建议返回：

1. `relationship_stage_label`
2. `relationship_summary`
3. `ta_perception`
4. `memory_anchors`
5. 已解锁秘密摘要
6. 最近公共信号摘要

---

## 9. 迁移路径

### 9.1 Phase 1：先加结构，不切主链路

1. 新增 `npc_social_edges`
2. 新增 `user_npc_relationships`
3. 新增 `user_npc_memories`
4. 旧 `system_prompt` 仅保留兼容
5. 编写回填脚本，把旧人设拆进新结构

### 9.2 Phase 2：新 Context Builder 灰度上线

1. 新旧 Context Builder 并存
2. 只在灰度 NPC 或灰度用户上启用
3. 日志只打字段命中、token、耗时，不打完整 prompt

### 9.3 Phase 3：拆掉旧规则层

1. 下线 `InteractionFit -> ResponseProfile` 的主裁决地位
2. 把旧 `system_prompt` 从人格主数据中退场
3. 保留最小调度层和安全辅助层

### 9.4 Phase 4：上 Context Cache

1. 缓存稳定前缀
2. 保持动态关系层和最近聊天实时拼装
3. 用角色卡版本号驱动 cache 失效

---

## 10. 日志与验收

### 10.1 日志要求

必须打印：

1. 状态变更前后值
2. LLM 调用耗时
3. Token 消耗
4. 错误堆栈

禁止打印：

1. 完整 prompt
2. 完整对话历史
3. 隐私敏感原文批量落盘

### 10.2 数据结构验收

1. NPC 主角色信息不再依赖 `system_prompt`
2. 用户私有关系与记忆分层清楚
3. 社会关系可独立查询
4. `current_preoccupations_json` 不再出现系统味元话语

### 10.3 回复效果验收

1. 回复更像活在微信世界里的具体人物
2. 能利用最近外部线索和时间间隔
3. 关心模式与 `caring_style` 一致
4. 不再机械依赖 `GOOD/OFF/TRIGGER`
5. 非文本动作优先通过 Tool Calling 触发

### 10.4 工程验收

1. 主回复链路只保留一次主模型调用
2. 前置强规则显著减少
3. Context 前缀可以独立缓存
4. `tools` 按场景动态暴露
5. 旧版内嵌角色卡不再作为后端主文档事实源

---

## 11. 最终结论

清理完旧版冲突后，当前后端方案已经从：

> 系统先决定回复风格，模型只负责润色

切换为：

> 系统提供高密度结构化生活上下文，角色模型自己决定她此刻怎么说

这才是当前 EgoSandbox 私聊链路、数据模型和调度体系的一致口径。
