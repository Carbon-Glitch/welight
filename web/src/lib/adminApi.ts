import type { ChannelPost } from "./types";
import { getApiBaseUrl } from "./apiBase";

const API_BASE_URL = getApiBaseUrl();

export type AdminNpcRow = {
  id: string;
  name: string;
  role: string;
  mood: string;
  avatarUrl: string;
  trust: number;
  onlineStatus: string;
  lastMessage: string;
  responseHint: string;
  preferredStyle: string;
  channelStyle: string;
  activeHours: string;
  isUnlocked: boolean;
  isGenerated: boolean;
  isChannelFrozen: boolean;
  channelPostCount: number;
};

export type AdminOverview = {
  totalNpcs: number;
  generatedNpcs: number;
  unlockedNpcs: number;
  frozenChannelNpcs: number;
  totalChannelPosts: number;
};

export type AdminDashboard = {
  overview: AdminOverview;
  npcs: AdminNpcRow[];
  recentPosts: ChannelPost[];
};

export type ModelConfig = {
  chatAgentMode: string;
  chatProvider: string;
  chatModel: string;
  summaryProvider: string;
  summaryModel: string;
  backendModel: string;
  imageProvider: string;
  imageModel: string;
  doubaoApiKey: string;
  xaiApiKey: string;
  minimaxApiKey: string;
  openrouterApiKey: string;
};

type ApiAdminNpcRow = {
  id: string;
  name: string;
  role: string;
  mood: string;
  avatar_url?: string;
  trust: number;
  online_status: string;
  last_message: string;
  response_hint: string;
  preferred_style: string;
  channel_style: string;
  active_hours: string;
  is_unlocked: boolean;
  is_generated: boolean;
  is_channel_frozen: boolean;
  channel_post_count: number;
};

type ApiAdminOverview = {
  total_npcs: number;
  generated_npcs: number;
  unlocked_npcs: number;
  frozen_channel_npcs: number;
  total_channel_posts: number;
};

type ApiAdminDashboard = {
  overview: ApiAdminOverview;
  npcs: ApiAdminNpcRow[];
  recent_posts: ApiChannelPost[];
};

type ApiModelConfig = {
  chat_agent_mode: string;
  chat_provider: string;
  chat_model: string;
  summary_provider: string;
  summary_model: string;
  backend_model: string;
  image_provider: string;
  image_model: string;
  doubao_api_key: string;
  xai_api_key: string;
  minimax_api_key: string;
  openrouter_api_key: string;
};

type ApiChannelPost = {
  id: string;
  author: string;
  author_npc_id: string;
  emotion: string;
  time: string;
  created_at?: string;
  content: string;
  content_type?: "text" | "image";
  asset_emoji?: string;
  asset_label?: string;
  asset_tone?: string;
  image_url?: string;
  image_prompt?: string;
  teaser: string;
  reactions: { emoji: string; count: number }[];
  unlock_npc_id?: string;
  is_contact_unlocked: boolean;
  greet_label: string;
};

export async function fetchAdminDashboard(): Promise<AdminDashboard> {
  const response = await fetch(`${API_BASE_URL}/admin/npc-dashboard`);
  if (!response.ok) {
    throw new Error(`Admin dashboard request failed: ${response.status}`);
  }

  const payload = (await response.json()) as ApiAdminDashboard;
  return {
    overview: {
      totalNpcs: payload.overview.total_npcs,
      generatedNpcs: payload.overview.generated_npcs,
      unlockedNpcs: payload.overview.unlocked_npcs,
      frozenChannelNpcs: payload.overview.frozen_channel_npcs,
      totalChannelPosts: payload.overview.total_channel_posts
    },
    npcs: payload.npcs.map(mapAdminNpcRow),
    recentPosts: payload.recent_posts.map(mapChannelPost)
  };
}

export async function generateAdminNpcs(count: number): Promise<AdminDashboard> {
  const response = await fetch(`${API_BASE_URL}/admin/npcs/generate`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ count })
  });

  if (!response.ok) {
    throw new Error(`Admin generate request failed: ${response.status}`);
  }

  const payload = (await response.json()) as ApiAdminDashboard;
  return {
    overview: {
      totalNpcs: payload.overview.total_npcs,
      generatedNpcs: payload.overview.generated_npcs,
      unlockedNpcs: payload.overview.unlocked_npcs,
      frozenChannelNpcs: payload.overview.frozen_channel_npcs,
      totalChannelPosts: payload.overview.total_channel_posts
    },
    npcs: payload.npcs.map(mapAdminNpcRow),
    recentPosts: payload.recent_posts.map(mapChannelPost)
  };
}

export async function backfillAdminNpcAvatars(onlyMissing = true): Promise<AdminDashboard> {
  const response = await fetch(`${API_BASE_URL}/admin/npcs/avatars/backfill`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ only_missing: onlyMissing })
  });

  if (!response.ok) {
    throw new Error(`Admin avatar backfill request failed: ${response.status}`);
  }

  const payload = (await response.json()) as ApiAdminDashboard;
  return {
    overview: {
      totalNpcs: payload.overview.total_npcs,
      generatedNpcs: payload.overview.generated_npcs,
      unlockedNpcs: payload.overview.unlocked_npcs,
      frozenChannelNpcs: payload.overview.frozen_channel_npcs,
      totalChannelPosts: payload.overview.total_channel_posts
    },
    npcs: payload.npcs.map(mapAdminNpcRow),
    recentPosts: payload.recent_posts.map(mapChannelPost)
  };
}

export async function refreshAdminChannelPosts(): Promise<ChannelPost[]> {
  const response = await fetch(`${API_BASE_URL}/admin/channel/refresh`, {
    method: "POST"
  });

  if (!response.ok) {
    throw new Error(`Admin refresh request failed: ${response.status}`);
  }

  const payload = (await response.json()) as ApiChannelPost[];
  return payload.map(mapChannelPost);
}

export async function setAdminNpcChannelFrozen(npcId: string, frozen: boolean): Promise<AdminNpcRow> {
  const response = await fetch(`${API_BASE_URL}/admin/npcs/${npcId}/channel-freeze`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ frozen })
  });

  if (!response.ok) {
    throw new Error(`Admin freeze request failed: ${response.status}`);
  }

  const payload = (await response.json()) as ApiAdminNpcRow;
  return mapAdminNpcRow(payload);
}

function mapAdminNpcRow(row: ApiAdminNpcRow): AdminNpcRow {
  return {
    id: row.id,
    name: row.name,
    role: row.role,
    mood: row.mood,
    avatarUrl: row.avatar_url ?? "",
    trust: row.trust,
    onlineStatus: row.online_status,
    lastMessage: row.last_message,
    responseHint: row.response_hint,
    preferredStyle: row.preferred_style,
    channelStyle: row.channel_style,
    activeHours: row.active_hours,
    isUnlocked: row.is_unlocked,
    isGenerated: row.is_generated,
    isChannelFrozen: row.is_channel_frozen,
    channelPostCount: row.channel_post_count
  };
}

export async function fetchModelConfig(): Promise<ModelConfig> {
  const response = await fetch(`${API_BASE_URL}/admin/model-config`);
  if (!response.ok) {
    throw new Error(`Model config request failed: ${response.status}`);
  }
  const payload = (await response.json()) as ApiModelConfig;
  return {
    chatAgentMode: payload.chat_agent_mode,
    chatProvider: payload.chat_provider,
    chatModel: payload.chat_model,
    summaryProvider: payload.summary_provider,
    summaryModel: payload.summary_model,
    backendModel: payload.backend_model,
    imageProvider: payload.image_provider,
    imageModel: payload.image_model,
    doubaoApiKey: payload.doubao_api_key,
    xaiApiKey: payload.xai_api_key,
    minimaxApiKey: payload.minimax_api_key,
    openrouterApiKey: payload.openrouter_api_key,
  };
}

export async function updateModelConfig(config: Partial<ModelConfig>): Promise<ModelConfig> {
  const response = await fetch(`${API_BASE_URL}/admin/model-config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      chat_agent_mode: config.chatAgentMode,
      chat_provider: config.chatProvider,
      chat_model: config.chatModel,
      summary_provider: config.summaryProvider,
      summary_model: config.summaryModel,
      backend_model: config.backendModel,
      image_provider: config.imageProvider,
      image_model: config.imageModel,
      doubao_api_key: config.doubaoApiKey,
      xai_api_key: config.xaiApiKey,
      minimax_api_key: config.minimaxApiKey,
      openrouter_api_key: config.openrouterApiKey,
    }),
  });
  if (!response.ok) {
    throw new Error(`Model config save failed: ${response.status}`);
  }
  const payload = (await response.json()) as ApiModelConfig;
  return {
    chatAgentMode: payload.chat_agent_mode,
    chatProvider: payload.chat_provider,
    chatModel: payload.chat_model,
    summaryProvider: payload.summary_provider,
    summaryModel: payload.summary_model,
    backendModel: payload.backend_model,
    imageProvider: payload.image_provider,
    imageModel: payload.image_model,
    doubaoApiKey: payload.doubao_api_key,
    xaiApiKey: payload.xai_api_key,
    minimaxApiKey: payload.minimax_api_key,
    openrouterApiKey: payload.openrouter_api_key,
  };
}

function mapChannelPost(post: ApiChannelPost): ChannelPost {
  return {
    id: post.id,
    author: post.author,
    authorNpcId: post.author_npc_id,
    emotion: post.emotion,
    time: post.time,
    createdAt: post.created_at,
    content: post.content,
    contentType: post.content_type,
    assetEmoji: post.asset_emoji,
    assetLabel: post.asset_label,
    assetTone: post.asset_tone,
    imageUrl: post.image_url,
    imagePrompt: post.image_prompt,
    teaser: post.teaser,
    reactions: post.reactions,
    unlockNpcId: post.unlock_npc_id,
    isContactUnlocked: post.is_contact_unlocked,
    greetLabel: post.greet_label
  };
}
