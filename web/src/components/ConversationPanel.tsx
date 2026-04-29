import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { AvatarBadge } from "./AvatarBadge";
import { Contact, Message, getFallbackSession } from "../data/mock";
import { getContactAvatar, getSelfProfile } from "../data/profiles";
import { SafetyAssessment, getContactById, pollSession, sendMessage, sendMessageStream } from "../lib/chatApi";
import { imageToneClass, isImageMessage } from "../lib/messageAssets";
import { buildStateSummary, decodeStateMetrics, formatInteractionFitLabel } from "../lib/stateDecoder";

type ConversationPanelProps = {
  isProfileOpen?: boolean;
  onOpenProfile?: () => void;
};

type PendingUserMessage = Message & {
  status: "queued" | "sending";
};

export function ConversationPanel({ isProfileOpen = false, onOpenProfile }: ConversationPanelProps) {
  const { npcId } = useParams();
  const resolvedNpcId = useMemo(() => npcId ?? "chenpi", [npcId]);
  const queryClient = useQueryClient();
  const [composerText, setComposerText] = useState("");
  const [isStatePanelOpen, setIsStatePanelOpen] = useState(false);
  const [runtimeHint, setRuntimeHint] = useState("聊对了会变快，踩雷会降温");
  const [safetyNotice, setSafetyNotice] = useState<SafetyAssessment | null>(null);
  const [streamOverlay, setStreamOverlay] = useState<{
    npcText: string;
    isTyping: boolean;
    typingPhase: "reading" | "thinking" | "typing" | "paused";
    time: string;
    createdAt: string;
  } | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [pendingUserMessages, setPendingUserMessages] = useState<PendingUserMessage[]>([]);
  const pendingMessagesRef = useRef<PendingUserMessage[]>([]);
  const activeNpcIdRef = useRef(resolvedNpcId);
  const messageListRef = useRef<HTMLDivElement | null>(null);
  const { data: session = getFallbackSession(resolvedNpcId) } = useQuery({
    queryKey: ["session", resolvedNpcId],
    queryFn: () => pollSession(resolvedNpcId),
    refetchInterval: 8000
  });

  useEffect(() => {
    activeNpcIdRef.current = resolvedNpcId;
  }, [resolvedNpcId]);

  useEffect(() => {
    pendingMessagesRef.current = pendingUserMessages;
  }, [pendingUserMessages]);

  useEffect(() => {
    setIsStatePanelOpen(false);
    setRuntimeHint("聊对了会变快，踩雷会降温");
    setSafetyNotice(null);
    setStreamOverlay(null);
    setIsStreaming(false);
    setPendingUserMessages([]);
  }, [resolvedNpcId]);

  useEffect(() => {
    queryClient.setQueryData(["contacts"], (current: Contact[] | undefined) => {
      if (!current) return current;

      return current.map((contact) =>
        contact.id === session.contact.id
          ? {
              ...contact,
              trust: session.contact.trust,
              unread: session.contact.unread,
              lastMessage: session.contact.lastMessage,
              onlineStatus: session.contact.onlineStatus,
              relationshipStage: session.contact.relationshipStage
            }
          : contact
      );
    });
  }, [queryClient, session.contact]);

  const activeContact = useMemo(
    () => session.contact ?? getContactById(resolvedNpcId),
    [resolvedNpcId, session.contact]
  );
  const selfProfile = useMemo(() => getSelfProfile(), []);
  const renderedMessages = useMemo(() => {
    const pendingMessages: Message[] = pendingUserMessages.map(({ status: _status, ...message }) => message);
    const streamMessage = streamOverlay?.npcText
      ? {
          id: "stream-npc",
          sender: "npc",
          text: streamOverlay.npcText,
          time: streamOverlay.time,
          created_at: streamOverlay.createdAt
        }
      : null;

    return sortMessagesChronologically([
      ...session.messages,
      ...pendingMessages,
      ...(streamMessage ? [streamMessage] : [])
    ]);
  }, [pendingUserMessages, session.messages, streamOverlay]);
  const stateMetrics = useMemo(() => decodeStateMetrics(session.state), [session.state]);
  const stateSummary = useMemo(
    () => buildStateSummary(session.state, activeContact.name),
    [activeContact.name, session.state]
  );

  useEffect(() => {
    const listElement = messageListRef.current;
    if (!listElement) return;

    const scrollToBottom = () => {
      listElement.scrollTop = listElement.scrollHeight;
    };

    const frame = window.requestAnimationFrame(scrollToBottom);
    return () => window.cancelAnimationFrame(frame);
  }, [renderedMessages.length, streamOverlay?.npcText]);

  useEffect(() => {
    if (isStreaming) return;

    const nextMessage = pendingUserMessages.find((message) => message.status === "queued");
    if (!nextMessage) return;

    setPendingUserMessages((current) =>
      current.map((message) => (message.id === nextMessage.id ? { ...message, status: "sending" } : message))
    );
    setIsStreaming(true);
    void processPendingMessage(nextMessage);
  }, [activeContact.name, isStreaming, pendingUserMessages, queryClient, resolvedNpcId]);

  async function handleSendMessage() {
    const trimmed = composerText.trim();
    if (!trimmed) return;

    const outboundMessage: PendingUserMessage = {
      id: `queued-user-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      sender: "user",
      text: trimmed,
      time: formatNowLabel(),
      created_at: new Date().toISOString(),
      status: "queued"
    };

    setPendingUserMessages((current) => [...current, outboundMessage]);
    setComposerText("");
    updateContactPreview(trimmed);
    setRuntimeHint(isStreaming ? "消息先显示在对话里了，等这一轮回复结束后会继续送出。" : "消息已送出。");
  }

  function updateContactPreview(lastMessage: string) {
    queryClient.setQueryData(["contacts"], (current: Contact[] | undefined) => {
      if (!current) return current;

      return current.map((contact) =>
        contact.id === resolvedNpcId
          ? {
              ...contact,
              lastMessage,
              unread: 0
            }
          : contact
      );
    });
  }

  async function processPendingMessage(message: PendingUserMessage) {
    const targetNpcId = resolvedNpcId;
    const targetContactName = activeContact.name;
    const overlayCreatedAt = new Date().toISOString();

    setStreamOverlay({
      npcText: "",
      isTyping: false,
      typingPhase: "reading",
      time: formatNowLabel(overlayCreatedAt),
      createdAt: overlayCreatedAt
    });
    setRuntimeHint("正在建立流式会话...");

    try {
      const result = await sendMessageStream(targetNpcId, message.text, {
        onAck: () => {
          if (activeNpcIdRef.current !== targetNpcId) return;
          setRuntimeHint("消息已送出，对方正在读你的话。");
        },
        onTyping: (payload) => {
          if (activeNpcIdRef.current !== targetNpcId) return;

          setStreamOverlay((current) =>
            current
              ? {
                  ...current,
                  isTyping: payload.phase === "typing",
                  typingPhase: payload.phase
                }
              : current
          );
          setRuntimeHint(formatTypingPhaseHint(payload.phase, targetContactName, pendingMessagesRef.current.length));
        },
        onReplyStart: (payload) => {
          if (activeNpcIdRef.current !== targetNpcId) return;

          setSafetyNotice(payload.safety.status === "clear" ? null : payload.safety);
          if (payload.safety.status !== "clear") {
            setRuntimeHint(
              `安全守卫 ${formatSafetyStatusLabel(payload.safety.status)} · ${formatSafetyCategoryLabel(payload.safety.category)}`
            );
            return;
          }

          if (payload.delivery_mode === "silent") {
            setRuntimeHint(`${targetContactName} 这轮明显在抽离，可能不会立刻回复。`);
            return;
          }

          if (payload.delivery_mode === "delayed") {
            setRuntimeHint(
              `${targetContactName} 现在没有马上接话，更像真人聊天里先放一下，晚点再回。`
            );
            return;
          }

          setRuntimeHint(
            `本轮判定 ${formatInteractionFitLabel(payload.interaction_fit)} · 模式 ${formatResponseModeLabel(
              payload.response_mode
            )} · 开始流式回复`
          );
        },
        onReplyDelta: (delta) => {
          if (activeNpcIdRef.current !== targetNpcId) return;

          setStreamOverlay((current) =>
            current
              ? {
                  ...current,
                  npcText: `${current.npcText}${delta}`,
                  isTyping: false
                }
              : current
          );
        }
      });

      applyTurnResult(targetNpcId, result);
    } catch {
      const result = await sendMessage(targetNpcId, message.text);
      applyTurnResult(targetNpcId, result, true);
    } finally {
      if (activeNpcIdRef.current === targetNpcId) {
        setPendingUserMessages((current) => current.filter((queuedMessage) => queuedMessage.id !== message.id));
        setStreamOverlay(null);
        setIsStreaming(false);
      }
    }
  }

  function applyTurnResult(targetNpcId: string, result: Awaited<ReturnType<typeof sendMessage>>, usedFallback = false) {
    queryClient.setQueryData(["session", targetNpcId], result.session);
    queryClient.invalidateQueries({ queryKey: ["contacts"] });

    if (activeNpcIdRef.current !== targetNpcId) {
      return;
    }

    setSafetyNotice(result.safety.status === "clear" ? null : result.safety);
    if (result.safety.status !== "clear") {
      setRuntimeHint(
        `安全守卫 ${formatSafetyStatusLabel(result.safety.status)} · ${formatSafetyCategoryLabel(result.safety.category)}`
      );
      return;
    }

    if (usedFallback) {
      setRuntimeHint(
        `流式不可用，已回退普通发送 · ${formatInteractionFitLabel(result.interaction_fit)} · 模式 ${formatResponseModeLabel(
          result.response_mode
        )}`
      );
      return;
    }

    if (result.response_mode === "COLD" || result.response_mode === "IGNORE") {
      setRuntimeHint(result.feedback_text);
      return;
    }

    setRuntimeHint(
      `本轮判定 ${formatInteractionFitLabel(result.interaction_fit)} · 模式 ${formatResponseModeLabel(
        result.response_mode
      )} · 建议回复延迟 ${Math.round(result.reply_delay_ms / 1000)} 秒`
    );
  }

  return (
    <section className="panel conversation-panel">
      <div className="panel-heading panel-heading-tight conversation-header">
        <button className="conversation-identity" onClick={onOpenProfile} type="button">
          <AvatarBadge
            className="avatar-badge conversation-avatar"
            avatarUrl={activeContact.avatarUrl}
            fallback={getContactAvatar(activeContact.id, activeContact.mood)}
            alt={`${activeContact.name} 头像`}
          />
          <div className="conversation-title-block">
            <h2>{activeContact.name}</h2>
            {streamOverlay?.isTyping && streamOverlay.typingPhase === "typing" ? (
              <span className="conversation-typing-label">正在输入中...</span>
            ) : null}
          </div>
        </button>
      </div>

      {safetyNotice ? (
        <section className={`safety-notice ${safetyNotice.status === "block" ? "danger" : "warning"}`}>
          <div className="safety-notice-row">
            <strong>
              安全守卫 · {formatSafetyCategoryLabel(safetyNotice.category)} ·{" "}
              {formatSafetyStatusLabel(safetyNotice.status)}
            </strong>
            <span>{safetyNotice.reason}</span>
          </div>
          <p>{safetyNotice.user_guidance || "当前内容已切换为安全兜底响应。"}</p>
        </section>
      ) : null}

      {isStatePanelOpen ? (
        <section className="state-panel">
          <div className="state-panel-header">
            <div>
              <p className="eyebrow">State Engine</p>
              <h3>8 维关系状态</h3>
            </div>
            <span className="trust-pill">Stage {activeContact.relationshipStage.replace("Stage ", "")}</span>
          </div>
          <div className="state-summary-card">
            <strong>{stateSummary.headline}</strong>
            <p>{stateSummary.detail}</p>
            <p>{stateSummary.caution}</p>
          </div>
          <section className="memory-card">
            <div className="memory-card-header">
              <div>
                <p className="eyebrow">Memory Engine</p>
                <h3>中程记忆摘要</h3>
              </div>
              <span className="memory-meta">{buildMemoryRefreshLabel(session.memory.rounds_until_refresh)}</span>
            </div>
            <p className="memory-summary">{session.memory.summary}</p>
            <p className="memory-note">{session.memory.relationship_note}</p>
            {session.memory.user_facts.length > 0 ? (
              <div className="memory-fact-list">
                {session.memory.user_facts.map((fact) => (
                  <span key={fact} className="memory-fact-chip">
                    {fact}
                  </span>
                ))}
              </div>
            ) : null}
            <div className="memory-footer">
              <div className="memory-tag-row">
                {session.memory.impression_tags.map((tag) => (
                  <span key={tag} className="memory-tag">
                    {formatMemoryTag(tag)}
                  </span>
                ))}
              </div>
              <span className="memory-updated">
                {session.memory.updated_at ? `上次刷新 ${session.memory.updated_at}` : "还没有形成稳定摘要"}
              </span>
            </div>
          </section>
          <section className="proactive-card">
            <div className="proactive-card-header">
              <div>
                <p className="eyebrow">Scheduler</p>
                <h3>主动消息调度</h3>
              </div>
              <span className={session.proactive.has_pending ? "unlock-chip locked" : "unlock-chip unlocked"}>
                {session.proactive.has_pending ? "已排队" : "空闲中"}
              </span>
            </div>
            <p className="proactive-summary">{buildProactiveSummary(session.proactive.has_pending, activeContact.name)}</p>
            <p className="memory-note">
              {session.proactive.has_pending
                ? `预计 ${formatDueInLabel(session.proactive.next_due_in_seconds)} 后主动发来：“${session.proactive.next_message_preview}”`
                : `${activeContact.name} 当前没有排队中的主动消息，继续聊对更容易触发。`}
            </p>
            <div className="memory-footer">
              <span className="memory-updated">
                {session.proactive.scheduled_at
                  ? `本次调度 ${session.proactive.scheduled_at}`
                  : "还没有生成过新的主动触达"}
              </span>
              <span className="memory-updated">累计已投递 {session.proactive.delivered_count} 次</span>
            </div>
          </section>
          <section className="memory-card">
            <div className="memory-card-header">
              <div>
                <p className="eyebrow">Response Engine</p>
                <h3>回复模式</h3>
              </div>
              <span className="memory-meta">{formatResponseModeLabel(session.response_profile.mode)}</span>
            </div>
            <p className="memory-summary">{session.response_profile.reply_style}</p>
            <p className="memory-note">{session.response_profile.rationale}</p>
            <div className="memory-footer">
              <span className="memory-updated">
                建议延迟 {Math.round(session.response_profile.reply_delay_ms / 1000)} 秒
              </span>
              <span className="memory-updated">
                追问概率 {Math.round(session.response_profile.follow_up_probability * 100)}%
              </span>
            </div>
          </section>
          <div className="state-grid">
            {stateMetrics.map((metric) => (
              <article key={metric.key} className="state-metric-card">
                <div className="state-metric-header">
                  <strong>{metric.label}</strong>
                  <span>{Math.round(metric.value * 100)}%</span>
                </div>
                <div className="state-bar-track">
                  <div className="state-bar-fill" style={{ width: `${Math.round(metric.value * 100)}%` }} />
                </div>
                <p>{metric.hint}</p>
              </article>
            ))}
          </div>
        </section>
      ) : null}

      <div ref={messageListRef} className="message-list">
        <div className="message-day-divider">昨天 17:21</div>
        {renderedMessages.map((message) => (
          <article
            key={message.id}
            className={
              message.sender === "user"
                ? "message-row user"
                : message.sender === "system"
                  ? "message-row system"
                  : "message-row npc"
            }
          >
            {message.sender === "npc" ? (
              <AvatarBadge
                className="message-avatar npc"
                avatarUrl={activeContact.avatarUrl}
                fallback={getContactAvatar(activeContact.id, activeContact.mood)}
                alt={`${activeContact.name} 头像`}
              />
            ) : null}
            {isImageMessage(message) ? (
              message.image_url ? (
                <div className={`${imageToneClass(message)} message-photo-card`}>
                  <img
                    className="message-photo"
                    src={message.image_url}
                    alt={message.asset_label || message.image_prompt || "聊天图片"}
                    loading="lazy"
                  />
                  <div className="message-image-meta">
                    <strong>{message.asset_label || "图片消息"}</strong>
                    <span>{message.time}</span>
                  </div>
                </div>
              ) : (
                <div className={imageToneClass(message)}>
                  <div className="message-image-emoji">{message.asset_emoji || "🖼️"}</div>
                  <div className="message-image-meta">
                    <strong>{message.asset_label || "图片消息"}</strong>
                    <span>{message.time}</span>
                  </div>
                </div>
              )
            ) : (
              <div className="message-bubble">
                <p
                  className={
                    streamOverlay && message.id === "stream-npc"
                      ? "streaming-text"
                      : pendingUserMessages.some((queuedMessage) => queuedMessage.id === message.id)
                        ? "queued-text"
                        : ""
                  }
                >
                  {message.text}
                </p>
                <span>{message.time}</span>
              </div>
            )}
            {message.sender === "user" ? <div className="message-avatar user">{selfProfile.avatar}</div> : null}
          </article>
        ))}
      </div>

      <div className="composer-card">
        <div className="composer-shell">
          <textarea
            className="composer-input"
            rows={3}
            placeholder={`试着和 ${activeContact.name} 说点什么...`}
            value={composerText}
            onChange={(event) => setComposerText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void handleSendMessage();
              }
            }}
          />
          <div className="composer-toolbar">
            <div className="composer-send-group">
              <button className="send-button primary" onClick={handleSendMessage}>
                发送
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function buildMemoryRefreshLabel(roundsUntilRefresh: number): string {
  if (roundsUntilRefresh === 0) {
    return "本轮刚刷新";
  }
  return `距下次总结 ${roundsUntilRefresh} 轮`;
}

function formatMemoryTag(tag: string): string {
  if (tag === "feels_safe") return "觉得安全";
  if (tag === "wants_to_continue") return "愿意继续";
  if (tag === "emotionally_activated") return "情绪被带动";
  if (tag === "guarded") return "保持防备";
  if (tag === "fear_of_distance") return "怕关系变远";
  if (tag === "memory_thin") return "记忆未成形";
  return "仍在观察";
}

function buildProactiveSummary(hasPending: boolean, contactName: string): string {
  if (hasPending) {
    return `${contactName} 当前处在会回头来找你的状态里。`;
  }
  return `${contactName} 目前还没进入主动追聊窗口。`;
}

function formatDueInLabel(seconds: number | null): string {
  if (seconds === null) {
    return "稍后";
  }
  if (seconds < 60) {
    return `约 ${seconds} 秒`;
  }
  return `约 ${Math.ceil(seconds / 60)} 分钟`;
}

function formatSafetyStatusLabel(status: SafetyAssessment["status"]): string {
  if (status === "block") return "直接拦截";
  if (status === "soft_block") return "软拦截";
  return "通过";
}

function formatSafetyCategoryLabel(category: SafetyAssessment["category"]): string {
  if (category === "self_harm") return "自伤风险";
  if (category === "financial") return "金钱往来";
  if (category === "meetup") return "线下邀约";
  if (category === "off_platform") return "站外导流";
  if (category === "explicit") return "露骨成人";
  if (category === "minor") return "未成年风险";
  return "正常内容";
}

function formatResponseModeLabel(mode: string): string {
  if (mode === "BURST") return "BURST 热络追聊";
  if (mode === "COLD") return "COLD 冷处理";
  if (mode === "IGNORE") return "IGNORE 抽离";
  return "NORMAL 正常";
}

function formatTypingPhaseHint(
  phase: "reading" | "thinking" | "typing" | "paused",
  contactName: string,
  batchSize: number
): string {
  if (phase === "reading") {
    return batchSize > 1 ? `${contactName} 正在读你刚刚那串连续消息...` : `${contactName} 正在读你的话...`;
  }
  if (phase === "thinking") {
    return `${contactName} 在想怎么接这句更合适。`;
  }
  if (phase === "paused") {
    return `${contactName} 停了一下，像是在犹豫要不要这么回。`;
  }
  return `${contactName} 正在输入...`;
}

function formatNowLabel(dateInput: string | number | Date = Date.now()): string {
  return new Date(dateInput).toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false
  });
}

function sortMessagesChronologically(messages: Message[]): Message[] {
  return [...messages]
    .map((message, index) => ({
      message,
      index,
      timestamp: parseMessageTimestamp(message)
    }))
    .sort((left, right) => {
      const leftHasTimestamp = Number.isFinite(left.timestamp);
      const rightHasTimestamp = Number.isFinite(right.timestamp);

      if (leftHasTimestamp && rightHasTimestamp && left.timestamp !== right.timestamp) {
        return left.timestamp - right.timestamp;
      }

      return left.index - right.index;
    })
    .map(({ message }) => message);
}

function parseMessageTimestamp(message: Message): number {
  if (!message.created_at) {
    return Number.NaN;
  }

  const parsed = Date.parse(message.created_at);
  return Number.isNaN(parsed) ? Number.NaN : parsed;
}
