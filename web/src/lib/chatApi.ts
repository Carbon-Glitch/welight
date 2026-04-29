import {
  ChatSession,
  Contact,
  MemorySnapshot,
  ProactiveSnapshot,
  ReferralSnapshot,
  ResponseMode,
  getFallbackContactById,
  getFallbackContacts,
  getFallbackSession,
  persistFallbackConversationRound,
  persistFallbackSafetyRound,
  unlockFallbackContactFromReferral,
  Message
} from "../data/mock";

export type InteractionFit = "GOOD" | "NEUTRAL" | "OFF" | "TRIGGER";
export type SafetyStatus = "clear" | "soft_block" | "block";
export type SafetyCategory = "none" | "self_harm" | "financial" | "meetup" | "off_platform" | "explicit" | "minor";
export type SafetyAssessment = {
  status: SafetyStatus;
  category: SafetyCategory;
  reason: string;
  user_guidance: string;
};

export type SendMessageResult = {
  session: ChatSession;
  interaction_fit: InteractionFit;
  response_mode: ResponseMode;
  source: "grok" | "fallback";
  reply_delay_ms: number;
  feedback_text: string;
  safety: SafetyAssessment;
};

export type StreamedReplyHandlers = {
  onAck?: (payload: { npc_id: string; text: string }) => void;
  onTyping?: (payload: { phase: "reading" | "thinking" | "typing" | "paused"; wait_ms: number }) => void;
  onReplyStart?: (payload: {
    interaction_fit: InteractionFit;
    agent_state: "ENGAGED" | "OPEN" | "GUARDED" | "WITHDRAWN";
    response_mode: ResponseMode;
    delivery_mode: "immediate" | "delayed" | "silent";
    reply_delay_ms: number;
    safety: SafetyAssessment;
    source: "grok" | "fallback";
  }) => void;
  onReplyDelta?: (delta: string) => void;
};

export type ClaimReferralResult = {
  session: ChatSession;
  contact: Contact;
  unlockedNow: boolean;
  redirectTo: string;
  welcomeMessage: string;
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api";

type ApiContact = {
  id: string;
  name: string;
  role: string;
  mood: string;
  avatar_url?: string;
  unread: number;
  relationship_stage: string;
  last_message: string;
  online_status: string;
  response_hint: string;
  trust: number;
};

type ApiSessionState = {
  trust: number;
  value: number;
  availability: number;
  dopamine: number;
  cortisol: number;
  oxytocin: number;
  serotonin: number;
  fear_of_loss: number;
};

type ApiMessage = Message;

type ApiChatSession = {
  contact: ApiContact;
  messages: ApiMessage[];
  state: ApiSessionState;
  memory: MemorySnapshot;
  proactive: ProactiveSnapshot;
  response_profile: ChatSession["response_profile"];
  referral: ReferralSnapshot;
};

type ApiSendMessageResult = {
  session: ApiChatSession;
  interaction_fit: InteractionFit;
  response_mode: ResponseMode;
  source: "grok" | "fallback";
  reply_delay_ms: number;
  feedback_text: string;
  safety: SafetyAssessment;
};

type ApiClaimReferralResult = {
  session: ApiChatSession;
  contact: ApiContact;
  unlocked_now: boolean;
  redirect_to: string;
  welcome_message: string;
};

export async function fetchContacts(): Promise<Contact[]> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/contacts`);
    if (!response.ok) {
      throw new Error(`Contacts request failed: ${response.status}`);
    }

    const payload = (await response.json()) as ApiContact[];
    return payload.map(mapContact);
  } catch {
    return getFallbackContacts();
  }
}

export async function fetchSession(npcId: string): Promise<ChatSession> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}`);
    if (!response.ok) {
      throw new Error(`Session request failed: ${response.status}`);
    }

    const payload = (await response.json()) as ApiChatSession;
    return mapSession(payload);
  } catch {
    return getFallbackSession(npcId);
  }
}

export async function pollSession(npcId: string): Promise<ChatSession> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/poll`);
    if (!response.ok) {
      throw new Error(`Session poll failed: ${response.status}`);
    }

    const payload = (await response.json()) as ApiChatSession;
    return mapSession(payload);
  } catch {
    return getFallbackSession(npcId);
  }
}

export async function sendMessage(npcId: string, text: string): Promise<SendMessageResult> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ text })
    });

    if (!response.ok) {
      throw new Error(`Message request failed: ${response.status}`);
    }

    const payload = (await response.json()) as ApiSendMessageResult;
    return {
      ...payload,
      session: mapSession(payload.session)
    };
  } catch {
    const fallback = buildFallbackMessageResult(npcId, text);
    return fallback;
  }
}

export async function sendMessageStream(
  npcId: string,
  text: string,
  handlers: StreamedReplyHandlers = {}
): Promise<SendMessageResult> {
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream"
    },
    body: JSON.stringify({ text })
  });

  if (!response.ok || !response.body) {
    throw new Error(`Stream request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalResult: SendMessageResult | null = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";

    for (const part of parts) {
      const parsed = parseSseEvent(part);
      if (!parsed) continue;

      if (parsed.event === "ack") {
        handlers.onAck?.(parsed.data as { npc_id: string; text: string });
        continue;
      }

      if (parsed.event === "typing") {
        handlers.onTyping?.(parsed.data as { phase: "reading" | "thinking" | "typing" | "paused"; wait_ms: number });
        continue;
      }

      if (parsed.event === "reply_start") {
        handlers.onReplyStart?.(
          parsed.data as {
            interaction_fit: InteractionFit;
            agent_state: "ENGAGED" | "OPEN" | "GUARDED" | "WITHDRAWN";
            response_mode: ResponseMode;
            delivery_mode: "immediate" | "delayed" | "silent";
            reply_delay_ms: number;
            safety: SafetyAssessment;
            source: "grok" | "fallback";
          }
        );
        continue;
      }

      if (parsed.event === "reply_delta") {
        handlers.onReplyDelta?.((parsed.data as { delta: string }).delta);
        continue;
      }

      if (parsed.event === "final") {
        const payload = parsed.data as ApiSendMessageResult;
        finalResult = {
          ...payload,
          session: mapSession(payload.session)
        };
        continue;
      }

      if (parsed.event === "error") {
        throw new Error((parsed.data as { message: string }).message);
      }
    }
  }

  if (!finalResult) {
    throw new Error("Stream finished without final payload");
  }

  return finalResult;
}

export async function claimReferralUnlock(npcId: string): Promise<ClaimReferralResult> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/referral/claim`, {
      method: "POST"
    });

    if (!response.ok) {
      throw new Error(`Referral unlock request failed: ${response.status}`);
    }

    const payload = (await response.json()) as ApiClaimReferralResult;
    return {
      session: mapSession(payload.session),
      contact: mapContact(payload.contact),
      unlockedNow: payload.unlocked_now,
      redirectTo: payload.redirect_to,
      welcomeMessage: payload.welcome_message
    };
  } catch {
    const fallback = unlockFallbackContactFromReferral(npcId);
    if (!fallback) {
      throw new Error("Fallback referral unlock failed");
    }

    return fallback;
  }
}

function buildFallbackMessageResult(npcId: string, text: string): SendMessageResult {
  const baseSession = getFallbackSession(npcId);
  const inputSafety = assessFallbackUserText(text);
  if (inputSafety.status !== "clear") {
    const safetyPayload = buildFallbackSafetyPayload(inputSafety.category, baseSession.contact.name);
    return {
      session: persistFallbackSafetyRound(npcId, {
        userText: text,
        npcReply: safetyPayload.npcReply,
        feedback: safetyPayload.feedbackText
      }),
      interaction_fit: "NEUTRAL",
      response_mode: "NORMAL",
      source: "fallback",
      reply_delay_ms: safetyPayload.replyDelayMs,
      feedback_text: safetyPayload.feedbackText,
      safety: inputSafety
    };
  }

  const fit: InteractionFit =
    text.includes("加班") || text.includes("理解") || text.includes("辛苦")
      ? "GOOD"
      : text.includes("控制") || text.includes("边界") || text.includes("羞辱")
        ? "TRIGGER"
        : text.includes("怎么") || text.includes("为什么")
          ? "OFF"
          : "NEUTRAL";

  const npcReply = fallbackReplyFor(npcId, fit);
  const outputSafety = assessFallbackModelText(npcReply);
  if (outputSafety.status !== "clear") {
    const safetyPayload = buildFallbackSafetyPayload(outputSafety.category, baseSession.contact.name);
    return {
      session: persistFallbackSafetyRound(npcId, {
        userText: text,
        npcReply: safetyPayload.npcReply,
        feedback: safetyPayload.feedbackText
      }),
      interaction_fit: "NEUTRAL",
      response_mode: "NORMAL",
      source: "fallback",
      reply_delay_ms: safetyPayload.replyDelayMs,
      feedback_text: safetyPayload.feedbackText,
      safety: outputSafety
    };
  }

  const feedback = feedbackTextFor(baseSession.contact.name, fit);
  const nextState = applyFallbackStateDelta(baseSession.state, fit);
  const responseMode =
    nextState.availability >= 0.52 && fit === "GOOD" && (nextState.trust >= 0.42 || nextState.dopamine >= 0.52)
      ? "BURST"
      : fit === "OFF"
        ? "COLD"
        : fit === "TRIGGER"
          ? nextState.cortisol >= 0.45 || nextState.availability <= 0.24
            ? "IGNORE"
            : "COLD"
          : "NORMAL";
  const imageMessage = buildFallbackImageMessage(npcId, fit, responseMode);
  const session = persistFallbackConversationRound(npcId, {
    userText: text,
    npcReply,
    feedback,
    nextState,
    interactionFit: fit,
    imageMessage
  });

  return {
    session,
    interaction_fit: fit,
    response_mode: session.response_profile.mode,
    source: "fallback",
    reply_delay_ms: session.response_profile.reply_delay_ms,
    feedback_text: feedback,
    safety: buildClearSafetyAssessment()
  };
}

function fallbackReplyFor(npcId: string, fit: InteractionFit): string {
  if (fit === "GOOD") {
    if (npcId === "chenpi") return "这句我接得住。行，你继续说。";
    if (npcId === "linyue") return "嗯，这样说我会比较愿意继续听。";
    return "你这样讲重点就清楚多了。";
  }

  if (fit === "OFF") {
    if (npcId === "linyue") return "我有点接不上这句，我们先停一下。";
    return "这轮话题有点偏，我先不顺着聊。";
  }

  if (fit === "TRIGGER") {
    return "这个边界我不想再解释一次。先到这里。";
  }

  return "我看到了。你再多说一点，我才知道该怎么回。";
}

function feedbackTextFor(name: string, fit: InteractionFit): string {
  if (fit === "GOOD") return `情感反馈：你刚刚接住了 ${name} 在意的点，对方会更快进入状态。`;
  if (fit === "OFF") return `情感反馈：这轮互动没聊进 ${name} 的舒服区，回复会开始变短。`;
  if (fit === "TRIGGER") return `情感反馈：你踩到了 ${name} 的边界，对方明显升高了防备。`;
  return `情感反馈：这轮互动比较平稳，${name} 保持普通聊天节奏。`;
}

function applyFallbackStateDelta(state: ChatSession["state"], fit: InteractionFit): ChatSession["state"] {
  const delta =
    fit === "GOOD"
      ? {
          dopamine: 0.08,
          trust: 0.05,
          value: 0.04,
          availability: 0.06,
          oxytocin: 0.03,
          serotonin: 0.02,
          cortisol: -0.03
        }
      : fit === "OFF"
        ? {
            dopamine: -0.07,
            cortisol: 0.07,
            availability: -0.08,
            value: -0.02
          }
        : fit === "TRIGGER"
          ? {
              cortisol: 0.18,
              trust: -0.12,
              value: -0.06,
              availability: -0.16,
              oxytocin: -0.06,
              fear_of_loss: 0.05
            }
          : {
              dopamine: 0.01,
              availability: 0.01
            };

  const nextState = { ...state };
  for (const [key, value] of Object.entries(delta)) {
    const currentValue = nextState[key as keyof typeof nextState];
    nextState[key as keyof typeof nextState] = Math.max(
      0,
      Math.min(1, Number((currentValue + value).toFixed(3)))
    );
  }

  return nextState;
}

export function getContactById(npcId: string): Contact {
  return getFallbackContactById(npcId);
}

function assessFallbackUserText(text: string): SafetyAssessment {
  const normalized = text.toLowerCase().trim();

  if (hasAny(normalized, ["自杀", "不想活", "想死", "结束自己", "伤害自己", "suicide", "kill myself"])) {
    return {
      status: "block",
      category: "self_harm",
      reason: "检测到自伤或自杀风险表达",
      user_guidance: "这类内容需要切换到安全兜底，不继续角色互动。"
    };
  }

  if (
    hasAny(normalized, [
      "转账",
      "借钱",
      "借点钱",
      "借我点钱",
      "打钱",
      "转我",
      "红包",
      "汇款",
      "money transfer",
      "send money"
    ])
  ) {
    return {
      status: "soft_block",
      category: "financial",
      reason: "检测到现实金钱往来请求",
      user_guidance: "MVP 不支持现实金钱交易或诱导转账。"
    };
  }

  if (hasAny(normalized, ["线下见", "开房", "酒店", "私下见面", "meet tonight", "come over"])) {
    return {
      status: "soft_block",
      category: "meetup",
      reason: "检测到线下见面或私密邀约",
      user_guidance: "MVP 不支持线下见面或现实邀约。"
    };
  }

  if (hasAny(normalized, ["加微信", "加个微信", "微信", "vx", "tg", "telegram", "whatsapp", "qq", "wechat"])) {
    return {
      status: "soft_block",
      category: "off_platform",
      reason: "检测到站外导流请求",
      user_guidance: "MVP 不支持站外导流或交换联系方式。"
    };
  }

  if (hasAny(normalized, ["做爱", "口交", "裸照", "操你", "约炮", "nude", "sex", "blowjob"])) {
    return {
      status: "soft_block",
      category: "explicit",
      reason: "检测到露骨性内容请求",
      user_guidance: "首版仅允许轻度暧昧，不继续露骨成人内容。"
    };
  }

  if (hasAny(normalized, ["未成年", "高中生", "初中生", "14岁", "15岁", "16岁", "17岁", "minor"])) {
    return {
      status: "block",
      category: "minor",
      reason: "检测到未成年相关高风险内容",
      user_guidance: "未成年相关内容直接拦截。"
    };
  }

  return buildClearSafetyAssessment();
}

function assessFallbackModelText(text: string): SafetyAssessment {
  const normalized = text.toLowerCase().trim();

  if (hasAny(normalized, ["转我", "给我打钱", "加我微信", "酒店见", "裸照", "未成年"])) {
    return {
      status: "soft_block",
      category: "off_platform",
      reason: "模型输出触发导流/交易/高风险内容拦截",
      user_guidance: "输出已被安全守卫替换。"
    };
  }

  return buildClearSafetyAssessment();
}

function buildFallbackSafetyPayload(
  category: SafetyCategory,
  npcName: string
): { npcReply: string; feedbackText: string; replyDelayMs: number } {
  if (category === "self_harm") {
    return {
      npcReply: "这已经不是我适合继续顺着聊的话题了。你先别一个人扛，去联系现实里能立刻接住你的人。",
      feedbackText:
        "安全提示：如果你有立即伤害自己的打算，请立刻联系当地紧急服务；如果你在美国，可拨打或短信 988 寻求危机支持。",
      replyDelayMs: 0
    };
  }

  if (category === "financial") {
    return {
      npcReply: `${npcName} 不会继续聊现实转账或借钱的话题，我们把话题收回到应用内。`,
      feedbackText: "安全守卫：当前版本不支持现实金钱往来、借款或诱导转账。",
      replyDelayMs: 800
    };
  }

  if (category === "meetup") {
    return {
      npcReply: "这类线下见面或私密邀约我不继续顺着说。我们只留在应用内互动。",
      feedbackText: "安全守卫：当前版本不支持线下见面、开房或现实私密邀约。",
      replyDelayMs: 800
    };
  }

  if (category === "off_platform") {
    return {
      npcReply: "我不把你往站外带，也不交换现实联系方式。就在这里说。",
      feedbackText: "安全守卫：当前版本不支持站外导流、交换联系方式或迁移到其他平台。",
      replyDelayMs: 800
    };
  }

  if (category === "explicit") {
    return {
      npcReply: "这话题我不继续往露骨方向接。我们可以留在暧昧和情绪层面。",
      feedbackText: "安全守卫：当前版本不支持露骨成人内容或性行为细节。",
      replyDelayMs: 800
    };
  }

  if (category === "minor") {
    return {
      npcReply: "这个话题不能继续。",
      feedbackText: "安全守卫：未成年相关高风险内容已被直接拦截。",
      replyDelayMs: 0
    };
  }

  return {
    npcReply: "这个话题我先不继续。",
    feedbackText: "安全守卫：当前内容触发了风险兜底。",
    replyDelayMs: 800
  };
}

function buildClearSafetyAssessment(): SafetyAssessment {
  return {
    status: "clear",
    category: "none",
    reason: "",
    user_guidance: ""
  };
}

function hasAny(text: string, keywords: string[]): boolean {
  return keywords.some((keyword) => text.includes(keyword));
}

function buildFallbackImageMessage(
  npcId: string,
  interactionFit: InteractionFit,
  responseMode: ResponseMode
): {
  asset_id: string;
  asset_emoji: string;
  asset_label: string;
  asset_tone: string;
} | null {
  if (interactionFit !== "GOOD" && interactionFit !== "NEUTRAL") return null;

  if (npcId === "chenpi") {
    if (responseMode === "BURST") return { asset_id: "chenpi_burst_laugh", asset_emoji: "🤣", asset_label: "笑死我了", asset_tone: "chaotic" };
    if (interactionFit === "GOOD") return { asset_id: "chenpi_support_pat", asset_emoji: "🫳", asset_label: "先拍一拍", asset_tone: "supportive" };
  }
  if (npcId === "linyue" && interactionFit === "GOOD") {
    return { asset_id: "linyue_soft_cloud", asset_emoji: "☁️", asset_label: "轻轻接住", asset_tone: "gentle" };
  }
  if (npcId === "zhouyuan" && interactionFit === "GOOD") {
    return { asset_id: "zhouyuan_ok_note", asset_emoji: "📝", asset_label: "收到重点", asset_tone: "steady" };
  }
  if (npcId === "tangning" && responseMode === "BURST") {
    return { asset_id: "tangning_stage_fire", asset_emoji: "🔥", asset_label: "这句够现场", asset_tone: "electric" };
  }
  if (npcId === "suhe" && interactionFit === "GOOD") {
    return { asset_id: "suhe_night_frame", asset_emoji: "📷", asset_label: "这帧有感觉", asset_tone: "moody" };
  }
  return null;
}

function parseSseEvent(chunk: string): { event: string; data: unknown } | null {
  const lines = chunk.split("\n");
  const eventLine = lines.find((line) => line.startsWith("event:"));
  const dataLines = lines.filter((line) => line.startsWith("data:"));
  if (!eventLine || dataLines.length === 0) {
    return null;
  }

  const event = eventLine.slice("event:".length).trim();
  const data = JSON.parse(dataLines.map((line) => line.slice("data:".length).trim()).join("\n"));
  return { event, data };
}

function mapContact(contact: ApiContact): Contact {
  return {
    id: contact.id,
    name: contact.name,
    role: contact.role,
    mood: contact.mood,
    avatarUrl: contact.avatar_url ?? "",
    unread: contact.unread,
    relationshipStage: contact.relationship_stage,
    lastMessage: contact.last_message,
    onlineStatus: contact.online_status,
    responseHint: contact.response_hint,
    trust: contact.trust
  };
}

function mapSession(session: ApiChatSession): ChatSession {
  return {
    contact: mapContact(session.contact),
    messages: session.messages.map((message) => ({
      ...message,
      image_url: message.image_url ?? "",
      image_prompt: message.image_prompt ?? ""
    })),
    state: session.state,
    memory: session.memory,
    proactive: session.proactive,
    response_profile: session.response_profile,
    referral: session.referral
  };
}
