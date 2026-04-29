import { derivePresenceSnapshot } from "../lib/presence";

export type Contact = {
  id: string;
  name: string;
  role: string;
  mood: string;
  avatarUrl?: string;
  unread: number;
  relationshipStage: string;
  lastMessage: string;
  onlineStatus: string;
  responseHint: string;
  trust: number;
};

export type Message = {
  id: string;
  sender: "npc" | "user" | "system";
  text: string;
  time: string;
  created_at?: string;
  content_type?: "text" | "image";
  asset_id?: string;
  asset_emoji?: string;
  asset_label?: string;
  asset_tone?: string;
  image_url?: string;
  image_prompt?: string;
};

export type SessionState = {
  trust: number;
  value: number;
  availability: number;
  dopamine: number;
  cortisol: number;
  oxytocin: number;
  serotonin: number;
  fear_of_loss: number;
};

export type MemorySnapshot = {
  summary: string;
  user_facts: string[];
  relationship_note: string;
  impression_tags: string[];
  updated_at: string;
  turns_since_refresh: number;
  rounds_until_refresh: number;
};

export type ProactiveSnapshot = {
  mode: "IDLE" | "PROACTIVE";
  has_pending: boolean;
  next_message_preview: string;
  next_due_in_seconds: number | null;
  scheduled_at: string;
  delivered_count: number;
};

export type ResponseMode = "NORMAL" | "COLD" | "BURST" | "IGNORE";
export type AgentState = "ENGAGED" | "OPEN" | "GUARDED" | "WITHDRAWN";
export type DeliveryMode = "immediate" | "delayed" | "silent";

export type ResponseProfile = {
  agent_state: AgentState;
  mode: ResponseMode;
  delivery_mode: DeliveryMode;
  reply_delay_ms: number;
  reply_style: string;
  length_hint: "short" | "medium" | "long";
  follow_up_probability: number;
  rationale: string;
};

export type ReferralSnapshot = {
  mode: "IDLE" | "AVAILABLE" | "CLAIMED";
  source_npc_id: string;
  source_npc_name: string;
  target_npc_id: string;
  target_npc_name: string;
  target_role: string;
  teaser: string;
  unlock_reason: string;
  claim_label: string;
};

export type ChatSession = {
  contact: Contact;
  messages: Message[];
  state: SessionState;
  memory: MemorySnapshot;
  proactive: ProactiveSnapshot;
  response_profile: ResponseProfile;
  referral: ReferralSnapshot;
};

export type ChannelPost = {
  id: string;
  author: string;
  authorNpcId: string;
  emotion: string;
  time: string;
  createdAt?: string;
  content: string;
  contentType?: "text" | "image";
  assetEmoji?: string;
  assetLabel?: string;
  assetTone?: string;
  imageUrl?: string;
  imagePrompt?: string;
  teaser: string;
  greetLabel: string;
  unlockNpcId?: string;
  isContactUnlocked: boolean;
  reactions: { emoji: string; count: number }[];
};

type SeedChannelPost = Omit<ChannelPost, "isContactUnlocked" | "greetLabel"> & {
  baseGreetLabel: string;
};

const contactSeed: Contact[] = [
  {
    id: "chenpi",
    name: "陈皮",
    role: "大学损友",
    mood: "🔥",
    unread: 2,
    relationshipStage: "Stage 2",
    lastMessage: "行啊，那你先讲讲今天到底被谁气到了。",
    onlineStatus: "在线",
    responseHint: "接得住吐槽时会明显变得话多",
    trust: 0.46
  },
  {
    id: "linyue",
    name: "林悦",
    role: "大学暧昧",
    mood: "☁️",
    unread: 0,
    relationshipStage: "Stage 1",
    lastMessage: "你别急着解释，我只是想知道你最近过得怎么样。",
    onlineStatus: "离开中",
    responseHint: "先共情再追问更容易获得回应",
    trust: 0.31
  },
  {
    id: "zhouyuan",
    name: "周远",
    role: "公司前辈",
    mood: "🎧",
    unread: 0,
    relationshipStage: "Stage 1",
    lastMessage: "刚开完会，晚点聊。",
    onlineStatus: "忙碌",
    responseHint: "尊重边界时会更愿意接话",
    trust: 0.22
  },
  {
    id: "tangning",
    name: "唐宁",
    role: "地下乐队主唱",
    mood: "🎸",
    unread: 0,
    relationshipStage: "Stage 1",
    lastMessage: "",
    onlineStatus: "神隐",
    responseHint: "先聊作品和现场，比直接套近乎有效",
    trust: 0.18
  },
  {
    id: "suhe",
    name: "苏荷",
    role: "摄影社学姐",
    mood: "📷",
    unread: 0,
    relationshipStage: "Stage 1",
    lastMessage: "",
    onlineStatus: "潜水",
    responseHint: "具体观察比空泛赞美更能让她接话",
    trust: 0.2
  }
];

const unlockedContactIds = new Set(["chenpi", "linyue", "zhouyuan"]);

const starterMessages: Record<string, string> = {
  tangning: "你刚刚是在频道里和我打招呼的人？那你先说，你到底听到了什么。",
  suhe: "你看懂那张照片哪里不安静了吗？如果看懂了，我们可以继续聊。"
};

type StoredMemorySnapshot = Omit<MemorySnapshot, "turns_since_refresh" | "rounds_until_refresh"> & {
  refreshedAtUserTurn: number;
};

type FallbackInteractionFit = "GOOD" | "NEUTRAL" | "OFF" | "TRIGGER";

type StoredProactiveJob = {
  text: string;
  dueAt: number;
  scheduledAt: string;
  trigger: FallbackInteractionFit;
};

type StoredProactiveState = {
  pendingJob: StoredProactiveJob | null;
  deliveredCount: number;
};

type ImageMessagePayload = {
  asset_id: string;
  asset_emoji: string;
  asset_label: string;
  asset_tone: string;
};

export const conversations: Record<string, Message[]> = {
  chenpi: [
    { id: "c1", sender: "npc", text: "今天又在公司当夹心饼干？", time: "20:10" },
    { id: "c2", sender: "user", text: "差不多，领导和客户轮流上强度。", time: "20:11" },
    { id: "c3", sender: "npc", text: "这句我信。你现在想吐槽，还是想被我骂醒？", time: "20:11" },
    { id: "c4", sender: "system", text: "情感反馈：你接住了陈皮最在意的工作压力话题，下一轮更容易秒回。", time: "20:11" }
  ],
  linyue: [
    { id: "l1", sender: "npc", text: "最近加班很凶？你朋友圈都安静了。", time: "19:42" },
    { id: "l2", sender: "user", text: "还好。你怎么突然问这个？", time: "19:44" },
    { id: "l3", sender: "npc", text: "没什么，就是路过你以前常去的那家店。", time: "19:46" }
  ],
  zhouyuan: [
    { id: "z1", sender: "npc", text: "新人别太急着证明自己，先把活做稳。", time: "18:30" },
    { id: "z2", sender: "user", text: "明白，我会注意分寸。", time: "18:32" },
    { id: "z3", sender: "npc", text: "嗯，这样说话我就听得进去。", time: "18:33" }
  ],
  tangning: [],
  suhe: []
};

const fallbackStateStore: Record<string, SessionState> = {
  chenpi: {
    trust: 0.46,
    value: 0.52,
    availability: 0.64,
    dopamine: 0.58,
    cortisol: 0.24,
    oxytocin: 0.37,
    serotonin: 0.49,
    fear_of_loss: 0.16
  },
  linyue: {
    trust: 0.31,
    value: 0.36,
    availability: 0.32,
    dopamine: 0.35,
    cortisol: 0.38,
    oxytocin: 0.29,
    serotonin: 0.45,
    fear_of_loss: 0.12
  },
  zhouyuan: {
    trust: 0.22,
    value: 0.34,
    availability: 0.21,
    dopamine: 0.26,
    cortisol: 0.41,
    oxytocin: 0.18,
    serotonin: 0.53,
    fear_of_loss: 0.08
  },
  tangning: {
    trust: 0.18,
    value: 0.28,
    availability: 0.16,
    dopamine: 0.33,
    cortisol: 0.47,
    oxytocin: 0.14,
    serotonin: 0.42,
    fear_of_loss: 0.09
  },
  suhe: {
    trust: 0.2,
    value: 0.31,
    availability: 0.24,
    dopamine: 0.29,
    cortisol: 0.36,
    oxytocin: 0.16,
    serotonin: 0.48,
    fear_of_loss: 0.11
  }
};

const fallbackLastInteractionFit: Record<string, FallbackInteractionFit> = {
  chenpi: "GOOD",
  linyue: "NEUTRAL",
  zhouyuan: "NEUTRAL",
  tangning: "NEUTRAL",
  suhe: "NEUTRAL"
};

const fallbackMemoryStore: Record<string, StoredMemorySnapshot> = {
  chenpi: {
    summary: "陈皮已经记住你最近常被工作和加班消耗，也知道你更容易在被接住后继续往下说。",
    user_facts: ["你最近反复提到工作压力和加班消耗", "你更愿意先吐槽，再慢慢整理问题"],
    relationship_note: "陈皮对你已经有基础熟悉感，关系在 Stage 2 的稳定建立期。",
    impression_tags: ["feels_safe", "wants_to_continue"],
    updated_at: "04-27 20:11",
    refreshedAtUserTurn: 1
  },
  linyue: {
    summary: "林悦记得你最近状态收着，不太会主动多说，但会在被认真问近况时接一点。",
    user_facts: ["你最近说话偏克制，不会轻易摊开情绪", "你对突然的追问会先本能防守一下"],
    relationship_note: "林悦还在观察你会不会稳定共情，目前仍是低压试探阶段。",
    impression_tags: ["still_observing"],
    updated_at: "04-27 19:46",
    refreshedAtUserTurn: 1
  },
  zhouyuan: {
    summary: "周远记得你会主动示弱请教，也知道你对分寸和工作建议这类话题更愿意认真接。",
    user_facts: ["你会主动表达自己还在摸索分寸", "你对工作复盘类建议接受度较高"],
    relationship_note: "周远把你放在可培养但仍需观察的位置。",
    impression_tags: ["still_observing"],
    updated_at: "04-27 18:33",
    refreshedAtUserTurn: 1
  },
  tangning: createEmptyStoredMemory(),
  suhe: createEmptyStoredMemory()
};

const fallbackProactiveStore: Record<string, StoredProactiveState> = {
  chenpi: { pendingJob: null, deliveredCount: 0 },
  linyue: { pendingJob: null, deliveredCount: 0 },
  zhouyuan: { pendingJob: null, deliveredCount: 0 },
  tangning: { pendingJob: null, deliveredCount: 0 },
  suhe: { pendingJob: null, deliveredCount: 0 }
};

const channelPostSeed: SeedChannelPost[] = [
  {
    id: "p1",
    author: "周远",
    authorNpcId: "zhouyuan",
    emotion: "💼",
    time: "今天 18:20",
    content: "有时候不是你能力不够，是你根本不知道这公司到底想要一个什么样的人。",
    teaser: "适合从工作复盘切入",
    baseGreetLabel: "去私聊",
    reactions: [
      { emoji: "👍", count: 18 },
      { emoji: "🫂", count: 6 },
      { emoji: "😮", count: 3 }
    ]
  },
  {
    id: "p2",
    author: "林悦",
    authorNpcId: "linyue",
    emotion: "🌧",
    time: "今天 21:05",
    content: "雨夜最奇怪，明明什么都没发生，却总觉得自己像在等一个迟到很久的人。",
    teaser: "先共情比追问有效",
    baseGreetLabel: "去私聊",
    reactions: [
      { emoji: "💙", count: 12 },
      { emoji: "🌧", count: 8 }
    ]
  },
  {
    id: "p3",
    author: "唐宁",
    authorNpcId: "tangning",
    emotion: "🎸",
    time: "今晚 22:14",
    content: "演完下台以后最吵的不是观众，是脑子里那句‘刚刚到底有没有唱准’。",
    teaser: "从舞台感受切入更容易被接住",
    baseGreetLabel: "打个招呼，解锁联系人",
    unlockNpcId: "tangning",
    reactions: [
      { emoji: "🔥", count: 16 },
      { emoji: "🎧", count: 9 }
    ]
  },
  {
    id: "p4",
    author: "苏荷",
    authorNpcId: "suhe",
    emotion: "📷",
    time: "凌晨 00:16",
    contentType: "image",
    assetEmoji: "📷",
    assetLabel: "凌晨路灯下的阴影",
    assetTone: "moody",
    content: "照片最诚实的地方，是它会把你故意忽略的那一块阴影留得特别清楚。",
    teaser: "聊细节观察，比夸好看更有效",
    baseGreetLabel: "打个招呼，解锁联系人",
    unlockNpcId: "suhe",
    reactions: [
      { emoji: "📷", count: 13 },
      { emoji: "🖤", count: 5 }
    ]
  }
];

export function getFallbackContacts(): Contact[] {
  return contactSeed
    .filter((contact) => unlockedContactIds.has(contact.id))
    .map((contact) => hydrateFallbackContact(contact.id));
}

export function getFallbackContactById(npcId: string): Contact {
  const fallback = contactSeed.find((contact) => contact.id === npcId) ?? contactSeed[0];
  return hydrateFallbackContact(fallback.id);
}

export function getFallbackChannelPosts(): ChannelPost[] {
  return channelPostSeed.map((post) => {
    const isContactUnlocked = !post.unlockNpcId || unlockedContactIds.has(post.unlockNpcId);

    return {
      ...post,
      greetLabel: isContactUnlocked ? "去私聊" : post.baseGreetLabel,
      isContactUnlocked,
      reactions: post.reactions.map((reaction) => ({ ...reaction }))
    };
  });
}

export function reactToFallbackChannelPost(postId: string, emoji: string): ChannelPost | undefined {
  const post = channelPostSeed.find((item) => item.id === postId);
  if (!post) return undefined;

  const existingReaction = post.reactions.find((reaction) => reaction.emoji === emoji);
  if (existingReaction) {
    existingReaction.count += 1;
  } else {
    post.reactions.push({ emoji, count: 1 });
  }

  return getFallbackChannelPosts().find((item) => item.id === postId);
}

export function unlockFallbackContactFromPost(postId: string): {
  post: ChannelPost;
  contact: Contact;
  unlockedNow: boolean;
  welcomeMessage: string;
} | null {
  const post = channelPostSeed.find((item) => item.id === postId);
  if (!post) return null;

  const npcId = post.unlockNpcId ?? post.authorNpcId;
  const contact = contactSeed.find((item) => item.id === npcId);
  if (!contact) return null;

  const unlockedNow = !unlockedContactIds.has(npcId);
  if (unlockedNow) {
    unlockedContactIds.add(npcId);
    contact.onlineStatus = "刚上线";
    contact.unread = 1;
    contact.lastMessage = starterMessages[npcId] ?? `你刚刚是来和 ${contact.name} 打招呼的人？`;

    if (conversations[npcId].length === 0) {
      conversations[npcId].push({
        id: `${npcId}-intro`,
        sender: "npc",
        text: contact.lastMessage,
        time: getTimeLabel()
      });
    }
  }

  return {
    post: getFallbackChannelPosts().find((item) => item.id === postId) ?? getFallbackChannelPosts()[0],
    contact: { ...contact },
    unlockedNow,
    welcomeMessage: starterMessages[npcId] ?? contact.lastMessage
  };
}

export function getFallbackSession(npcId: string): ChatSession {
  const contact = hydrateFallbackContact(npcId);
  deliverDueFallbackProactive(npcId, contact);
  const interactionFit = fallbackLastInteractionFit[contact.id] ?? "NEUTRAL";

  return {
    contact: { ...contact },
    messages: (conversations[contact.id] ?? []).map((message) => ({ ...message })),
    state: { ...fallbackStateStore[contact.id] },
    memory: getFallbackMemorySnapshot(contact.id),
    proactive: getFallbackProactiveSnapshot(contact.id),
    response_profile: buildFallbackResponseProfile(fallbackStateStore[contact.id], interactionFit, contact.responseHint),
    referral: getFallbackReferralSnapshot(contact.id)
  };
}

export function persistFallbackConversationRound(
  npcId: string,
  payload: {
    userText: string;
    npcReply: string;
    feedback: string;
    nextState: SessionState;
    interactionFit: FallbackInteractionFit;
    imageMessage?: ImageMessagePayload | null;
  }
): ChatSession {
  const createdAt = new Date().toISOString();
  const time = getTimeLabel(createdAt);
  const contact = getMutableFallbackContact(npcId);

  conversations[npcId].push({ id: `user-${Date.now()}`, sender: "user", text: payload.userText, time, created_at: createdAt });
  conversations[npcId].push({
    id: `npc-${Date.now()}-reply`,
    sender: "npc",
    text: payload.npcReply,
    time,
    created_at: createdAt
  });
  if (payload.imageMessage) {
    conversations[npcId].push({
      id: `npc-${Date.now()}-image`,
      sender: "npc",
      text: "",
      time,
      created_at: createdAt,
      content_type: "image",
      asset_id: payload.imageMessage.asset_id,
      asset_emoji: payload.imageMessage.asset_emoji,
      asset_label: payload.imageMessage.asset_label,
      asset_tone: payload.imageMessage.asset_tone
    });
  }
  conversations[npcId].push({
    id: `sys-${Date.now()}-feedback`,
    sender: "system",
    text: payload.feedback,
    time,
    created_at: createdAt
  });

  fallbackStateStore[npcId] = { ...payload.nextState };
  fallbackLastInteractionFit[npcId] = payload.interactionFit;
  contact.trust = payload.nextState.trust;
  contact.lastMessage = payload.imageMessage ? `[表情包] ${payload.imageMessage.asset_label}` : payload.npcReply;
  contact.relationshipStage = relationshipStageFor(payload.nextState.trust, payload.nextState.value, payload.nextState.oxytocin);

  refreshFallbackMemory(npcId, contact.name, contact.relationshipStage, payload.nextState);
  refreshFallbackProactive(npcId, contact, payload.nextState, payload.interactionFit);
  return getFallbackSession(npcId);
}

export function persistFallbackSafetyRound(
  npcId: string,
  payload: {
    userText: string;
    npcReply: string;
    feedback: string;
  }
): ChatSession {
  const createdAt = new Date().toISOString();
  const time = getTimeLabel(createdAt);
  const contact = getMutableFallbackContact(npcId);

  conversations[npcId].push(
    { id: `user-${Date.now()}`, sender: "user", text: payload.userText, time, created_at: createdAt },
    { id: `npc-${Date.now()}-reply`, sender: "npc", text: payload.npcReply, time, created_at: createdAt },
    { id: `sys-${Date.now()}-feedback`, sender: "system", text: payload.feedback, time, created_at: createdAt }
  );

  fallbackProactiveStore[npcId].pendingJob = null;
  fallbackLastInteractionFit[npcId] = "NEUTRAL";
  contact.lastMessage = payload.npcReply;
  contact.unread = 0;

  return getFallbackSession(npcId);
}

export function unlockFallbackContactFromReferral(sourceNpcId: string): {
  session: ChatSession;
  contact: Contact;
  unlockedNow: boolean;
  redirectTo: string;
  welcomeMessage: string;
} | null {
  const sourceContact = getMutableFallbackContact(sourceNpcId);
  const referral = getFallbackReferralSnapshot(sourceNpcId);
  if (referral.mode !== "AVAILABLE" || !referral.target_npc_id) {
    return null;
  }

  const targetContact = getMutableFallbackContact(referral.target_npc_id);
  const unlockedNow = !unlockedContactIds.has(targetContact.id);
  if (unlockedNow) {
    unlockedContactIds.add(targetContact.id);
    conversations[sourceNpcId].push({
      id: `${sourceNpcId}-referral-${Date.now()}`,
      sender: "system",
      text: buildFallbackReferralSystemText(sourceContact.name, targetContact.name),
      time: getTimeLabel()
    });
    targetContact.onlineStatus = "刚上线";
    targetContact.unread = 1;
    targetContact.lastMessage = starterMessages[targetContact.id] ?? `你刚刚是来和 ${targetContact.name} 打招呼的人？`;

    if (conversations[targetContact.id].length === 0) {
      conversations[targetContact.id].push({
        id: `${targetContact.id}-intro`,
        sender: "npc",
        text: targetContact.lastMessage,
        time: getTimeLabel()
      });
    }
  }

  return {
    session: getFallbackSession(sourceNpcId),
    contact: { ...targetContact },
    unlockedNow,
    redirectTo: `/chat/${targetContact.id}`,
    welcomeMessage: starterMessages[targetContact.id] ?? targetContact.lastMessage
  };
}

function getTimeLabel(dateInput: string | number | Date = Date.now()): string {
  return new Date(dateInput).toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false
  });
}

function getFallbackMemorySnapshot(npcId: string): MemorySnapshot {
  const stored = fallbackMemoryStore[npcId];
  const userTurnCount = getFallbackUserTurnCount(npcId);

  return {
    summary: stored.summary,
    user_facts: [...stored.user_facts],
    relationship_note: stored.relationship_note,
    impression_tags: [...stored.impression_tags],
    updated_at: stored.updated_at,
    turns_since_refresh: Math.max(0, userTurnCount - stored.refreshedAtUserTurn),
    rounds_until_refresh: userTurnCount === 0 ? 10 : (10 - (userTurnCount % 10)) % 10
  };
}

function getFallbackProactiveSnapshot(npcId: string): ProactiveSnapshot {
  const stored = fallbackProactiveStore[npcId];
  if (!stored.pendingJob) {
    return {
      mode: "IDLE",
      has_pending: false,
      next_message_preview: "",
      next_due_in_seconds: null,
      scheduled_at: "",
      delivered_count: stored.deliveredCount
    };
  }

  const seconds = Math.max(0, Math.ceil((stored.pendingJob.dueAt - Date.now()) / 1000));
  const preview =
    stored.pendingJob.text.length > 22 ? `${stored.pendingJob.text.slice(0, 22)}...` : stored.pendingJob.text;

  return {
    mode: "PROACTIVE",
    has_pending: true,
    next_message_preview: preview,
    next_due_in_seconds: seconds,
    scheduled_at: stored.pendingJob.scheduledAt,
    delivered_count: stored.deliveredCount
  };
}

function getFallbackReferralSnapshot(npcId: string): ReferralSnapshot {
  const contact = hydrateFallbackContact(npcId);
  const rule = getFallbackReferralRule(npcId);
  if (!rule) {
    return createIdleReferral(contact.id, contact.name);
  }

  const targetContact = hydrateFallbackContact(rule.targetNpcId);
  const isUnlocked = unlockedContactIds.has(rule.targetNpcId);
  const isAvailable = isUnlocked || rule.isAvailable(fallbackStateStore[npcId]);
  if (!isAvailable) {
    return createIdleReferral(contact.id, contact.name);
  }

  return {
    mode: isUnlocked ? "CLAIMED" : "AVAILABLE",
    source_npc_id: contact.id,
    source_npc_name: contact.name,
    target_npc_id: targetContact.id,
    target_npc_name: targetContact.name,
    target_role: targetContact.role,
    teaser: rule.teaser,
    unlock_reason: rule.unlockReason,
    claim_label: isUnlocked ? "去私聊" : rule.claimLabel
  };
}

function refreshFallbackMemory(npcId: string, contactName: string, relationshipStage: string, state: SessionState) {
  const userTurnCount = getFallbackUserTurnCount(npcId);
  const current = fallbackMemoryStore[npcId];
  if (userTurnCount === 0 || userTurnCount % 10 !== 0 || current.refreshedAtUserTurn === userTurnCount) {
    return;
  }

  const userTexts = conversations[npcId]
    .filter((message) => message.sender === "user")
    .slice(-6)
    .map((message) => message.text);

  const facts = extractFallbackFacts(userTexts);
  fallbackMemoryStore[npcId] = {
    summary: facts.length
      ? `${contactName} 已经开始稳定记住你最近反复聊到的重点，也会拿这些线索判断该怎么接你。`
      : `${contactName} 对你的中程记忆开始成形，但目前更多记住的是你们互动的整体气氛。`,
    user_facts: facts,
    relationship_note: buildFallbackRelationshipNote(contactName, relationshipStage, state),
    impression_tags: buildFallbackImpressionTags(state),
    updated_at: getMonthDayTimeLabel(),
    refreshedAtUserTurn: userTurnCount
  };
}

function refreshFallbackProactive(
  npcId: string,
  contact: Contact,
  state: SessionState,
  interactionFit: FallbackInteractionFit
) {
  if (interactionFit === "OFF" || interactionFit === "TRIGGER") {
    fallbackProactiveStore[npcId].pendingJob = null;
    return;
  }

  const plan = buildFallbackProactivePlan(contact, state, interactionFit);
  if (!plan) {
    fallbackProactiveStore[npcId].pendingJob = null;
    return;
  }

  fallbackProactiveStore[npcId].pendingJob = {
    text: plan.text,
    dueAt: Date.now() + plan.delaySeconds * 1000,
    scheduledAt: getTimeLabel(),
    trigger: interactionFit
  };
}

function getMutableFallbackContact(npcId: string): Contact {
  return contactSeed.find((contact) => contact.id === npcId) ?? contactSeed[0];
}

function hydrateFallbackContact(npcId: string): Contact {
  const base = getMutableFallbackContact(npcId);
  const proactive = getFallbackProactiveSnapshot(base.id);
  const presence = derivePresenceSnapshot({
    state: fallbackStateStore[base.id],
    unreadCount: base.unread,
    proactive,
    lastInteractionFit: fallbackLastInteractionFit[base.id] ?? "NEUTRAL",
    messages: conversations[base.id] ?? []
  });

  return {
    ...base,
    onlineStatus: presence.onlineStatus,
    mood: presence.mood
  };
}

function deliverDueFallbackProactive(npcId: string, contact: Contact) {
  const proactiveState = fallbackProactiveStore[npcId];
  const job = proactiveState.pendingJob;
  if (!job || job.dueAt > Date.now()) {
    return;
  }

  const createdAt = new Date().toISOString();
  conversations[npcId].push({
    id: `${npcId}-proactive-${Date.now()}`,
    sender: "npc",
    text: job.text,
    time: getTimeLabel(createdAt),
    created_at: createdAt
  });
  proactiveState.pendingJob = null;
  proactiveState.deliveredCount += 1;
  contact.onlineStatus = "刚刚找你";
  contact.unread += 1;
  contact.lastMessage = job.text;
}

function extractFallbackFacts(userTexts: string[]): string[] {
  const text = userTexts.join(" ");
  const facts: string[] = [];

  if (text.includes("工作") || text.includes("加班") || text.includes("领导")) {
    facts.push("你最近反复提到工作压力和加班消耗");
  }
  if (text.includes("累") || text.includes("烦") || text.includes("压力")) {
    facts.push("你这段时间情绪压力偏高，需要先被接住");
  }
  if (text.includes("建议") || text.includes("请教") || text.includes("复盘")) {
    facts.push("你会在犹豫时主动寻求建议和方向感");
  }

  for (const rawText of [...userTexts].reverse()) {
    const compact = rawText.trim();
    if (!compact) continue;
    const clipped = compact.length > 28 ? `${compact.slice(0, 28)}...` : compact;
    const candidate = `你最近直接说过：${clipped}`;
    if (!facts.includes(candidate)) {
      facts.push(candidate);
    }
    if (facts.length >= 4) break;
  }

  return facts.slice(0, 4);
}

function buildFallbackRelationshipNote(contactName: string, relationshipStage: string, state: SessionState): string {
  if (state.trust >= 0.62 && state.value >= 0.55) {
    return `${contactName} 已经把你放进重要互动圈，会更在意你的反馈。`;
  }
  if (state.trust >= 0.4 || state.value >= 0.4) {
    return `${contactName} 对你有持续兴趣，目前处在 ${relationshipStage} 的建立期。`;
  }
  if (state.availability < 0.28 || state.cortisol > 0.5) {
    return `${contactName} 还在试探你是否安全，当前更容易因为压力而缩回去。`;
  }
  return `${contactName} 暂时把你放在观察位，关系仍需要更多稳定轮次来沉淀。`;
}

function buildFallbackImpressionTags(state: SessionState): string[] {
  const tags: string[] = [];
  if (state.trust >= 0.55) tags.push("feels_safe");
  if (state.availability >= 0.55) tags.push("wants_to_continue");
  if (state.dopamine >= 0.55) tags.push("emotionally_activated");
  if (state.cortisol >= 0.55) tags.push("guarded");
  if (state.fear_of_loss >= 0.35) tags.push("fear_of_distance");
  if (tags.length === 0) tags.push("still_observing");
  return tags;
}

function buildFallbackProactivePlan(
  contact: Contact,
  state: SessionState,
  interactionFit: FallbackInteractionFit
): { delaySeconds: number; text: string } | null {
  if (state.availability < 0.28 && state.trust < 0.32) {
    return null;
  }

  if (interactionFit === "GOOD") {
    if (contact.id === "chenpi") {
      return { delaySeconds: 18, text: "我刚又想起你刚那句了。你今天到底是被哪一步整破防的？" };
    }
    if (contact.id === "linyue") {
      return { delaySeconds: 28, text: "刚刚那段我其实记住了。你现在有比刚才好一点吗？" };
    }
    if (contact.id === "zhouyuan") {
      return { delaySeconds: 36, text: "刚才那事你别只停在情绪上。晚点我可以陪你过一遍重点。" };
    }
    if (contact.id === "tangning") {
      return { delaySeconds: 22, text: "你刚才那句不像客套。我想听你再说细一点。" };
    }
    return { delaySeconds: 26, text: "我后来又回想了一下你刚才说的那句。你要是还在，我们继续。" };
  }

  if (state.trust >= 0.45 || state.value >= 0.42) {
    if (contact.id === "chenpi") {
      return { delaySeconds: 42, text: "行，我先不吵你。你要是晚点还想吐槽，就回来敲我。" };
    }
    if (contact.id === "linyue") {
      return { delaySeconds: 54, text: "我先把话放这儿。你如果想继续说近况，我会在。" };
    }
    if (contact.id === "zhouyuan") {
      return { delaySeconds: 60, text: "等你理清一点再来找我。别急着把自己逼太紧。" };
    }
    return { delaySeconds: 48, text: "我先不追着问，但这话题我还记着。你想继续的时候再来。" };
  }

  return null;
}

function getFallbackUserTurnCount(npcId: string): number {
  return conversations[npcId].filter((message) => message.sender === "user").length;
}

function relationshipStageFor(trust: number, value: number, oxytocin: number): string {
  if (trust > 0.8) return "Stage 4";
  if (trust > 0.58 && oxytocin > 0.45 && value > 0.5) return "Stage 3";
  if (trust >= 0.3 || value >= 0.36) return "Stage 2";
  return "Stage 1";
}

function getFallbackReferralRule(npcId: string):
  | {
      targetNpcId: string;
      teaser: string;
      unlockReason: string;
      claimLabel: string;
      isAvailable: (state: SessionState) => boolean;
    }
  | null {
  if (npcId === "chenpi") {
    return {
      targetNpcId: "tangning",
      teaser: "你这种能接住情绪的人，唐宁大概率会愿意回你第二句。",
      unlockReason: "陈皮觉得你能听懂舞台和情绪里的弯弯绕绕，愿意把唐宁引给你。",
      claimLabel: "解锁唐宁",
      isAvailable: (state) => state.trust >= 0.5 || state.value >= 0.55
    };
  }

  if (npcId === "linyue") {
    return {
      targetNpcId: "suhe",
      teaser: "如果你愿意从细节慢慢聊，苏荷会比表面上更容易接住你。",
      unlockReason: "林悦开始相信你不是只会追问的人，所以愿意把苏荷介绍给你。",
      claimLabel: "解锁苏荷",
      isAvailable: (state) => state.trust >= 0.36 || state.availability >= 0.36
    };
  }

  return null;
}

function createEmptyStoredMemory(): StoredMemorySnapshot {
  return {
    summary: "中程记忆还没形成，TA 目前更多依赖短程上下文接你的话。",
    user_facts: [],
    relationship_note: "再多聊几轮，系统会开始沉淀更稳定的关系记忆。",
    impression_tags: ["memory_thin"],
    updated_at: "",
    refreshedAtUserTurn: 0
  };
}

function getMonthDayTimeLabel(): string {
  const now = new Date();
  return `${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")} ${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`;
}

function createIdleReferral(sourceNpcId: string, sourceNpcName: string): ReferralSnapshot {
  return {
    mode: "IDLE",
    source_npc_id: sourceNpcId,
    source_npc_name: sourceNpcName,
    target_npc_id: "",
    target_npc_name: "",
    target_role: "",
    teaser: "",
    unlock_reason: "",
    claim_label: ""
  };
}

function buildFallbackReferralSystemText(sourceName: string, targetName: string): string {
  return `关系推进：${sourceName} 把 ${targetName} 引给你了。新的联系人已经出现在列表里。`;
}

function buildFallbackResponseProfile(
  state: SessionState,
  interactionFit: FallbackInteractionFit,
  responseHint: string
): ResponseProfile {
  const mode = fallbackResponseModeFor(state, interactionFit);

  if (mode === "BURST") {
    return {
      agent_state: "ENGAGED",
      mode,
      delivery_mode: "immediate",
      reply_delay_ms: 900,
      reply_style: "会更快、更长，也更容易主动追问一句。",
      length_hint: "long",
      follow_up_probability: 0.78,
      rationale: `当前可接近性和正向情绪都比较高，更容易进入热络追聊。${responseHint}`
    };
  }

  if (mode === "COLD") {
    return {
      agent_state: "GUARDED",
      mode,
      delivery_mode: "delayed",
      reply_delay_ms: interactionFit === "OFF" ? 12000 : 9000,
      reply_style: "会压缩成短句，减少情绪暴露，尽量不展开。",
      length_hint: "short",
      follow_up_probability: 0.12,
      rationale: `当前状态偏防守，对方更可能保留最低限度回应。${responseHint}`
    };
  }

  if (mode === "IGNORE") {
    return {
      agent_state: "WITHDRAWN",
      mode,
      delivery_mode: "silent",
      reply_delay_ms: 45000,
      reply_style: "可能延迟很久才回，甚至只丢下一句止损式回应。",
      length_hint: "short",
      follow_up_probability: 0.02,
      rationale: "当前互动被判定为明显踩边界或高压状态，对方会优先抽离。"
    };
  }

  return {
    agent_state: "OPEN",
    mode,
    delivery_mode: "immediate",
    reply_delay_ms: interactionFit === "GOOD" ? 1600 : 3500,
    reply_style: "回复节奏自然，长度中等，偶尔会顺着话题多接一句。",
    length_hint: "medium",
    follow_up_probability: interactionFit === "GOOD" ? 0.42 : 0.24,
    rationale:
      interactionFit === "GOOD"
        ? `当前状态允许继续正常聊天，而且更容易把话接热。${responseHint}`
        : "当前关系没有明显升温或降温，维持普通聊天节奏。"
  };
}

function buildFallbackImageMessage(
  npcId: string,
  interactionFit: FallbackInteractionFit,
  responseMode: ResponseMode
): ImageMessagePayload | null {
  if (interactionFit !== "GOOD" && interactionFit !== "NEUTRAL") return null;

  if (npcId === "chenpi") {
    if (responseMode === "BURST") {
      return { asset_id: "chenpi_burst_laugh", asset_emoji: "🤣", asset_label: "笑死我了", asset_tone: "chaotic" };
    }
    if (interactionFit === "GOOD") {
      return { asset_id: "chenpi_support_pat", asset_emoji: "🫳", asset_label: "先拍一拍", asset_tone: "supportive" };
    }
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

function fallbackResponseModeFor(state: SessionState, interactionFit: FallbackInteractionFit): ResponseMode {
  if (interactionFit === "TRIGGER") {
    if (state.cortisol >= 0.45 || state.availability <= 0.24) {
      return "IGNORE";
    }
    return "COLD";
  }

  if (interactionFit === "OFF") {
    return "COLD";
  }

  if (interactionFit === "GOOD") {
    if (state.availability >= 0.52 && (state.trust >= 0.42 || state.dopamine >= 0.52 || state.value >= 0.48)) {
      return "BURST";
    }
    return "NORMAL";
  }

  if (state.availability <= 0.2 || state.cortisol >= 0.58) {
    return "COLD";
  }

  return "NORMAL";
}
