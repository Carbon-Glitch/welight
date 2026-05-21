import { useState, useCallback, lazy, Suspense, useEffect, useRef } from 'react';
import { X } from 'lucide-react';
import ImagePreviewLightbox from './components/ImagePreviewLightbox';
import Sidebar from './components/Sidebar';
import ChatPage from './pages/ChatPage';
import { AppContext } from './lib/appContext';
import { ContactsProvider, type UiContact } from './hooks/useContacts';
import type { ToastItem } from './lib/appContext';

// Lazy-load non-critical pages and heavy components
const ContactsPage = lazy(() => import('./pages/ContactsPage'));
const DiscoverPage = lazy(() => import('./pages/DiscoverPage'));
const ConsolePage = lazy(() => import('./pages/ConsolePage'));
const ProfilePage = lazy(() => import('./pages/ProfilePage'));
const ThreeBackground = lazy(() => import('./components/ThreeBackground'));

// Detect mobile or reduced-motion preference to skip WebGL
const prefersReducedMotion =
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const isMobile =
  typeof navigator !== 'undefined' &&
  /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
const showWebGLBackground = !prefersReducedMotion && !isMobile;

function PageFallback() {
  return (
    <div className="h-full flex items-center justify-center" style={{ color: 'var(--text-muted)' }}>
      <div className="animate-pulse text-sm">加载中…</div>
    </div>
  );
}

export default function App() {
  const [activeTab, setActiveTab] = useState('chat');
  const [activeContact, setActiveContact] = useState<UiContact | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [unreadMoments, setUnreadMoments] = useState(0);
  const [imagePreview, setImagePreview] = useState<{ images: string[]; index: number } | null>(null);
  const [viewingNpcMoments, setViewingNpcMoments] = useState<string | null>(null);
  const [pendingChatTopic, setPendingChatTopic] = useState<import('./lib/appContext').PendingChatTopic | null>(null);
  const activeTabRef = useRef(activeTab);
  const knownMomentIdsRef = useRef<Set<string> | null>(null);

  useEffect(() => {
    activeTabRef.current = activeTab;
  }, [activeTab]);

  const handleTabChange = useCallback((tab: string) => {
    setActiveTab(tab);
    if (tab === 'discover') {
      setUnreadMoments(0);
    }
  }, []);

  const pollMoments = useCallback(async () => {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
      return;
    }

    try {
      const { fetchChannelPosts } = await import('./lib/channelApi');
      const posts = await fetchChannelPosts();
      const nextIds = new Set(posts.map((post) => post.id));
      const knownIds = knownMomentIdsRef.current;
      knownMomentIdsRef.current = nextIds;

      if (!knownIds) {
        return;
      }

      let newCount = 0;
      for (const id of nextIds) {
        if (!knownIds.has(id)) {
          newCount += 1;
        }
      }
      if (newCount > 0 && activeTabRef.current !== 'discover') {
        setUnreadMoments((count) => count + newCount);
      }
    } catch {
      // Feed polling is opportunistic; the page itself handles visible load errors.
    }
  }, []);

  useEffect(() => {
    const firstPollId = window.setTimeout(() => {
      void pollMoments();
    }, 5_000);
    const intervalId = window.setInterval(() => {
      void pollMoments();
    }, 30_000);
    const handleWake = () => {
      void pollMoments();
    };

    window.addEventListener('focus', handleWake);
    document.addEventListener('visibilitychange', handleWake);
    return () => {
      window.clearTimeout(firstPollId);
      window.clearInterval(intervalId);
      window.removeEventListener('focus', handleWake);
      document.removeEventListener('visibilitychange', handleWake);
    };
  }, [pollMoments]);

  const pushToast = useCallback((toast: Omit<ToastItem, 'id'>) => {
    const id = `${Date.now()}_${Math.random()}`;
    setToasts((prev) => [...prev, { ...toast, id }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4000);
  }, []);

  const removeToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const openImagePreview = useCallback((images: string[], startIndex = 0) => {
    const safeImages = images.filter(Boolean);
    if (safeImages.length === 0) return;
    const index = Math.min(Math.max(startIndex, 0), Math.max(safeImages.length - 1, 0));
    setImagePreview({ images: safeImages, index });
  }, []);

  const closeImagePreview = useCallback(() => {
    setImagePreview(null);
  }, []);

  const openNpcMoments = useCallback((npcId: string) => {
    setViewingNpcMoments(npcId);
  }, []);

  const closeNpcMoments = useCallback(() => {
    setViewingNpcMoments(null);
  }, []);

  return (
    <AppContext.Provider
      value={{
        activeTab,
        setActiveTab,
        activeContact,
        setActiveContact,
        pendingChatTopic,
        setPendingChatTopic,
        toasts,
        pushToast,
        removeToast,
        unreadMoments,
        setUnreadMoments,
        openImagePreview,
        closeImagePreview,
        viewingNpcMoments,
        openNpcMoments,
        closeNpcMoments,
      }}
    >
      <ContactsProvider activeTab={activeTab} activeContactId={activeContact?.id ?? null} pushToast={pushToast}>
        <div className="relative w-full h-full overflow-hidden" style={{ background: '#F0EBE3' }}>
          {showWebGLBackground && (
            <Suspense fallback={null}>
              <ThreeBackground />
            </Suspense>
          )}
          <div className="relative z-10 flex h-full">
            <Sidebar activeTab={activeTab} onTabChange={handleTabChange} />
            <div className="flex-1 overflow-hidden" style={{ background: 'var(--bg-chat)' }}>
              <div className={activeTab === 'chat' ? 'h-full fade-in' : 'hidden'}>
                <ChatPage />
              </div>
              {activeTab === 'contacts' && (
                <div className="h-full fade-in">
                  <Suspense fallback={<PageFallback />}>
                    <ContactsPage />
                  </Suspense>
                </div>
              )}
              {activeTab === 'discover' && (
                <div className="h-full fade-in">
                  <Suspense fallback={<PageFallback />}>
                    <DiscoverPage />
                  </Suspense>
                </div>
              )}
              {activeTab === 'console' && (
                <div className="h-full fade-in">
                  <Suspense fallback={<PageFallback />}>
                    <ConsolePage />
                  </Suspense>
                </div>
              )}
              {activeTab === 'profile' && (
                <div className="h-full fade-in">
                  <Suspense fallback={<PageFallback />}>
                    <ProfilePage />
                  </Suspense>
                </div>
              )}
            </div>
          </div>

          {/* Toast notifications */}
          <div className="fixed top-4 left-1/2 -translate-x-1/2 z-[100] flex flex-col gap-2 pointer-events-none">
            {toasts.map((toast) => (
              <div
                key={toast.id}
                className="flex items-center gap-3 px-4 py-3 rounded-xl shadow-lg pointer-events-auto toast-enter"
                style={{ background: '#FFFFFF', boxShadow: '0 4px 20px rgba(0,0,0,0.12)', minWidth: 260 }}
              >
                {toast.avatar && (
                  <img src={toast.avatar} alt="" className="w-8 h-8 rounded-full object-cover flex-shrink-0" />
                )}
                <div className="flex-1 min-w-0">
                  <div className="text-xs font-semibold truncate" style={{ color: 'var(--text-primary)' }}>{toast.title}</div>
                  <div className="text-xs truncate" style={{ color: 'var(--text-secondary)' }}>{toast.message}</div>
                </div>
                <button
                  onClick={() => removeToast(toast.id)}
                  className="w-5 h-5 rounded-full flex items-center justify-center hover:bg-black/5 flex-shrink-0"
                >
                  <X size={12} style={{ color: 'var(--text-muted)' }} />
                </button>
              </div>
            ))}
          </div>

          {imagePreview && (
            <ImagePreviewLightbox
              key={`${imagePreview.images.join('|')}::${imagePreview.index}`}
              images={imagePreview.images}
              startIndex={imagePreview.index}
              onClose={closeImagePreview}
            />
          )}
        </div>
      </ContactsProvider>
    </AppContext.Provider>
  );
}
