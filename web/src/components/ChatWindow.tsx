import { useState, useRef, useEffect, useCallback, useMemo } from 'react';
import { useContacts, type UiContact } from '../hooks/useContacts';
import { useAppContext } from '../lib/appContext';
import { RedPacketSendDialog } from './RedPacketSendDialog';
import RedPacketDetail from './RedPacketDetail';
import DevPreviewPanel from './DevPreviewPanel';
import ChatHeader from './chat/ChatHeader';
import ContextMenu from './chat/ContextMenu';
import ChatInputBar from './chat/ChatInputBar';
import MessageList from './chat/MessageList';

import { type UiMessage } from './chat/MessageBubble';
import { useMediaInput } from '../hooks/useMediaInput';
import { useChatStream } from '../hooks/useChatStream';

interface ChatWindowProps {
  contact: UiContact;
  markSessionRead: boolean;
  onAvatarClick: () => void;
  onMessageSent?: (text: string) => void;
  onMessageReceived?: (text: string, contactId: string) => void;
}

export default function ChatWindow({ contact, markSessionRead, onAvatarClick, onMessageSent, onMessageReceived }: ChatWindowProps) {
  const { openImagePreview, pendingChatTopic, setPendingChatTopic } = useAppContext();
  
  const [dismissedMomentHints, setDismissedMomentHints] = useState<Set<string>>(() => new Set());
  
  const { getSession, syncSession, replaceSession } = useContacts();

  // Media hook
  const {
    pendingImage,
    handleImageSelected,
    clearPendingImage,
    releaseAllTransientUrls,
  } = useMediaInput(contact.id);

  // Chat Stream hook
  const {
    messages,
    setMessages,
    isTyping,
    streamingBubbles,
    streamingMessages,
    userBalance,
    setUserBalance,
    handleSendText,
    handleSendRedPacket,
  } = useChatStream({
    contactId: contact.id,
    markSessionRead,
    onMessageSent,
    onMessageReceived,
    releaseAllTransientUrls,
    getSession,
    syncSession,
    replaceSession,
    pendingChatTopic,
    setPendingChatTopic,
  });

  // UI state
  const [contextMenu, setContextMenu] = useState<{ x: number; y: number; msg: UiMessage } | null>(null);
  const [replyTo, setReplyTo] = useState<UiMessage | null>(null);
  const [showScrollToBottom, setShowScrollToBottom] = useState(false);
  const [devPreviewContactId, setDevPreviewContactId] = useState<string | null>(null);
  const [showRedPacketDialog, setShowRedPacketDialog] = useState(false);
  const [redPacketDetailMsg, setRedPacketDetailMsg] = useState<UiMessage | null>(null);
  
  const scrollRef = useRef<HTMLDivElement>(null);
  const isNearBottomRef = useRef(true);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const avatarClickTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const momentHint = useMemo(() => {
    const session = getSession(contact.id);
    const hint = session?.momentActivityHint;
    if (hint && !dismissedMomentHints.has(hint.postId)) {
      return hint;
    }
    return null;
  }, [contact.id, getSession, dismissedMomentHints]);

  // Auto scroll logic
  useEffect(() => {
    if (scrollRef.current && isNearBottomRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isTyping, streamingBubbles, streamingMessages]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const onScroll = () => {
      const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 150;
      isNearBottomRef.current = nearBottom;
      setShowScrollToBottom(!nearBottom);
    };
    el.addEventListener('scroll', onScroll);
    return () => el.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    return () => {
      if (avatarClickTimerRef.current) clearTimeout(avatarClickTimerRef.current);
    };
  }, []);

  // Avatar clicks
  const handleAvatarSingleClick = useCallback(() => {
    if (avatarClickTimerRef.current) clearTimeout(avatarClickTimerRef.current);
    avatarClickTimerRef.current = setTimeout(() => {
      avatarClickTimerRef.current = null;
      onAvatarClick();
    }, 180);
  }, [onAvatarClick]);

  const handleAvatarDoubleClick = useCallback((event?: React.MouseEvent) => {
    if (event) {
      event.preventDefault();
      event.stopPropagation();
    }
    if (avatarClickTimerRef.current) {
      clearTimeout(avatarClickTimerRef.current);
      avatarClickTimerRef.current = null;
    }
    openImagePreview([contact.avatar], 0);
  }, [contact.avatar, openImagePreview]);

  const onSendWrapper = useCallback((text: string, fullText: string) => {
    isNearBottomRef.current = true;
    setReplyTo(null);
    handleSendText(text, fullText, pendingImage, clearPendingImage);
  }, [handleSendText, pendingImage, clearPendingImage]);

  const onSendRedPacketWrapper = useCallback(async (amount: number, blessing: string) => {
    setShowRedPacketDialog(false);
    isNearBottomRef.current = true;
    await handleSendRedPacket(amount, blessing);
  }, [handleSendRedPacket]);

  return (
    <div className="flex flex-col h-full flex-1 relative" style={{ background: 'var(--bg-chat)' }}>
      <ChatHeader
        contact={contact}
        isTyping={isTyping}
        onAvatarClick={handleAvatarSingleClick}
        onAvatarDoubleClick={handleAvatarDoubleClick}
        onDevPreviewOpen={() => setDevPreviewContactId(contact.id)}
      />

      {momentHint ? (
        <div
          className="mx-4 mt-2 px-3 py-2 rounded-lg flex items-center justify-between gap-2 text-xs"
          style={{ background: 'rgba(214,90,49,0.1)', border: '1px solid rgba(214,90,49,0.2)' }}
        >
          <button
            type="button"
            className="flex-1 text-left"
            style={{ color: 'var(--text-primary)' }}
            onClick={() => {
              if (setPendingChatTopic) {
                setPendingChatTopic({
                  npcId: contact.id,
                  postId: momentHint.postId,
                  anchorId: `${momentHint.postId}:${contact.id}`,
                });
              }
            }}
          >
            <span style={{ color: '#D65A31', fontWeight: 600 }}>{contact.name}</span>
            {' 刚发了一条朋友圈'}
            {momentHint.preview ? `：${momentHint.preview}` : ''}
            {momentHint.publishedLabel ? ` · ${momentHint.publishedLabel}` : ''}
          </button>
          <button
            type="button"
            className="shrink-0 px-2 py-1 rounded"
            style={{ color: 'var(--text-muted)' }}
            onClick={() => {
              setDismissedMomentHints((prev) => new Set(prev).add(momentHint.postId));
            }}
          >
            关闭
          </button>
        </div>
      ) : null}

      <MessageList
        messages={messages}
        streamingMessages={streamingMessages}
        contactName={contact.name}
        contactAvatar={contact.avatar}
        userAvatar="/images/avatar-me.jpg"
        scrollRef={scrollRef}
        showScrollToBottom={showScrollToBottom}
        onAvatarClick={handleAvatarSingleClick}
        onAvatarDoubleClick={handleAvatarDoubleClick}
        onImagePreview={openImagePreview}
        onContextMenu={(event, msg) => {
          event.preventDefault();
          setContextMenu({ x: event.clientX, y: event.clientY, msg });
        }}
        onRedPacketClick={(m) => setRedPacketDetailMsg(m)}
      />

      <ChatInputBar
        contactName={contact.name}
        responseHint={contact.responseHint || '写下想对他说的话...'}
        pendingImage={pendingImage}
        replyTo={replyTo}
        onSend={onSendWrapper}
        onImageSelected={handleImageSelected}
        onClearPendingImage={clearPendingImage}
        onOpenRedPacket={() => setShowRedPacketDialog(true)}
        onCancelReply={() => setReplyTo(null)}
        onImagePreview={openImagePreview}
        textareaRef={textareaRef}
      />

      {/* Developer Context Preview Modal */}
      <DevPreviewPanel
        contactId={contact.id}
        open={devPreviewContactId === contact.id}
        onClose={() => setDevPreviewContactId(null)}
      />

      <ContextMenu
        menu={contextMenu}
        onClose={() => setContextMenu(null)}
        onReply={(msg) => {
          setReplyTo(msg);
          textareaRef.current?.focus();
        }}
        onRetract={(msgId) => {
          setMessages((prev) => prev.filter((m) => m.id !== msgId));
        }}
      />

      <RedPacketSendDialog
        open={showRedPacketDialog}
        balance={userBalance}
        contactName={contact.name}
        onClose={() => setShowRedPacketDialog(false)}
        onSend={onSendRedPacketWrapper}
      />

      <RedPacketDetail
        open={!!redPacketDetailMsg}
        amount={Number(redPacketDetailMsg?.payload?.amount || 0)}
        blessing={String(redPacketDetailMsg?.payload?.blessing || redPacketDetailMsg?.content || '恭喜发财，大吉大利')}
        senderName={redPacketDetailMsg?.sender === 'user' ? '我' : contact.name}
        senderAvatar={redPacketDetailMsg?.sender === 'user' ? '/images/avatar-me.jpg' : contact.avatar}
        isSenderUser={redPacketDetailMsg?.sender === 'user'}
        status={(redPacketDetailMsg?.payload?.red_packet_status as 'unclaimed' | 'claimed') || 'unclaimed'}
        npcId={contact.id}
        messageId={redPacketDetailMsg?.id || ''}
        onClose={() => setRedPacketDetailMsg(null)}
        onClaimed={(balanceAfter) => {
          setUserBalance(balanceAfter);
          setMessages((prev) =>
            prev.map((message) =>
              message.id === redPacketDetailMsg?.id
                ? { ...message, payload: { ...(message.payload ?? {}), red_packet_status: 'claimed' } }
                : message
            )
          );
          setRedPacketDetailMsg((message) =>
            message ? { ...message, payload: { ...(message.payload ?? {}), red_packet_status: 'claimed' } } : message
          );
          void syncSession(contact.id, { markRead: markSessionRead });
        }}
      />
    </div>
  );
}
