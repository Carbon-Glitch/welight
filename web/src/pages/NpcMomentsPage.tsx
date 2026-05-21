import { useEffect, useState, useCallback } from 'react';
import { ChevronLeft } from 'lucide-react';
import { addCommentToChannelPost, fetchNpcChannelPosts, greetFromChannelPost, reactToChannelPost } from '../lib/channelApi';
import { useAppContext } from '../lib/appContext';
import { useContacts } from '../hooks/useContacts';
import type { ChannelPost } from '../lib/types';
import { MomentCard } from '../components/MomentCard';

interface NpcMomentsPageProps {
  npcId: string;
  npcName: string;
  npcAvatar: string;
  onBack: () => void;
}

export default function NpcMomentsPage({ npcId, npcName, npcAvatar, onBack }: NpcMomentsPageProps) {
  const [posts, setPosts] = useState<ChannelPost[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const { openImagePreview, setActiveTab, setActiveContact, setPendingChatTopic } = useAppContext();
  const { contacts } = useContacts();

  const loadPosts = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchNpcChannelPosts(npcId);
      setPosts(data);
      setLoadError('');
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, [npcId]);

  useEffect(() => {
    const timerId = window.setTimeout(() => {
      void loadPosts();
    }, 0);
    return () => window.clearTimeout(timerId);
  }, [loadPosts]);

  // 封面图策略：优先用最近一条带图朋友圈的图片，其次用 avatar，最后渐变兜底
  const coverImage = posts.find((p) => p.imageUrl || (p.imageUrls && p.imageUrls.length > 0))?.imageUrl
    || posts.find((p) => p.imageUrls && p.imageUrls.length > 0)?.imageUrls?.[0];

  const handleReact = async (postId: string, emoji: string) => {
    try {
      const updated = await reactToChannelPost(postId, emoji);
      setPosts((prev) => prev.map((post) => (post.id === postId ? updated : post)));
    } catch {
      // ignore
    }
  };

  const openChatFromPost = (postId: string, targetNpcId: string) => {
    const resolvedNpcId = targetNpcId || npcId;
    const contact = contacts.find((item) => item.id === resolvedNpcId);
    if (!contact) return;
    setPendingChatTopic({
      npcId: resolvedNpcId,
      postId,
      anchorId: `${postId}:${resolvedNpcId}`,
    });
    setActiveContact(contact);
    setActiveTab('chat');
    onBack();
  };

  const handleGreet = async (postId: string) => {
    try {
      const result = await greetFromChannelPost(postId);
      if (result.post.authorNpcId === npcId) {
        setPosts((prev) => prev.map((post) => (post.id === postId ? result.post : post)));
      }
    } catch {
      // ignore
    }
  };

  const handleComment = async (postId: string, content: string) => {
    try {
      const updated = await addCommentToChannelPost(postId, content);
      setPosts((prev) => prev.map((post) => (post.id === postId ? updated : post)));
      window.setTimeout(() => {
        void loadPosts();
      }, 4000);
    } catch {
      // ignore
    }
  };

  return (
    <div className="h-full flex flex-col relative fade-in" style={{ background: 'var(--bg-chat)' }}>
      {/* Sticky header */}
      <div
        className="sticky top-0 z-20 flex items-center gap-3 px-4 py-3"
        style={{ background: 'rgba(240,235,227,0.9)', backdropFilter: 'blur(8px)', borderBottom: '1px solid rgba(0,0,0,0.04)' }}
      >
        <button
          onClick={onBack}
          className="flex items-center gap-1 text-sm hover:opacity-70 transition-opacity"
          style={{ color: 'var(--text-primary)' }}
        >
          <ChevronLeft size={18} />
          <span>返回</span>
        </button>
        <span className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>
          {npcName}的朋友圈
        </span>
      </div>

      {/* Scrollable content */}
      <div className="flex-1 overflow-y-auto scrollbar-thin">
        {/* Cover area */}
        <div className="relative w-full" style={{ height: 240 }}>
          {coverImage ? (
            <img
              src={coverImage}
              alt="cover"
              className="w-full h-full object-cover"
              style={{ filter: 'brightness(0.85)' }}
            />
          ) : (
            <div
              className="w-full h-full"
              style={{
                background: 'linear-gradient(135deg, #2D3142 0%, #D65A31 100%)',
                opacity: 0.6,
              }}
            />
          )}
          {/* Gradient overlay at bottom */}
          <div
            className="absolute bottom-0 left-0 right-0"
            style={{
              height: 100,
              background: 'linear-gradient(to top, rgba(232,226,216,0.95) 0%, rgba(232,226,216,0) 100%)',
            }}
          />

          {/* Avatar + name overlay */}
          <div className="absolute bottom-4 right-6 flex items-end gap-3">
            <span
              className="text-lg font-bold mb-2"
              style={{
                color: '#fff',
                textShadow: '0 1px 3px rgba(0,0,0,0.4)',
                fontFamily: "'PingFang SC', 'Noto Sans SC', serif",
              }}
            >
              {npcName}
            </span>
            <img
              src={npcAvatar}
              alt={npcName}
              className="w-16 h-16 rounded-lg object-cover border-2"
              style={{ borderColor: 'rgba(255,255,255,0.8)', boxShadow: '0 2px 8px rgba(0,0,0,0.15)' }}
            />
          </div>
        </div>

        {/* Posts list */}
        <div className="max-w-xl mx-auto py-4 px-4">
          {loading ? (
            <div className="w-full text-center py-12 text-sm" style={{ color: 'var(--text-muted)' }}>
              加载中...
            </div>
          ) : loadError ? (
            <div className="w-full text-center py-12 text-sm" style={{ color: 'var(--text-muted)' }}>
              {loadError}
            </div>
          ) : posts.length === 0 ? (
            <div className="w-full text-center py-12 text-sm" style={{ color: 'var(--text-muted)' }}>
              TA 还没有发布过动态
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {posts.map((post) => (
                <MomentCard
                  key={post.id}
                  post={post}
                  onReact={handleReact}
                  onGreet={handleGreet}
                  onComment={handleComment}
                  onChatFromPost={openChatFromPost}
                  onImagePreview={(images, idx) => openImagePreview(images, idx)}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
