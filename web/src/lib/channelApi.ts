import {
  ChannelPost,
  getFallbackChannelPosts,
  reactToFallbackChannelPost,
  unlockFallbackContactFromPost
} from "../data/mock";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api";

type ApiReaction = {
  emoji: string;
  count: number;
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
  reactions: ApiReaction[];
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

export async function fetchChannelPosts(): Promise<ChannelPost[]> {
  try {
    const response = await fetch(`${API_BASE_URL}/channel/posts`);
    if (!response.ok) {
      throw new Error(`Channel posts request failed: ${response.status}`);
    }

    const payload = (await response.json()) as ApiChannelPost[];
    return payload.map(mapChannelPost);
  } catch {
    return getFallbackChannelPosts();
  }
}

export async function reactToChannelPost(postId: string, emoji: string): Promise<ChannelPost> {
  try {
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
  } catch {
    return reactToFallbackChannelPost(postId, emoji) ?? getFallbackChannelPosts()[0];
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
    const fallback = unlockFallbackContactFromPost(postId);
    if (!fallback) {
      throw new Error("Fallback greet failed");
    }

    return {
      post: fallback.post,
      contact: {
        id: fallback.contact.id,
        name: fallback.contact.name
      },
      unlockedNow: fallback.unlockedNow,
      redirectTo: `/chat/${fallback.contact.id}`,
      welcomeMessage: fallback.welcomeMessage
    };
  }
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
