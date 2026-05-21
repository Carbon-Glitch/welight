/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { fetchContacts, fetchSession } from '../lib/chatApi';
import type { ChatSession, Contact as DomainContact } from '../lib/types';

export type UiContact = {
  id: string;
  name: string;
  avatar: string;
  status: 'online' | 'watchful' | 'offline';
  statusLabel: string;
  tag: string;
  tagColor: string;
  lastMessage: string;
  time: string;
  unread: number;
  bio: string;
  responseHint: string;
  lastActivity: number;
  relationshipStageCode: string;
  trust: number;
  affinity: number;
  pinned?: boolean;
};

type RefreshOptions = {
  notify?: boolean;
};

type SessionSyncOptions = {
  markRead?: boolean;
  signal?: AbortSignal;
};

type ToastPayload = {
  title: string;
  message: string;
  avatar?: string;
};

type ContactsContextValue = {
  contacts: UiContact[];
  loading: boolean;
  refresh: (options?: RefreshOptions) => Promise<void>;
  updateContactActivity: (contactId: string, lastMessage: string, unreadDelta?: number) => void;
  markRead: (contactId: string) => void;
  togglePin: (contactId: string) => void;
  getSession: (npcId: string) => ChatSession | null;
  syncSession: (npcId: string, options?: SessionSyncOptions) => Promise<ChatSession | null>;
  replaceSession: (session: ChatSession) => void;
};

type ContactsProviderProps = {
  activeTab: string;
  activeContactId: string | null;
  children: ReactNode;
  pushToast: (toast: ToastPayload) => void;
};

const TAG_COLOR_MAP: Record<string, string> = {
  'favorite': '#D65A31',
  'trust_building': '#8E8E93',
  'warming_up': '#FF6B9D',
  'cooperation': '#3B82F6',
  'exploration': '#A78BFA',
};

const ContactsContext = createContext<ContactsContextValue | null>(null);

function mapDomainContactToUi(contact: DomainContact, ts: number = Date.now()): UiContact {
  const statusLabel = contact.onlineStatus || '暂时安静';
  return {
    id: contact.id,
    name: contact.name,
    avatar: contact.avatarUrl || '/images/avatar-me.jpg',
    status: resolveStatusTone(statusLabel),
    statusLabel,
    tag: contact.relationshipLabel || '初识探索期',
    tagColor: TAG_COLOR_MAP[contact.relationshipStageCode] || '#A78BFA',
    lastMessage: contact.lastMessage || '',
    time: _relativeTime(ts),
    lastActivity: ts,
    unread: contact.unread || 0,
    bio: contact.role || '',
    responseHint: contact.responseHint || '先顺着她此刻在意的事说，再把问题讲具体。',
    relationshipStageCode: contact.relationshipStageCode || '',
    trust: contact.trust || 0,
    affinity: contact.affinity || 0,
  };
}

function mapSessionToUiContact(session: ChatSession): UiContact {
  return mapDomainContactToUi(session.contact, _sessionLastActivity(session));
}

function resolveStatusTone(statusLabel: string): UiContact['status'] {
  if (!statusLabel) return 'offline';
  if (['离线', '神隐', '潜水'].some((word) => statusLabel.includes(word))) {
    return 'offline';
  }
  if (['刚', '在线', '等你回'].some((word) => statusLabel.includes(word))) {
    return 'online';
  }
  return 'watchful';
}

function mergeContact(existing: UiContact | undefined, incoming: UiContact): UiContact {
  if (!existing) {
    return incoming;
  }

  const serverChanged =
    existing.lastMessage !== incoming.lastMessage ||
    existing.unread !== incoming.unread ||
    existing.statusLabel !== incoming.statusLabel ||
    existing.tag !== incoming.tag;

  return {
    ...existing,
    ...incoming,
    pinned: existing.pinned,
    lastActivity: serverChanged ? incoming.lastActivity : existing.lastActivity,
    time: serverChanged ? incoming.time : existing.time,
  };
}

function upsertContact(prev: UiContact[], incoming: UiContact): UiContact[] {
  const index = prev.findIndex((contact) => contact.id === incoming.id);
  if (index === -1) {
    return [incoming, ...prev];
  }

  const next = [...prev];
  next[index] = mergeContact(prev[index], incoming);
  return next;
}

function _sessionLastActivity(session: ChatSession): number {
  const lastVisible = [...session.messages].reverse().find((message) => message.sender === 'npc' || message.sender === 'user');
  const createdAt = lastVisible?.createdAt ? Date.parse(lastVisible.createdAt) : Number.NaN;
  if (!Number.isNaN(createdAt)) {
    return createdAt;
  }
  return Date.now();
}

function _truncateToast(text: string): string {
  return text.length > 30 ? `${text.slice(0, 30)}...` : text;
}

export function ContactsProvider({ activeTab, activeContactId, children, pushToast }: ContactsProviderProps) {
  const [contacts, setContacts] = useState<UiContact[]>([]);
  const [loading, setLoading] = useState(true);
  const [sessions, setSessions] = useState<Record<string, ChatSession>>({});
  const activeTabRef = useRef(activeTab);
  const activeContactIdRef = useRef(activeContactId);
  const pushToastRef = useRef(pushToast);
  const hasLoadedRef = useRef(false);

  useEffect(() => {
    activeTabRef.current = activeTab;
  }, [activeTab]);

  useEffect(() => {
    activeContactIdRef.current = activeContactId;
  }, [activeContactId]);

  useEffect(() => {
    pushToastRef.current = pushToast;
  }, [pushToast]);

  const replaceSession = useCallback((session: ChatSession) => {
    setSessions((prev) => ({ ...prev, [session.contact.id]: session }));
    setContacts((prev) => upsertContact(prev, mapSessionToUiContact(session)));
  }, []);

  const refresh = useCallback(async (options: RefreshOptions = {}) => {
    try {
      const nextContacts = (await fetchContacts()).map((contact) => mapDomainContactToUi(contact));
      setContacts((prev) => {
        const prevMap = new Map(prev.map((contact) => [contact.id, contact]));

        if (options.notify && prev.length > 0) {
          for (const nextContact of nextContacts) {
            const previous = prevMap.get(nextContact.id);
            if (!previous) continue;
            const unreadIncreased = nextContact.unread > previous.unread;
            const isCurrentConversation =
              activeTabRef.current === 'chat' && activeContactIdRef.current === nextContact.id;
            if (!unreadIncreased || !nextContact.lastMessage || isCurrentConversation) {
              continue;
            }
            pushToastRef.current({
              title: nextContact.name,
              message: _truncateToast(nextContact.lastMessage),
              avatar: nextContact.avatar,
            });
          }
        }

        return nextContacts.map((contact) => mergeContact(prevMap.get(contact.id), contact));
      });
      hasLoadedRef.current = true;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh({ notify: false });
  }, [refresh]);

  const syncSession = useCallback(async (npcId: string, options: SessionSyncOptions = {}) => {
    try {
      const session = await fetchSession(npcId, {
        signal: options.signal,
        markRead: options.markRead,
      });
      replaceSession(session);
      return session;
    } catch (error) {
      if (options.signal?.aborted) {
        throw error;
      }
      return null;
    }
  }, [replaceSession]);

  useEffect(() => {
    const handleWake = () => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
        return;
      }
      void refresh({ notify: true });
      // Only sync the full session on focus when the user is actively chatting
      if (activeContactIdRef.current && activeTabRef.current === 'chat') {
        void syncSession(activeContactIdRef.current, {
          markRead: true,
        });
      }
    };

    // Background polling: 30s instead of 8s, contacts only (no full session)
    const intervalId = window.setInterval(() => {
      // Skip polling entirely when tab is hidden
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
        return;
      }
      void refresh({ notify: hasLoadedRef.current });
    }, 30_000);

    window.addEventListener('focus', handleWake);
    document.addEventListener('visibilitychange', handleWake);
    return () => {
      window.clearInterval(intervalId);
      window.removeEventListener('focus', handleWake);
      document.removeEventListener('visibilitychange', handleWake);
    };
  }, [refresh, syncSession]);

  useEffect(() => {
    if (!activeContactId) {
      return;
    }
    const timerId = window.setTimeout(() => {
      void syncSession(activeContactId, { markRead: activeTab === 'chat' });
    }, 0);
    return () => window.clearTimeout(timerId);
  }, [activeContactId, activeTab, syncSession]);

  const updateContactActivity = useCallback((contactId: string, lastMessage: string, unreadDelta: number = 0) => {
    setContacts((prev) =>
      prev.map((c) =>
        c.id === contactId
          ? { ...c, lastMessage, lastActivity: Date.now(), time: _relativeTime(Date.now()), unread: Math.max(0, c.unread + unreadDelta) }
          : c
      )
    );
    setSessions((prev) => {
      const session = prev[contactId];
      if (!session) {
        return prev;
      }
      return {
        ...prev,
        [contactId]: {
          ...session,
          contact: {
            ...session.contact,
            lastMessage,
            unread: Math.max(0, session.contact.unread + unreadDelta),
          },
        },
      };
    });
  }, []);

  const markRead = useCallback((contactId: string) => {
    setContacts((prev) => prev.map((c) => (c.id === contactId ? { ...c, unread: 0 } : c)));
    setSessions((prev) => {
      const session = prev[contactId];
      if (!session) {
        return prev;
      }
      return {
        ...prev,
        [contactId]: {
          ...session,
          contact: {
            ...session.contact,
            unread: 0,
          },
        },
      };
    });
  }, []);

  const togglePin = useCallback((contactId: string) => {
    setContacts((prev) => prev.map((c) => (c.id === contactId ? { ...c, pinned: !c.pinned } : c)));
  }, []);

  const getSession = useCallback((npcId: string) => sessions[npcId] ?? null, [sessions]);

  return (
    <ContactsContext.Provider
      value={{
        contacts,
        loading,
        refresh,
        updateContactActivity,
        markRead,
        togglePin,
        getSession,
        syncSession,
        replaceSession,
      }}
    >
      {children}
    </ContactsContext.Provider>
  );
}

export function useContacts() {
  const context = useContext(ContactsContext);
  if (!context) {
    throw new Error('useContacts must be used within ContactsProvider');
  }
  return context;
}

function _relativeTime(ts: number): string {
  const now = Date.now();
  const diff = now - ts;
  if (diff < 60000) return '刚刚';
  if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`;
  const d = new Date(ts);
  return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}`;
}
