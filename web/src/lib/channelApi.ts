import type { ChannelPost } from "./types";
import { getApiBaseUrl } from "./apiBase";

const API_BASE_URL = getApiBaseUrl();

type ApiReaction = {
  emoji: string;
  count: number;
};

type ApiChannelPost = {
  id: string;
  author: string;
  author_npc_id: string;
  author_avatar_url?: string;
  emotion: string;
  time: string;
  created_at?: string;
  content: string;
  content_type?: "text" | "image";
  asset_emoji?: string;
  asset_label?: string;
  asset_tone?: string;
  image_url?: string;
  image_urls?: string[];
  image_prompt?: string;
  location_hint?: string;
  event_summary?: string;
  teaser: string;
  reactions: ApiReaction[];
  comments?: {
    id: string;
    author: string;
    author_npc_id: string;
    avatar_url?: string;
    content: string;
    created_at: string;
    is_reply?: boolean;
    reply_to_author?: string;
  }[];
  unlock_npc_id?: string;
  is_contact_unlocked: boolean;
  greet_label: string;
};

type ApiGreetResult = {
  post: ApiChannelPost;
  contact: {
    id: string;
    name: string;
  };
  unlocked_now: boolean;
  redirect_to: string;
  welcome_message: string;
};

export type GreetChannelResult = {
  post: ChannelPost;
  contact: {
    id: string;
    name: string;
  };
  unlockedNow: boolean;
  redirectTo: string;
  welcomeMessage: string;
};

export type CreateChannelPostInput = {
  content: string;
  images?: { imageBase64: string; imageContentType: string }[];
  locationHint?: string;
};

function resolveApiAssetUrl(path: string): string {
  if (!path) return path;
  if (path.startsWith("http") || path.startsWith("/images/")) return path;
  if (path.startsWith("/api/")) {
    const base = API_BASE_URL;
    if (base.startsWith("http")) {
      try {
        return `${new URL(base).origin}${path}`;
      } catch {
        return path;
      }
    }
    return path;
  }
  return path;
}

export async function createChannelPost(input: CreateChannelPostInput): Promise<ChannelPost> {
  const response = await fetch(`${API_BASE_URL}/channel/posts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      content: input.content,
      images: (input.images || []).map((item) => ({
        image_base64: item.imageBase64,
        image_content_type: item.imageContentType,
      })),
      location_hint: input.locationHint || "",
    }),
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `发布失败: ${response.status}`);
  }
  const payload = (await response.json()) as ApiChannelPost;
  return mapChannelPost(payload);
}

export async function fetchUserChannelPosts(): Promise<ChannelPost[]> {
  const response = await fetch(`${API_BASE_URL}/channel/posts/mine`);
  if (!response.ok) {
    throw new Error(`My channel posts request failed: ${response.status}`);
  }
  const payload = (await response.json()) as ApiChannelPost[];
  return payload.map(mapChannelPost);
}

export async function fetchChannelPosts(): Promise<ChannelPost[]> {
  try {
    const response = await fetch(`${API_BASE_URL}/channel/posts`);
    if (!response.ok) {
      throw new Error(`Channel posts request failed: ${response.status}`);
    }

    const payload = (await response.json()) as ApiChannelPost[];
    return payload.map(mapChannelPost);
  } catch (error) {
    if (import.meta.env.DEV) {
      console.warn("Channel posts request failed", error);
    }
    throw error;
  }
}

export async function reactToChannelPost(postId: string, emoji: string): Promise<ChannelPost> {
  const response = await fetch(`${API_BASE_URL}/channel/posts/${postId}/reactions`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ emoji })
  });

  if (!response.ok) {
    throw new Error(`Channel reaction request failed: ${response.status}`);
  }

  const payload = (await response.json()) as ApiChannelPost;
  return mapChannelPost(payload);
}

export async function addCommentToChannelPost(postId: string, content: string, replyToCommentId?: string): Promise<ChannelPost> {
  const response = await fetch(`${API_BASE_URL}/channel/posts/${postId}/comments`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ content, reply_to_comment_id: replyToCommentId || "" })
  });
  if (!response.ok) {
    throw new Error(`Comment request failed: ${response.status}`);
  }
  const payload = (await response.json()) as ApiChannelPost;
  return mapChannelPost(payload);
}

export async function fetchNpcChannelPosts(npcId: string): Promise<ChannelPost[]> {
  try {
    const posts = await fetchChannelPosts();
    return posts.filter((post) => post.authorNpcId === npcId);
  } catch (error) {
    if (import.meta.env.DEV) {
      console.warn(`NPC channel posts request failed for ${npcId}`, error);
    }
    throw error;
  }
}

export async function greetFromChannelPost(postId: string): Promise<GreetChannelResult> {
  try {
    const response = await fetch(`${API_BASE_URL}/channel/posts/${postId}/greet`, {
      method: "POST"
    });

    if (!response.ok) {
      throw new Error(`Channel greet request failed: ${response.status}`);
    }

    const payload = (await response.json()) as ApiGreetResult;
    return {
      post: mapChannelPost(payload.post),
      contact: payload.contact,
      unlockedNow: payload.unlocked_now,
      redirectTo: payload.redirect_to,
      welcomeMessage: payload.welcome_message
    };
  } catch {
    return {
      post: getFallbackChannelPosts()[0],
      contact: { id: "", name: "" },
      unlockedNow: false,
      redirectTo: "",
      welcomeMessage: ""
    };
  }
}

function mapChannelPost(post: ApiChannelPost): ChannelPost {
  const rawUrls = post.image_urls?.length ? post.image_urls : (post.image_url ? [post.image_url] : undefined);
  const imageUrls = rawUrls?.map(resolveApiAssetUrl);
  const isUserPost = post.author_npc_id === "user";
  return {
    id: post.id,
    author: post.author,
    authorNpcId: post.author_npc_id,
    isUserPost,
    authorAvatarUrl: post.author_avatar_url,
    emotion: post.emotion,
    time: post.time,
    createdAt: post.created_at,
    content: post.content,
    contentType: post.content_type,
    assetEmoji: post.asset_emoji,
    assetLabel: post.asset_label,
    assetTone: post.asset_tone,
    imageUrl: post.image_url ? resolveApiAssetUrl(post.image_url) : undefined,
    imageUrls,
    imagePrompt: post.image_prompt,
    locationHint: post.location_hint,
    eventSummary: post.event_summary,
    teaser: post.teaser,
    reactions: post.reactions,
    comments: post.comments?.map(c => ({
      id: c.id,
      author: c.author,
      authorNpcId: c.author_npc_id,
      avatarUrl: c.avatar_url,
      content: c.content,
      time: c.created_at,
      isReply: c.is_reply,
      replyToAuthor: c.reply_to_author,
    })),
    unlockNpcId: post.unlock_npc_id,
    isContactUnlocked: post.is_contact_unlocked,
    greetLabel: post.greet_label
  };
}

// Fallback data
const FALLBACK_CHANNEL_POSTS: ChannelPost[] = [
  {
    id: "p1",
    author: "苏念",
    authorNpcId: "sunian",
    emotion: "🌊",
    time: "2小时前",
    content: "今天的风很温柔，想分享给你。海边的日落总是让人心里软软的。",
    contentType: "image",
    imageUrl: "/images/photo-seaside-1.jpg",
    assetLabel: "日落时分的海岸线",
    teaser: "和她聊风、海边和那些想第一时间分享给你的小事",
    greetLabel: "去私聊",
    isContactUnlocked: true,
    reactions: [
      { emoji: "💙", count: 12 },
      { emoji: "🌊", count: 7 },
      { emoji: "☀️", count: 3 }
    ]
  },
  {
    id: "p2",
    author: "林晚",
    authorNpcId: "linwan",
    emotion: "🎫",
    time: "昨天",
    content: "看完展之后总会有一种很奇怪的安静，好像有些话突然不适合再随便讲出来。",
    teaser: "先聊那句留住她的话，再去碰她没说满的感受",
    greetLabel: "去私聊",
    isContactUnlocked: true,
    reactions: [
      { emoji: "🎫", count: 8 },
      { emoji: "🫶", count: 5 }
    ]
  },
  {
    id: "p3",
    author: "陈屿",
    authorNpcId: "chenyu",
    emotion: "🚗",
    time: "3天前",
    content: "沿海公路的风一吹，人就很容易把本来不打算说的那句也顺手说出来。",
    contentType: "image",
    imageUrl: "/images/photo-seaside-2.jpg",
    assetLabel: "沿海公路的远方",
    teaser: "这不是在晒风景，是在给你留一个一起出发的入口",
    greetLabel: "去私聊",
    isContactUnlocked: true,
    reactions: [
      { emoji: "🚗", count: 10 },
      { emoji: "🌤", count: 6 }
    ]
  }
];

function getFallbackChannelPosts(): ChannelPost[] {
  return FALLBACK_CHANNEL_POSTS.map((post) => ({ ...post }));
}
