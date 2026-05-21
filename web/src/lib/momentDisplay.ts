import type { ChannelPost } from './types';

export const AVATAR_FALLBACK: Record<string, string> = {
  sunian: '/images/avatar-sunian.jpg',
  luchen: '/images/avatar-luchen.jpg',
  linwan: '/images/avatar-linwan.jpg',
  zhouxing: '/images/avatar-zhouxing.jpg',
  xuzhiyi: '/images/avatar-xuzhiyi.jpg',
  chenyu: '/images/avatar-chenyu.jpg',
  shenyan: '/images/avatar-shenyan.jpg',
};

export function getAvatarUrl(post: ChannelPost): string {
  return post.authorAvatarUrl || AVATAR_FALLBACK[post.authorNpcId] || '/images/avatar-me.jpg';
}
