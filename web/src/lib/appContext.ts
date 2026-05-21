import { createContext, useContext } from 'react';
import type { UiContact } from '../hooks/useContacts';

export type ToastItem = {
  id: string;
  title: string;
  message: string;
  avatar?: string;
};

export type PendingChatTopic = {
  npcId: string;
  postId: string;
  anchorId?: string;
};

export type AppContextType = {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  activeContact: UiContact | null;
  setActiveContact: (contact: UiContact | null) => void;
  pendingChatTopic: PendingChatTopic | null;
  setPendingChatTopic: (topic: PendingChatTopic | null) => void;
  toasts: ToastItem[];
  pushToast: (toast: Omit<ToastItem, 'id'>) => void;
  removeToast: (id: string) => void;
  unreadMoments: number;
  setUnreadMoments: React.Dispatch<React.SetStateAction<number>>;
  openImagePreview: (images: string[], startIndex?: number) => void;
  closeImagePreview: () => void;
  viewingNpcMoments: string | null;
  openNpcMoments: (npcId: string) => void;
  closeNpcMoments: () => void;
};

export const AppContext = createContext<AppContextType>({
  activeTab: 'chat',
  setActiveTab: () => {},
  activeContact: null,
  setActiveContact: () => {},
  pendingChatTopic: null,
  setPendingChatTopic: () => {},
  toasts: [],
  pushToast: () => {},
  removeToast: () => {},
  unreadMoments: 0,
  setUnreadMoments: () => {},
  openImagePreview: () => {},
  closeImagePreview: () => {},
  viewingNpcMoments: null,
  openNpcMoments: () => {},
  closeNpcMoments: () => {},
});

export function useAppContext() {
  return useContext(AppContext);
}
