export type Contact = {
  id: string;
  name: string;
  role: string;
  mood?: string;
  avatarUrl?: string;
  unread: number;
  relationshipLabel: string;
  relationshipStageCode: string;
  lastMessage: string;
  onlineStatus: string;
  responseHint?: string;
  trust: number;
  affinity: number;
};

export type NpcProfile = {
  id: string;
  slug: string;
  name: string;
  age: number;
  gender: string;
  occupation: string;
  roleLabel: string;
  avatarUrl: string;
  city: string;
  tagline: string;
  isUnlocked: boolean;
  displayTags: string[];
  publicIdentity: string;
  backgroundStory: string;
  socialPresence: string;
  visualImpression: string;
  interactionStyle: string;
  caringStyle: string;
  topicProfile: Record<string, unknown>;
  availabilityProfile: Record<string, unknown>;
  plotlineRecommendations: string[];
};

export type Message = {
  id: string;
  sender: "npc" | "user" | "system";
  contentType: "text" | "image" | "sticker" | "red_packet" | "contact_card" | "shared_post" | "system_signal";
  text: string;
  time: string;
  createdAt?: string;
  visibleToNpc?: boolean;
  payload?: Record<string, unknown>;
  assetId?: string;
  assetEmoji?: string;
  assetLabel?: string;
  assetTone?: string;
  imageUrl?: string;
  imagePrompt?: string;
  deliveryStatus?: string;
  readAt?: string;
  stateChanges?: {
    relationship?: Record<string, number>;
    summary?: string;
  } | null;
};

export type RedPacketClaimResult = {
  claimed: boolean;
  amount: number;
  balanceAfter: number;
  blessing: string;
};

export type RelationshipSnapshot = {
  stageCode: string;
  stageLabel: string;
  trust: number;
  affinity: number;
  tension: number;
  mystery: number;
  summary: string;
  lastBreakpointSummary: string;
  lastBreakpointAt: string;
  lastVisibleStatus: string;
};

export type MemorySnapshot = {
  summary: string;
  taPerception: string;
  memoryEntries: string[];
  refreshSourceTurn: number;
  updatedAt: string;
};

export type SecretStateSnapshot = {
  activeHints: string[];
  revealedSecrets: string[];
};

export type VisibleSignal = {
  id: string;
  source: string;
  summary: string;
  timeLabel: string;
};

export type KnownPerson = {
  npcId: string;
  name: string;
  relationshipType: string;
  publicSummary: string;
  privateBias: string;
};

export type ToolCapability = {
  name:
    | "generate_chat_image"
    | "send_sticker"
    | "send_red_packet"
    | "share_contact_card"
    | "share_post"
    | "unlock_referral_contact"
    | "schedule_moment_task"
    | "send_long_essay";
  enabled: boolean;
  label: string;
};

export type UserProfileSnapshot = {
  nickname: string;
  gender: string;
  redPacketBalance: number;
};

export type MomentActivityHint = {
  postId: string;
  preview: string;
  publishedLabel: string;
};

export type ChatSession = {
  contact: Contact;
  currentTime: string;
  messages: Message[];
  relationship: RelationshipSnapshot;
  memory: MemorySnapshot;
  secretState: SecretStateSnapshot;
  visibleSignals: VisibleSignal[];
  momentActivityHint?: MomentActivityHint | null;
  knownPeople: KnownPerson[];
  toolCapabilities: ToolCapability[];
  userProfile: UserProfileSnapshot;
};

export type NpcArchive = {
  profile: NpcProfile;
  contact: Contact;
  relationship: RelationshipSnapshot;
  memory: MemorySnapshot;
  secretState: SecretStateSnapshot;
  visibleSignals: VisibleSignal[];
  knownPeople: KnownPerson[];
};

export type SafetyAssessment = {
  status: "clear" | "soft_block" | "block";
  category: "none" | "self_harm" | "financial" | "meetup" | "off_platform" | "explicit" | "minor";
  reason: string;
  userGuidance: string;
};

export type SendMessageResult = {
  session: ChatSession;
  source: "doubao" | "grok" | "minimax" | "openrouter" | "fallback";
  model: string;
  usedTools: string[];
  safety: SafetyAssessment;
  stateChanges?: {
    relationship?: Record<string, number>;
    summary?: string;
  } | null;
};

export type RedPacketSendResult = {
  message: Message;
  balanceAfter: number;
  session?: ChatSession;
};

export type StreamAckPayload = {
  npcId: string;
  text: string;
};

export type StreamReplyStartPayload = {
  source: "doubao" | "grok" | "minimax" | "openrouter" | "fallback";
  model: string;
  usedTools: string[];
  safety: SafetyAssessment;
};

export type StreamTypingStartPayload = {
  durationEstimate: number;
};

export type StreamedReplyHandlers = {
  onAck?: (payload: StreamAckPayload) => void;
  onTypingStart?: (payload: StreamTypingStartPayload) => void;
  onTypingStop?: () => void;
  onReplyStart?: (payload: StreamReplyStartPayload) => void;
  onReplyDelta?: (delta: string, isNewBubble?: boolean, messageId?: string, isFinalChunk?: boolean) => void;
  onReplyMessage?: (message: {
    id: string;
    sender: "npc" | "user";
    contentType: Message["contentType"];
    text: string;
    time: string;
    payload?: Record<string, unknown>;
    assetEmoji?: string;
    assetLabel?: string;
    assetTone?: string;
    imageUrl?: string;
    imagePrompt?: string;
    isNewBubble?: boolean;
  }) => void;
  signal?: AbortSignal;
};

export type ClaimReferralResult = {
  session: ChatSession;
  contact: Contact;
  unlockedNow: boolean;
  redirectTo: string;
  welcomeMessage: string;
};

export type ChannelPost = {
  id: string;
  author: string;
  authorNpcId: string;
  isUserPost?: boolean;
  authorAvatarUrl?: string;
  emotion: string;
  time: string;
  createdAt?: string;
  content: string;
  contentType?: "text" | "image";
  assetEmoji?: string;
  assetLabel?: string;
  assetTone?: string;
  imageUrl?: string;
  imageUrls?: string[];
  imagePrompt?: string;
  locationHint?: string;
  eventSummary?: string;
  teaser: string;
  greetLabel: string;
  unlockNpcId?: string;
  isContactUnlocked: boolean;
  reactions: { emoji: string; count: number }[];
  comments?: {
    id: string;
    author: string;
    authorNpcId: string;
    avatarUrl?: string;
    content: string;
    time: string;
    isReply?: boolean;
    replyToAuthor?: string;
  }[];
};
