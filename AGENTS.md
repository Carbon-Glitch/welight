# EgoSandbox 开发规范

> 给开发者和AI看的唯一规则文档。1000字以内，只说必须遵守的。

---

## 1. 架构铁律

**状态更新引导，不要规则引擎强制**
- 所有NPC行为决策必须由llm根据`narrative_state`自己判断
- 禁止写`if trust > 50: send("我喜欢你")`这种硬编码
- 允许的系统层硬编码只有两个：80/20路径选择、延迟接触调度（Redis队列）
- 新增行为前问自己：这是该让LLM自己决定的吗？

**模块解耦**
- Context Builder / State Tracker / M2-her 三层Agent严格分离，不能互相穿透调用
- 前端按Tab解耦：聊天/通讯录/发现/城市漫步/我，各Tab独立路由+独立状态管理
- 后端按领域解耦：npc/chat/explore/blindbox/channel，各模块独立service+独立schema
- 禁止跨模块直接操作数据库表

---

## 2. 代码规范

**高信噪比日志**
- 禁止打印原始prompt全文（泄prompt+浪费IO）
- 禁止打印完整对话历史
- 必须打印：状态变更（旧值→新值）、LLM调用耗时、Token消耗、错误堆栈
- 日志格式：`[TIME] [MODULE] [LEVEL] key=value | key=value`

**Prompt管理**
- 所有prompt必须放在`prompts/`目录，按模块分子目录
- prompt文件名即用途，禁止`prompt_v1.txt`这种命名
- prompt修改必须同步更新对应注释文档，禁止代码和prompt不同步
- 禁止在代码里硬编码prompt字符串（除系统启动时的极简fallback）

**类型安全**
- Python全项目用Pydantic模型做输入输出校验
- 前端TypeScript，any类型需要写注释说明为什么
- API接口变更必须同步更新前后端类型定义

---

## 3. AI协作规则

**给AI的上下文必须包含**
- 当前修改涉及哪个模块（chat/explore/npc/etc）
- 该模块的Pydantic模型定义
- 相关prompt文件路径（不贴全文，贴路径）
- 不能做什么（参考本文件第1节）

**AI生成代码后必须人工检查**
- 是否引入了新的硬编码规则
- 是否跨模块直接调用了不该调用的service
- 日志是否打印了敏感信息（prompt/对话历史）
- 类型定义是否同步更新

**禁止AI做的事**
- 禁止让AI写CW相关代码（CW内核素材严禁进入版本控制）
- 禁止让AI直接修改生产数据库schema
- 禁止让AI生成假数据用于测试（测试数据必须人工审核）

---
## 4. 快速检查清单

开发新功能前念一遍：
- [ ] 这个决策该让LLM做还是系统层硬编码？（必须是LLM）
- [ ] 是否新增了跨模块依赖？
- [ ] 日志会不会泄露prompt或对话？
- [ ] 类型定义同步了吗？

