import { useEffect, useState, useCallback } from 'react';
import { Compass, Gamepad2, MapPin, AppWindow, PenLine } from 'lucide-react';
import { fetchChannelPosts, reactToChannelPost, greetFromChannelPost, addCommentToChannelPost } from '../lib/channelApi';
import { useAppContext } from '../lib/appContext';
import { useContacts } from '../hooks/useContacts';
import type { ChannelPost } from '../lib/types';
import { MomentCard } from '../components/MomentCard';
import MomentComposer from '../components/MomentComposer';

const tabs = [
  { id: 'moments', icon: Compass, label: '朋友圈' },
  { id: 'games', icon: Gamepad2, label: '游戏' },
  { id: 'nearby', icon: MapPin, label: '附近' },
  { id: 'miniapp', icon: AppWindow, label: '小程序' },
];

export default function DiscoverPage() {
  const [posts, setPosts] = useState<ChannelPost[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [composerOpen, setComposerOpen] = useState(false);
  const { unreadMoments, openImagePreview, setActiveTab, setActiveContact, setPendingChatTopic } = useAppContext();
  const { contacts } = useContacts();
  const [chatPickerPostId, setChatPickerPostId] = useState<string | null>(null);

  const loadPosts = useCallback(async () => {
    try {
      const data = await fetchChannelPosts();
      setPosts(data);
      setLoadError('');
      setLoading(false);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : '朋友圈暂时不可用');
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timerId = window.setTimeout(() => {
      void loadPosts();
    }, 0);
    return () => window.clearTimeout(timerId);
  }, [loadPosts]);

  const handleReact = async (postId: string, emoji: string) => {
    try {
      const updated = await reactToChannelPost(postId, emoji);
      setPosts((prev) => prev.map((p) => (p.id === postId ? updated : p)));
    } catch {
      // ignore
    }
  };

  const handleGreet = async (postId: string) => {
    try {
      await greetFromChannelPost(postId);
    } catch {
      // ignore
    }
  };

  const openChatFromPost = (postId: string, npcId: string) => {
    const post = posts.find((item) => item.id === postId);
    if (!post) return;

    const resolvedNpcId = npcId
      || (post.isUserPost
        ? contacts
          .filter((c) => c.relationshipStageCode !== 'locked')
          .sort((a, b) => b.affinity + b.trust - (a.affinity + a.trust))[0]?.id
        : (post.unlockNpcId || post.authorNpcId));

    if (!resolvedNpcId) {
      setChatPickerPostId(postId);
      return;
    }

    const contact = contacts.find((c) => c.id === resolvedNpcId);
    if (!contact) return;
    setPendingChatTopic({
      npcId: resolvedNpcId,
      postId,
      anchorId: `${postId}:${resolvedNpcId}`,
    });
    setActiveContact(contact);
    setActiveTab('chat');
    setChatPickerPostId(null);
  };

  const handleComment = async (postId: string, content: string) => {
    try {
      const updated = await addCommentToChannelPost(postId, content);
      setPosts((prev) => prev.map((p) => (p.id === postId ? updated : p)));
      setTimeout(async () => {
        const data = await fetchChannelPosts();
        setPosts(data);
      }, 4000);
    } catch {
      // ignore
    }
  };

  return (
    <div className="h-full overflow-y-auto scrollbar-thin relative" style={{ background: 'var(--bg-chat)' }}>
      <div
        className="sticky top-0 z-20 px-6 py-3"
        style={{ background: 'rgba(240,235,227,0.9)', backdropFilter: 'blur(8px)', borderBottom: '1px solid rgba(0,0,0,0.04)' }}
      >
        <div className="flex items-center gap-6">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = tab.id === 'moments';
            return (
              <button
                key={tab.id}
                className="flex items-center gap-2 px-3 py-1.5 rounded-full transition-all"
                style={{ background: isActive ? 'rgba(214,90,49,0.1)' : 'transparent', color: isActive ? '#D65A31' : 'var(--text-muted)' }}
              >
                <Icon size={16} />
                <span className="text-sm">{tab.label}</span>
                {tab.id === 'moments' && unreadMoments > 0 && (
                  <span className="ml-0.5 min-w-[16px] h-4 rounded-full flex items-center justify-center text-[10px] font-bold px-1" style={{ background: '#EF4444', color: '#fff' }}>
                    {unreadMoments > 99 ? '99+' : unreadMoments}
                  </span>
                )}
              </button>
            );
          })}
          <button
            type="button"
            onClick={() => setComposerOpen(true)}
            className="ml-auto flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm font-medium"
            style={{ background: '#D65A31', color: '#fff' }}
          >
            <PenLine size={15} />
            发表
          </button>
        </div>
      </div>

      <div className="max-w-xl mx-auto py-4 px-4">
        {loading ? (
          <div className="w-full text-center py-12 text-sm" style={{ color: 'var(--text-muted)' }}>加载中...</div>
        ) : loadError ? (
          <div className="w-full text-center py-12 text-sm" style={{ color: 'var(--text-muted)' }}>
            朋友圈暂时不可用
          </div>
        ) : posts.length === 0 ? (
          <div className="w-full text-center py-12 text-sm" style={{ color: 'var(--text-muted)' }}>还没有动态</div>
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

      {chatPickerPostId ? (
        <div className="fixed inset-0 z-40 flex items-end justify-center" style={{ background: 'rgba(0,0,0,0.35)' }} onClick={() => setChatPickerPostId(null)}>
          <div className="w-full max-w-md rounded-t-2xl p-4" style={{ background: 'var(--bg-panel)' }} onClick={(e) => e.stopPropagation()}>
            <p className="text-sm font-medium mb-3" style={{ color: 'var(--text-primary)' }}>和谁聊这条动态？</p>
            <div className="flex flex-col gap-2">
              {contacts.filter((c) => c.relationshipStageCode !== 'locked').sort((a, b) => b.affinity + b.trust - (a.affinity + a.trust)).slice(0, 5).map((contact) => (
                <button key={contact.id} type="button" className="text-left px-3 py-2 rounded-lg text-sm" style={{ background: 'rgba(214,90,49,0.08)', color: 'var(--text-primary)' }} onClick={() => openChatFromPost(chatPickerPostId, contact.id)}>
                  {contact.name}
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      <MomentComposer
        isOpen={composerOpen}
        onClose={() => setComposerOpen(false)}
        onPublished={() => void loadPosts()}
      />
    </div>
  );
}
