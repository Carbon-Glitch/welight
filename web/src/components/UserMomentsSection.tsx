import { useCallback, useEffect, useState } from 'react';
import { ChevronRight, PenLine } from 'lucide-react';
import {
  addCommentToChannelPost,
  fetchUserChannelPosts,
  reactToChannelPost,
} from '../lib/channelApi';
import { useAppContext } from '../lib/appContext';
import type { ChannelPost } from '../lib/types';
import { MomentCard } from './MomentCard';
import MomentComposer from './MomentComposer';

export default function UserMomentsSection() {
  const [posts, setPosts] = useState<ChannelPost[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [composerOpen, setComposerOpen] = useState(false);
  const { openImagePreview } = useAppContext();

  const loadPosts = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchUserChannelPosts();
      setPosts(data);
      setLoadError('');
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timerId = window.setTimeout(() => {
      void loadPosts();
    }, 0);
    return () => window.clearTimeout(timerId);
  }, [loadPosts]);

  const coverImage =
    posts.find((p) => p.imageUrl || (p.imageUrls && p.imageUrls.length > 0))?.imageUrl
    || posts.find((p) => p.imageUrls && p.imageUrls.length > 0)?.imageUrls?.[0];

  const handleReact = async (postId: string, emoji: string) => {
    try {
      const updated = await reactToChannelPost(postId, emoji);
      setPosts((prev) => prev.map((p) => (p.id === postId ? updated : p)));
    } catch {
      // ignore
    }
  };

  const handleComment = async (postId: string, content: string) => {
    try {
      const updated = await addCommentToChannelPost(postId, content);
      setPosts((prev) => prev.map((p) => (p.id === postId ? updated : p)));
      window.setTimeout(() => void loadPosts(), 4000);
    } catch {
      // ignore
    }
  };

  return (
    <section className="mb-8">
      <button
        type="button"
        onClick={() => setComposerOpen(true)}
        className="w-full flex items-center justify-between px-4 py-3 rounded-xl mb-3 transition-opacity hover:opacity-90"
        style={{ background: 'rgba(255,255,255,0.75)', border: '1px solid rgba(0,0,0,0.04)' }}
      >
        <span className="text-sm font-medium" style={{ color: 'var(--text-primary)' }}>
          我的朋友圈
        </span>
        <span className="flex items-center gap-1 text-xs" style={{ color: 'var(--text-muted)' }}>
          <PenLine size={14} />
          发表
          <ChevronRight size={14} />
        </span>
      </button>

      <MomentsCover coverImage={coverImage} />

      {loading ? (
        <p className="text-sm text-center py-6" style={{ color: 'var(--text-muted)' }}>加载中…</p>
      ) : loadError ? (
        <p className="text-sm text-center py-6" style={{ color: 'var(--text-muted)' }}>{loadError}</p>
      ) : posts.length === 0 ? (
        <p className="text-sm text-center py-6" style={{ color: 'var(--text-muted)' }}>
          还没有动态，点上方「发表」发第一条吧
        </p>
      ) : (
        <div className="flex flex-col gap-3">
          {posts.map((post) => (
            <MomentCard
              key={post.id}
              post={post}
              onReact={handleReact}
              onGreet={async () => {}}
              onComment={handleComment}
              onImagePreview={(images, idx) => openImagePreview(images, idx)}
            />
          ))}
        </div>
      )}

      <MomentComposer
        isOpen={composerOpen}
        onClose={() => setComposerOpen(false)}
        onPublished={() => void loadPosts()}
      />
    </section>
  );
}

function MomentsCover({ coverImage }: { coverImage?: string }) {
  return (
    <div
      className="relative h-36 rounded-xl overflow-hidden mb-3"
      style={{
        background: coverImage
          ? `url(${coverImage}) center/cover no-repeat`
          : 'linear-gradient(135deg, rgba(214,90,49,0.25), rgba(45,49,66,0.35))',
      }}
    />
  );
}
