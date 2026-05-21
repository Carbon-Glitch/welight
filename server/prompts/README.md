# EgoSandbox Prompt Notes

- `chat/session_reply_system.txt`: 私聊主链的系统提示词模板，由 Context Builder 渲染。
- `chat/relationship_state_judge.txt`: 关系状态与秘密推进的结构化判定提示词，由后台关系更新链渲染。
- `memory/refresh_summary.txt`: 中程记忆刷新提示词模板，由记忆总结链渲染。

修改任一提示词时，应同步检查对应渲染代码：

- `app/services/context_builder.py`
- `app/services/character_runtime.py`
- `app/services/memory_service.py`
