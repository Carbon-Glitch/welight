import type {
  ChatSession,
  ClaimReferralResult,
  Contact,
  NpcArchive,
  Message,
  RedPacketClaimResult,
  RedPacketSendResult,
  SafetyAssessment,
  SendMessageResult,
  StreamAckPayload,
  StreamReplyStartPayload,
  StreamTypingStartPayload,
  StreamedReplyHandlers,
  UserProfileSnapshot
} from "./types";
import { getApiBaseUrl } from "./apiBase";

const API_BASE_URL = getApiBaseUrl();

type ApiContact = {
  id: string;
  name: string;
  role: string;
  avatar_url?: string;
  unread: number;
  relationship_label: string;
  relationship_stage_code: string;
  last_message: string;
  online_status: string;
  response_hint?: string;
  trust: number;
  affinity: number;
};

type ApiMessage = {
  id: string;
  sender: "npc" | "user" | "system";
  content_type: Message["contentType"];
  text: string;
  time: string;
  created_at?: string;
  visible_to_npc?: boolean;
  payload?: Record<string, unknown>;
  asset_id?: string;
  asset_emoji?: string;
  asset_label?: string;
  asset_tone?: string;
  image_url?: string;
  image_prompt?: string;
  delivery_status?: string;
  read_at?: string;
  state_changes?: {
    relationship?: Record<string, number>;
    summary?: string;
  } | null;
};

type ApiChatSession = {
  contact: ApiContact;
  current_time: string;
  messages: ApiMessage[];
  relationship: {
    stage_code: string;
    stage_label: string;
    trust: number;
    affinity: number;
    tension: number;
    mystery: number;
    summary: string;
    last_breakpoint_summary: string;
    last_breakpoint_at: string;
    last_visible_status: string;
  };
  memory: {
    summary: string;
    ta_perception: string;
    memory_entries: string[];
    refresh_source_turn: number;
    updated_at: string;
  };
  secret_state: {
    active_hints: string[];
    revealed_secrets: string[];
  };
  visible_signals: {
    id: string;
    source: string;
    summary: string;
    time_label: string;
  }[];
  known_people: {
    npc_id: string;
    name: string;
    relationship_type: string;
    public_summary: string;
    private_bias: string;
  }[];
  tool_capabilities: {
    name: string;
    enabled: boolean;
    label: string;
  }[];
  user_profile: {
    nickname: string;
    gender: string;
    red_packet_balance: number;
  };
  moment_activity_hint?: {
    post_id: string;
    preview: string;
    published_label: string;
  } | null;
};

type ApiNpcProfile = {
  id: string;
  slug: string;
  name: string;
  age: number;
  gender: string;
  occupation: string;
  role_label: string;
  avatar_url: string;
  city: string;
  tagline: string;
  is_unlocked: boolean;
  display_tags: string[];
  public_identity: string;
  background_story: string;
  social_presence: string;
  visual_impression: string;
  interaction_style: string;
  caring_style: string;
  topic_profile: Record<string, unknown>;
  availability_profile: Record<string, unknown>;
  plotline_recommendations: string[];
};

type ApiNpcArchive = {
  profile: ApiNpcProfile;
  contact: ApiContact;
  relationship: ApiChatSession["relationship"];
  memory: ApiChatSession["memory"];
  secret_state: ApiChatSession["secret_state"];
  visible_signals: ApiChatSession["visible_signals"];
  known_people: ApiChatSession["known_people"];
};

type ApiSendMessageResult = {
  session: ApiChatSession;
  source: SendMessageResult["source"];
  model: string;
  used_tools: string[];
  safety: {
    status: SafetyAssessment["status"];
    category: SafetyAssessment["category"];
    reason: string;
    user_guidance: string;
  };
  state_changes?: {
    relationship?: Record<string, number>;
    summary?: string;
  } | null;
};

type ApiClaimReferralResult = {
  session: ApiChatSession;
  contact: ApiContact;
  unlocked_now: boolean;
  redirect_to: string;
  welcome_message: string;
};

type ApiReplyStartPayload = {
  source: SendMessageResult["source"];
  model: string;
  used_tools: string[];
  safety: {
    status: SafetyAssessment["status"];
    category: SafetyAssessment["category"];
    reason: string;
    user_guidance: string;
  };
};

export async function fetchContacts(): Promise<Contact[]> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/contacts`);
    if (!response.ok) throw new Error(`Contacts request failed: ${response.status}`);
    const payload = (await response.json()) as ApiContact[];
    return payload.map(mapContact);
  } catch {
    return getFallbackContactsView();
  }
}

export async function fetchSession(
  npcId: string,
  options: { signal?: AbortSignal; markRead?: boolean } = {}
): Promise<ChatSession> {
  try {
    const params = new URLSearchParams();
    if (options.markRead === false) {
      params.set("mark_read", "false");
    }
    const url = params.toString()
      ? `${API_BASE_URL}/chat/sessions/${npcId}?${params.toString()}`
      : `${API_BASE_URL}/chat/sessions/${npcId}`;
    const response = await fetch(url, { signal: options.signal });
    if (!response.ok) throw new Error(`Session request failed: ${response.status}`);
    return mapSession((await response.json()) as ApiChatSession);
  } catch (error) {
    if (options.signal?.aborted) throw error;
    return getFallbackSessionView(npcId);
  }
}

export async function fetchNpcArchive(npcId: string): Promise<NpcArchive> {
  try {
    const response = await fetch(`${API_BASE_URL}/npcs/${npcId}/profile`);
    if (!response.ok) throw new Error(`Npc profile request failed: ${response.status}`);
    return mapNpcArchive((await response.json()) as ApiNpcArchive);
  } catch {
    const fallbackSession = getFallbackSessionView(npcId);
    return {
      profile: {
        id: fallbackSession.contact.id,
        slug: fallbackSession.contact.id,
        name: fallbackSession.contact.name,
        age: 0,
        gender: "",
        occupation: fallbackSession.contact.role,
        roleLabel: fallbackSession.contact.relationshipLabel,
        avatarUrl: fallbackSession.contact.avatarUrl ?? "",
        city: "",
        tagline: "",
        isUnlocked: false,
        displayTags: [fallbackSession.contact.relationshipLabel],
        publicIdentity: fallbackSession.contact.role,
        backgroundStory: "",
        socialPresence: "",
        visualImpression: "",
        interactionStyle: "",
        caringStyle: "",
        topicProfile: {},
        availabilityProfile: {},
        plotlineRecommendations: [],
      },
      contact: fallbackSession.contact,
      relationship: fallbackSession.relationship,
      memory: fallbackSession.memory,
      secretState: fallbackSession.secretState,
      visibleSignals: fallbackSession.visibleSignals,
      knownPeople: fallbackSession.knownPeople,
    };
  }
}

export type ChatContextPreview = {
  npcId: string;
  npcName: string;
  chatAgentMode: string;
  systemPrompt: string;
  userMessage: string;
  recentMessages: { role: string; sender_label: string; content: string; time: string }[];
  tools: { name: string; description: string }[];
  provider: string;
  model: string;
};

export async function fetchChatContextPreview(npcId: string): Promise<ChatContextPreview | null> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/context-preview`, { cache: "no-store" });
    if (!response.ok) throw new Error(`Context preview request failed: ${response.status}`);
    const payload = await response.json() as {
      npc_id: string;
      npc_name: string;
      chat_agent_mode: string;
      system_prompt: string;
      user_message: string;
      recent_messages: { role: string; sender_label: string; content: string; time: string }[];
      tools: { name: string; description: string }[];
      provider: string;
      model: string;
    };
    return {
      npcId: payload.npc_id,
      npcName: payload.npc_name,
      chatAgentMode: payload.chat_agent_mode,
      systemPrompt: payload.system_prompt,
      userMessage: payload.user_message,
      recentMessages: payload.recent_messages,
      tools: payload.tools,
      provider: payload.provider,
      model: payload.model,
    };
  } catch {
    return null;
  }
}

export type StrategistContextPreview = {
  npcId: string;
  npcName: string;
  systemPrompt: string;
  payload: Record<string, unknown>;
  renderedContext: string;
  provider: string;
  model: string;
};

export async function fetchStrategistContext(npcId: string): Promise<StrategistContextPreview | null> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/strategist-context`, { cache: "no-store" });
    if (!response.ok) throw new Error(`Strategist context request failed: ${response.status}`);
    const payload = await response.json() as {
      npc_id: string;
      npc_name: string;
      system_prompt: string;
      payload: Record<string, unknown>;
      rendered_context: string;
      provider: string;
      model: string;
    };
    return {
      npcId: payload.npc_id,
      npcName: payload.npc_name,
      systemPrompt: payload.system_prompt,
      payload: payload.payload,
      renderedContext: payload.rendered_context,
      provider: payload.provider,
      model: payload.model,
    };
  } catch {
    return null;
  }
}

export async function pollSession(npcId: string): Promise<ChatSession> {
  return fetchSession(npcId, { markRead: false });
}

export type SendMessageTopicContext = {
  topicPostId?: string;
  topicAnchorId?: string;
};

export async function sendMessage(
  npcId: string,
  text: string,
  topic?: SendMessageTopicContext
): Promise<SendMessageResult> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        topic_post_id: topic?.topicPostId || "",
        topic_anchor_id: topic?.topicAnchorId || "",
      })
    });
    if (!response.ok) throw new Error(`Message request failed: ${response.status}`);
    return mapSendMessageResult((await response.json()) as ApiSendMessageResult);
  } catch {
    return buildFallbackMessageResult(npcId, text);
  }
}

export async function sendImageMessage(npcId: string, file: File, caption: string): Promise<SendMessageResult> {
  const payload = await buildImageUploadPayload(file, caption);
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages/image`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: "图片发送失败" }));
    throw new Error(err.detail || `Image message request failed: ${response.status}`);
  }
  return mapSendMessageResult((await response.json()) as ApiSendMessageResult);
}

export async function bufferUserMessage(npcId: string, text: string): Promise<ChatSession | null> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages/buffer`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text })
    });
    if (!response.ok) throw new Error(`Message buffer failed: ${response.status}`);
    return mapSession((await response.json()) as ApiChatSession);
  } catch {
    return null;
  }
}

export async function replyToRecentMessages(npcId: string): Promise<SendMessageResult> {
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages/reply-recent`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!response.ok) throw new Error(`Recent reply request failed: ${response.status}`);
  return mapSendMessageResult((await response.json()) as ApiSendMessageResult);
}

export async function bufferImageMessage(npcId: string, file: File, caption: string): Promise<ChatSession | null> {
  try {
    const payload = await buildImageUploadPayload(file, caption);
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages/image/buffer`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`Image buffer failed: ${response.status}`);
    return mapSession((await response.json()) as ApiChatSession);
  } catch {
    return null;
  }
}

export async function sendMessageStream(
  npcId: string,
  text: string,
  handlers: StreamedReplyHandlers = {},
  topic?: SendMessageTopicContext
): Promise<SendMessageResult> {
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream"
    },
    signal: handlers.signal,
    body: JSON.stringify({
      text,
      topic_post_id: topic?.topicPostId || "",
      topic_anchor_id: topic?.topicAnchorId || "",
    })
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
        handlers.onAck?.(mapAckPayload(parsed.data as { npc_id: string; text: string }));
        continue;
      }
      if (parsed.event === "typing_start") {
        handlers.onTypingStart?.(mapTypingStartPayload(parsed.data as { duration_estimate: number }));
        continue;
      }
      if (parsed.event === "typing_stop") {
        handlers.onTypingStop?.();
        continue;
      }
      if (parsed.event === "reply_start") {
        handlers.onReplyStart?.(mapReplyStartPayload(parsed.data as ApiReplyStartPayload));
        continue;
      }
      if (parsed.event === "reply_delta") {
        const data = parsed.data as { id?: string; delta: string; is_new_bubble?: boolean; is_final_chunk?: boolean };
        handlers.onReplyDelta?.(data.delta, data.is_new_bubble ?? false, data.id, data.is_final_chunk ?? false);
        continue;
      }
      if (parsed.event === "reply_message") {
        const data = parsed.data as {
          id: string;
          sender: "npc" | "user";
          content_type: Message["contentType"];
          text: string;
          time: string;
          payload?: Record<string, unknown>;
          asset_emoji?: string;
          asset_label?: string;
          asset_tone?: string;
          image_url?: string;
          image_prompt?: string;
          is_new_bubble?: boolean;
        };
        handlers.onReplyMessage?.({
          id: data.id,
          sender: data.sender,
          contentType: data.content_type,
          text: data.text,
          time: data.time,
          payload: data.payload,
          assetEmoji: data.asset_emoji,
          assetLabel: data.asset_label,
          assetTone: data.asset_tone,
          imageUrl: data.image_url,
          imagePrompt: data.image_prompt,
          isNewBubble: data.is_new_bubble ?? true
        });
        continue;
      }
      if (parsed.event === "final") {
        finalResult = mapSendMessageResult(parsed.data as ApiSendMessageResult);
      }
    }
  }

  if (!finalResult) throw new Error("Stream finished without final payload");
  return finalResult;
}

export async function acknowledgeVisibleMessages(npcId: string, messageIds: string[]): Promise<void> {
  const uniqueIds = Array.from(new Set(messageIds.filter(Boolean)));
  if (uniqueIds.length === 0) return;
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages/ack-visible`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message_ids: uniqueIds }),
  });
  if (!response.ok) {
    throw new Error(`Visible message ack failed: ${response.status}`);
  }
}

export async function fetchUserProfile(): Promise<UserProfileSnapshot> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/user-profile`);
    if (!response.ok) throw new Error(`User profile request failed: ${response.status}`);
    const payload = await response.json() as { nickname: string; gender: string; red_packet_balance: number };
    return {
      nickname: payload.nickname ?? "",
      gender: payload.gender ?? "",
      redPacketBalance: payload.red_packet_balance ?? 888888
    };
  } catch {
    return { nickname: "", gender: "", redPacketBalance: 888888 };
  }
}

export async function updateUserProfile(nickname: string, gender: string): Promise<UserProfileSnapshot> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/user-profile`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nickname, gender })
    });
    if (!response.ok) throw new Error(`Update profile request failed: ${response.status}`);
    const payload = await response.json() as { nickname: string; gender: string; red_packet_balance: number };
    return {
      nickname: payload.nickname ?? "",
      gender: payload.gender ?? "",
      redPacketBalance: payload.red_packet_balance ?? 888888
    };
  } catch {
    return { nickname: "", gender: "", redPacketBalance: 888888 };
  }
}

export async function sendRedPacket(npcId: string, amount: number, blessing: string): Promise<RedPacketSendResult> {
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/red-packet`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amount, blessing })
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: "发送失败" }));
    throw new Error(err.detail || `Red packet request failed: ${response.status}`);
  }
  const payload = await response.json() as { message: ApiMessage; balance_after: number; session?: ApiChatSession };
  return {
    message: mapMessage(payload.message),
    balanceAfter: payload.balance_after,
    session: payload.session ? mapSession(payload.session) : undefined
  };
}

export async function bufferRedPacket(npcId: string, amount: number, blessing: string): Promise<RedPacketSendResult> {
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/red-packet/buffer`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amount, blessing })
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: "发送失败" }));
    throw new Error(err.detail || `Red packet buffer request failed: ${response.status}`);
  }
  const payload = await response.json() as { message: ApiMessage; balance_after: number; session?: ApiChatSession };
  return {
    message: mapMessage(payload.message),
    balanceAfter: payload.balance_after,
    session: payload.session ? mapSession(payload.session) : undefined
  };
}

export async function claimRedPacket(npcId: string, messageId: string): Promise<RedPacketClaimResult> {
  const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/messages/${messageId}/claim-red-packet`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({ detail: "领取失败" }));
    throw new Error(err.detail || `Claim red packet request failed: ${response.status}`);
  }
  const payload = await response.json() as { claimed: boolean; amount: number; balance_after: number; blessing: string };
  return {
    claimed: payload.claimed,
    amount: payload.amount,
    balanceAfter: payload.balance_after,
    blessing: payload.blessing,
  };
}

export async function claimReferralUnlock(npcId: string): Promise<ClaimReferralResult> {
  try {
    const response = await fetch(`${API_BASE_URL}/chat/sessions/${npcId}/referral/claim`, { method: "POST" });
    if (!response.ok) throw new Error(`Referral unlock request failed: ${response.status}`);
    const payload = (await response.json()) as ApiClaimReferralResult;
    return {
      session: mapSession(payload.session),
      contact: mapContact(payload.contact),
      unlockedNow: payload.unlocked_now,
      redirectTo: payload.redirect_to,
      welcomeMessage: payload.welcome_message
    };
  } catch {
    const fallbackContact = getFallbackContactById(npcId);
    return {
      session: getFallbackSessionView(npcId),
      contact: fallbackContact,
      unlockedNow: false,
      redirectTo: `/chat/${fallbackContact.id}`,
      welcomeMessage: ""
    };
  }
}

export function getContactById(npcId: string): Contact {
  return getFallbackContactById(npcId);
}

export function getFallbackContactsView(): Contact[] {
  return FALLBACK_CONTACTS.map((contact) => ({ ...contact }));
}

export function getFallbackSessionView(npcId: string): ChatSession {
  const contact = getFallbackContactById(npcId);
  return {
    contact,
    currentTime: new Date().toLocaleString("zh-CN"),
    messages: [
      {
        id: `${npcId}-fallback-1`,
        sender: "npc",
        contentType: "text",
        text: "后端暂时不可用，但前端合同已经切到新结构了。",
        time: "刚刚"
      }
    ],
    relationship: {
      stageCode: contact.relationshipStageCode,
      stageLabel: contact.relationshipLabel,
      trust: contact.trust,
      affinity: contact.affinity,
      tension: 0.3,
      mystery: 0.4,
      summary: "这是 fallback 会话，用来保证新合同在离线时也能渲染。",
      lastBreakpointSummary: "",
      lastBreakpointAt: "",
      lastVisibleStatus: contact.onlineStatus
    },
    memory: {
      summary: "fallback 模式下不提供真实记忆摘要。",
      taPerception: "",
      memoryEntries: [],
      refreshSourceTurn: 0,
      updatedAt: ""
    },
    secretState: {
      activeHints: [],
      revealedSecrets: []
    },
    visibleSignals: [],
    knownPeople: [],
    toolCapabilities: [],
    userProfile: { nickname: "", gender: "", redPacketBalance: 888888 }
  };
}

// eslint-disable-next-line @typescript-eslint/no-unused-vars
function buildFallbackMessageResult(npcId: string, _text?: string): SendMessageResult {
  return {
    session: getFallbackSessionView(npcId),
    source: "fallback",
    model: "offline-fallback",
    usedTools: [],
    safety: {
      status: "clear",
      category: "none",
      reason: "",
      userGuidance: ""
    },
    stateChanges: null
  };
}

function mapContact(contact: ApiContact): Contact {
  return {
    id: contact.id,
    name: contact.name,
    role: contact.role,
    mood: "",
    avatarUrl: contact.avatar_url ?? "",
    unread: contact.unread,
    relationshipLabel: contact.relationship_label,
    relationshipStageCode: contact.relationship_stage_code,
    lastMessage: contact.last_message,
    onlineStatus: contact.online_status,
    responseHint: contact.response_hint ?? "先顺着她此刻在意的事说，再把问题讲具体。",
    trust: contact.trust,
    affinity: contact.affinity
  };
}

function mapSession(session: ApiChatSession): ChatSession {
  return {
    contact: mapContact(session.contact),
    currentTime: session.current_time,
    messages: session.messages.map(mapMessage),
    relationship: {
      stageCode: session.relationship.stage_code,
      stageLabel: session.relationship.stage_label,
      trust: session.relationship.trust,
      affinity: session.relationship.affinity,
      tension: session.relationship.tension,
      mystery: session.relationship.mystery,
      summary: session.relationship.summary,
      lastBreakpointSummary: session.relationship.last_breakpoint_summary,
      lastBreakpointAt: session.relationship.last_breakpoint_at,
      lastVisibleStatus: session.relationship.last_visible_status
    },
    memory: {
      summary: session.memory.summary,
      taPerception: session.memory.ta_perception,
      memoryEntries: session.memory.memory_entries,
      refreshSourceTurn: session.memory.refresh_source_turn,
      updatedAt: session.memory.updated_at
    },
    secretState: {
      activeHints: session.secret_state.active_hints,
      revealedSecrets: session.secret_state.revealed_secrets
    },
    visibleSignals: session.visible_signals.map((signal) => ({
      id: signal.id,
      source: signal.source,
      summary: signal.summary,
      timeLabel: signal.time_label
    })),
    knownPeople: session.known_people.map((person) => ({
      npcId: person.npc_id,
      name: person.name,
      relationshipType: person.relationship_type,
      publicSummary: person.public_summary,
      privateBias: person.private_bias
    })),
    toolCapabilities: session.tool_capabilities.map((tool) => ({
      name: tool.name as ChatSession["toolCapabilities"][number]["name"],
      enabled: tool.enabled,
      label: tool.label
    })),
    userProfile: {
      nickname: session.user_profile?.nickname ?? "",
      gender: session.user_profile?.gender ?? "",
      redPacketBalance: session.user_profile?.red_packet_balance ?? 888888
    },
    momentActivityHint: session.moment_activity_hint
      ? {
          postId: session.moment_activity_hint.post_id,
          preview: session.moment_activity_hint.preview,
          publishedLabel: session.moment_activity_hint.published_label
        }
      : null
  };
}

function mapNpcArchive(archive: ApiNpcArchive): NpcArchive {
  return {
    profile: {
      id: archive.profile.id,
      slug: archive.profile.slug,
      name: archive.profile.name,
      age: archive.profile.age,
      gender: archive.profile.gender ?? "",
      occupation: archive.profile.occupation,
      roleLabel: archive.profile.role_label,
      avatarUrl: archive.profile.avatar_url,
      city: archive.profile.city,
      tagline: archive.profile.tagline,
      isUnlocked: archive.profile.is_unlocked,
      displayTags: archive.profile.display_tags,
      publicIdentity: archive.profile.public_identity,
      backgroundStory: archive.profile.background_story,
      socialPresence: archive.profile.social_presence,
      visualImpression: archive.profile.visual_impression,
      interactionStyle: archive.profile.interaction_style,
      caringStyle: archive.profile.caring_style,
      topicProfile: archive.profile.topic_profile,
      availabilityProfile: archive.profile.availability_profile,
      plotlineRecommendations: archive.profile.plotline_recommendations,
    },
    contact: mapContact(archive.contact),
    relationship: {
      stageCode: archive.relationship.stage_code,
      stageLabel: archive.relationship.stage_label,
      trust: archive.relationship.trust,
      affinity: archive.relationship.affinity,
      tension: archive.relationship.tension,
      mystery: archive.relationship.mystery,
      summary: archive.relationship.summary,
      lastBreakpointSummary: archive.relationship.last_breakpoint_summary,
      lastBreakpointAt: archive.relationship.last_breakpoint_at,
      lastVisibleStatus: archive.relationship.last_visible_status,
    },
    memory: {
      summary: archive.memory.summary,
      taPerception: archive.memory.ta_perception,
      memoryEntries: archive.memory.memory_entries,
      refreshSourceTurn: archive.memory.refresh_source_turn,
      updatedAt: archive.memory.updated_at,
    },
    secretState: {
      activeHints: archive.secret_state.active_hints,
      revealedSecrets: archive.secret_state.revealed_secrets,
    },
    visibleSignals: archive.visible_signals.map((signal) => ({
      id: signal.id,
      source: signal.source,
      summary: signal.summary,
      timeLabel: signal.time_label,
    })),
    knownPeople: archive.known_people.map((person) => ({
      npcId: person.npc_id,
      name: person.name,
      relationshipType: person.relationship_type,
      publicSummary: person.public_summary,
      privateBias: person.private_bias,
    })),
  };
}

function mapMessage(message: ApiMessage): Message {
  return {
    id: message.id,
    sender: message.sender,
    contentType: message.content_type,
    text: message.text,
    time: message.time,
    createdAt: message.created_at ?? "",
    visibleToNpc: message.visible_to_npc,
    payload: message.payload ?? {},
    assetId: message.asset_id,
    assetEmoji: message.asset_emoji,
    assetLabel: message.asset_label,
    assetTone: message.asset_tone,
    imageUrl: message.image_url,
    imagePrompt: message.image_prompt,
    deliveryStatus: message.delivery_status,
    readAt: message.read_at,
    stateChanges: message.state_changes ?? null
  };
}

function mapSendMessageResult(payload: ApiSendMessageResult): SendMessageResult {
  return {
    session: mapSession(payload.session),
    source: payload.source,
    model: payload.model,
    usedTools: payload.used_tools,
    safety: {
      status: payload.safety.status,
      category: payload.safety.category,
      reason: payload.safety.reason,
      userGuidance: payload.safety.user_guidance
    },
    stateChanges: payload.state_changes ?? null
  };
}

function parseSseEvent(chunk: string): { event: string; data: unknown } | null {
  const lines = chunk.split("\n");
  const eventLine = lines.find((line) => line.startsWith("event:"));
  const dataLines = lines.filter((line) => line.startsWith("data:"));
  if (!eventLine || dataLines.length === 0) return null;
  return {
    event: eventLine.slice("event:".length).trim(),
    data: JSON.parse(dataLines.map((line) => line.slice("data:".length).trim()).join("\n"))
  };
}

function mapAckPayload(payload: { npc_id: string; text: string }): StreamAckPayload {
  return { npcId: payload.npc_id, text: payload.text };
}

function mapTypingStartPayload(payload: { duration_estimate: number }): StreamTypingStartPayload {
  return { durationEstimate: payload.duration_estimate };
}

function mapReplyStartPayload(payload: ApiReplyStartPayload): StreamReplyStartPayload {
  return {
    source: payload.source,
    model: payload.model,
    usedTools: payload.used_tools,
    safety: {
      status: payload.safety.status,
      category: payload.safety.category,
      reason: payload.safety.reason,
      userGuidance: payload.safety.user_guidance
    }
  };
}

async function buildImageUploadPayload(file: File, caption: string): Promise<{
  image_base64: string;
  image_content_type: string;
  file_name: string;
  caption: string;
}> {
  const dataUrl = await readFileAsDataUrl(file);
  const [header, encoded = ""] = dataUrl.split(",", 2);
  const match = header.match(/^data:(.+);base64$/);
  if (!match || !encoded) {
    throw new Error("图片编码失败");
  }
  return {
    image_base64: encoded,
    image_content_type: match[1] || file.type || "image/jpeg",
    file_name: file.name,
    caption,
  };
}

function readFileAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("读取图片失败"));
    reader.readAsDataURL(file);
  });
}

const FALLBACK_CONTACTS: Contact[] = [
  {
    id: "sunian",
    name: "苏念",
    role: "海边影像策展人",
    mood: "🌊",
    avatarUrl: "/images/avatar-sunian.jpg",
    unread: 2,
    relationshipLabel: "特别关注",
    relationshipStageCode: "favorite",
    lastMessage: "今天的风很温柔，想分享给你",
    onlineStatus: "刚刚想起你",
    responseHint: "先顺着她分享的日常接，再把你真正的在意说出来。",
    trust: 0.72,
    affinity: 0.78
  },
  {
    id: "luchen",
    name: "陆沉",
    role: "独立建筑摄影师",
    mood: "🖤",
    avatarUrl: "/images/avatar-luchen.jpg",
    unread: 1,
    relationshipLabel: "信任建立期",
    relationshipStageCode: "trust_building",
    lastMessage: "下次一起去老地方。",
    onlineStatus: "夜里更容易出现",
    responseHint: "别催他把话说满，先接住他少说的那层意思。",
    trust: 0.44,
    affinity: 0.36
  },
  {
    id: "linwan",
    name: "林晚",
    role: "展览内容编辑",
    mood: "🎫",
    avatarUrl: "/images/avatar-linwan.jpg",
    unread: 0,
    relationshipLabel: "暧昧升温期",
    relationshipStageCode: "warming_up",
    lastMessage: "你上次推荐的展览我去看了。",
    onlineStatus: "最近总是晚回",
    responseHint: "先聊她真正有共鸣的那句，再聊她没说完的心事。",
    trust: 0.58,
    affinity: 0.62
  },
  {
    id: "zhouxing",
    name: "周行",
    role: "品牌策略合伙人",
    mood: "💼",
    avatarUrl: "/images/avatar-zhouxing.jpg",
    unread: 1,
    relationshipLabel: "合作共赢期",
    relationshipStageCode: "cooperation",
    lastMessage: "方案我放在你邮箱了。",
    onlineStatus: "刚开完会",
    responseHint: "先把重点讲具体，再把情绪补上，他会更愿意认真接。",
    trust: 0.53,
    affinity: 0.27
  },
  {
    id: "xuzhiyi",
    name: "许知意",
    role: "独立书店主理人",
    mood: "☕",
    avatarUrl: "/images/avatar-xuzhiyi.jpg",
    unread: 3,
    relationshipLabel: "暧昧升温期",
    relationshipStageCode: "warming_up",
    lastMessage: "周末有空吗？一起喝杯咖啡。",
    onlineStatus: "在等你回",
    responseHint: "别把她的温柔当成默认，认真接她给的留白。",
    trust: 0.49,
    affinity: 0.57
  },
  {
    id: "chenyu",
    name: "陈屿",
    role: "旅行专栏作者",
    mood: "🚗",
    avatarUrl: "/images/avatar-chenyu.jpg",
    unread: 0,
    relationshipLabel: "初识探索期",
    relationshipStageCode: "exploration",
    lastMessage: "海边的风景，记得拍给我看。",
    onlineStatus: "刚发完路上的照片",
    responseHint: "先说你看见了哪段风景，再说你想不想跟他一起去。",
    trust: 0.28,
    affinity: 0.22
  },
  {
    id: "shenyan",
    name: "沈砚",
    role: "纪录片编剧",
    mood: "📝",
    avatarUrl: "/images/avatar-shenyan.jpg",
    unread: 0,
    relationshipLabel: "信任建立期",
    relationshipStageCode: "trust_building",
    lastMessage: "有空聊聊人生理想？",
    onlineStatus: "深夜更容易出现",
    responseHint: "别急着给答案，先认真接他问到你心里的那句。",
    trust: 0.41,
    affinity: 0.25
  }
];

function getFallbackContactById(npcId: string): Contact {
  return FALLBACK_CONTACTS.find((contact) => contact.id === npcId) ?? FALLBACK_CONTACTS[0];
}
