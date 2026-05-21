import { useState, useRef, useEffect, useCallback, startTransition } from 'react';
import {
  sendMessageStream,
  bufferUserMessage,
  bufferImageMessage,
  bufferRedPacket,
  replyToRecentMessages,
  acknowledgeVisibleMessages,
  type SendMessageTopicContext,
} from '../lib/chatApi';
import type { ChatSession, Message as ApiMessage } from '../lib/types';
import type { UiMessage, PendingImageDraft } from '../components/chat/MessageBubble';
import type { PendingChatTopic } from '../lib/appContext';

export const TYPING_MIN_VISIBLE_MS = 600;
export const USER_REPLY_BUFFER_MS = 2000;

export function mapApiMessages(messages: ApiMessage[]): UiMessage[] {
  return messages
    .filter((m) => m.sender === 'npc' || m.sender === 'user')
    .map((m) => ({
      id: m.id,
      sender: m.sender === 'user' ? 'user' : 'ai',
      content: m.text,
      type: m.contentType === 'image' ? 'image' : m.contentType === 'sticker' ? 'sticker' : m.contentType === 'red_packet' ? 'red_packet' : 'text',
      images: m.imageUrl ? [m.imageUrl] : undefined,
      stickerUrl: typeof m.payload?.sticker_url === 'string' ? m.payload.sticker_url : undefined,
      assetEmoji: m.assetEmoji,
      assetLabel: m.assetLabel,
      payload: m.payload,
      time: m.time || '',
      read: true,
      deliveryStatus: 'sent',
    } as UiMessage));
}

export function messageSyncSignature(messages: UiMessage[]): string {
  return messages.map((message) => `${message.id}:${message.deliveryStatus ?? ''}:${message.content}`).join('|');
}

export function reconcileMessages(localMsgs: UiMessage[], serverMsgs: UiMessage[]): UiMessage[] {
  const result: UiMessage[] = [];
  let localIdx = 0;
  let serverIdx = 0;

  while (localIdx < localMsgs.length || serverIdx < serverMsgs.length) {
    const local = localMsgs[localIdx];
    const server = serverMsgs[serverIdx];

    // Preserve local temporary user messages (starting with 'm', typical for buffered text messages)
    if (local && local.sender === 'user' && local.id.startsWith('m')) {
      result.push(local);
      localIdx++;
      // Skip the corresponding server user message(s) which might be the merged version
      while (serverIdx < serverMsgs.length && serverMsgs[serverIdx].sender === 'user') {
        serverIdx++;
      }
      continue;
    }

    if (server) {
      if (server.sender === 'user') {
        if (local && local.id === server.id) {
          result.push(server); // Prefer server message for updated status
          localIdx++;
          serverIdx++;
        } else {
          result.push(server);
          serverIdx++;
          if (local && local.sender === 'user') {
            localIdx++;
          }
        }
      } else if (server.sender === 'ai') {
        result.push(server);
        serverIdx++;
        if (local && local.id === server.id) {
          localIdx++;
        }
      } else {
        result.push(server);
        serverIdx++;
        if (local && local.id === server.id) {
          localIdx++;
        }
      }
    } else if (local) {
      result.push(local);
      localIdx++;
    }
  }

  return result;
}

export interface UseChatStreamOptions {
  contactId: string;
  markSessionRead: boolean;
  onMessageSent?: (text: string) => void;
  onMessageReceived?: (text: string, contactId: string) => void;
  releaseAllTransientUrls: () => void;
  getSession: (contactId: string) => ChatSession | null;
  syncSession: (contactId: string, options: { markRead?: boolean; signal?: AbortSignal }) => Promise<ChatSession | null>;
  replaceSession: (session: ChatSession) => void;
  pendingChatTopic?: PendingChatTopic | null;
  setPendingChatTopic?: (topic: PendingChatTopic | null) => void;
}

export function useChatStream({
  contactId,
  markSessionRead,
  onMessageSent,
  onMessageReceived,
  releaseAllTransientUrls,
  getSession,
  syncSession,
  replaceSession,
  pendingChatTopic,
  setPendingChatTopic,
}: UseChatStreamOptions) {
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [isTyping, setIsTyping] = useState(false);
  const [streamingBubbles, setStreamingBubbles] = useState<string[]>([]);
  const [streamingMessages, setStreamingMessages] = useState<UiMessage[]>([]);
  const [userBalance, setUserBalance] = useState(888888);

  const activeTopicRef = useRef<SendMessageTopicContext | undefined>(undefined);
  const isWaitingReplyRef = useRef(false);
  const hasBufferedTextReplyRef = useRef(false);
  const isReplyingToBufferedTextRef = useRef(false);
  const userReplyBufferTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const streamBubbleRef = useRef<string[]>([]);
  const streamMessagesRef = useRef<UiMessage[]>([]);
  const pendingDeltaQueueRef = useRef<{ delta: string; isNewBubble: boolean; messageId?: string; isFinalChunk?: boolean }[]>([]);
  const typingVisibleUntilRef = useRef(0);
  const typingRevealTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const streamRafRef = useRef<number | null>(null);
  const isMountedRef = useRef(true);
  const activeContactIdRef = useRef(contactId);

  const sessionRequestSeqRef = useRef(0);
  const streamRunSeqRef = useRef(0);
  const activeStreamControllerRef = useRef<AbortController | null>(null);
  const ackedVisibleMessageIdsRef = useRef<Set<string>>(new Set());
  const pendingVisibleAckPromisesRef = useRef<Promise<unknown>[]>([]);

  const markSessionReadRef = useRef(markSessionRead);
  const replaceSessionRef = useRef(replaceSession);
  const onMessageReceivedRef = useRef(onMessageReceived);
  const getSessionRef = useRef(getSession);
  const messagesRef = useRef(messages);
  const cachedSession = getSession(contactId);

  useEffect(() => {
    markSessionReadRef.current = markSessionRead;
  }, [markSessionRead]);

  useEffect(() => {
    replaceSessionRef.current = replaceSession;
  }, [replaceSession]);

  useEffect(() => {
    onMessageReceivedRef.current = onMessageReceived;
  }, [onMessageReceived]);

  useEffect(() => {
    getSessionRef.current = getSession;
  }, [getSession]);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  useEffect(() => {
    if (pendingChatTopic?.npcId === contactId) {
      activeTopicRef.current = {
        topicPostId: pendingChatTopic.postId,
        topicAnchorId: pendingChatTopic.anchorId || `${pendingChatTopic.postId}:${contactId}`,
      };
    }
  }, [pendingChatTopic, contactId]);

  const commitStreamingMessages = useCallback(() => {
    if (streamRafRef.current) return;
    streamRafRef.current = requestAnimationFrame(() => {
      if (isMountedRef.current) {
        setStreamingMessages(streamMessagesRef.current);
        setStreamingBubbles(streamMessagesRef.current.filter((message) => message.type === 'text').map((message) => message.content));
      }
      streamRafRef.current = null;
    });
  }, []);

  const appendStreamingText = useCallback((delta: string, isNewBubble: boolean, messageId?: string) => {
    const current = [...streamMessagesRef.current];
    const last = current[current.length - 1];
    if (isNewBubble || !last || last.type !== 'text') {
      current.push({
        id: messageId || `stream-text-${Date.now()}-${current.length}`,
        sender: 'ai',
        content: delta,
        type: 'text',
        time: '刚刚',
        read: true,
        deliveryStatus: 'sent',
      });
    } else {
      current[current.length - 1] = {
        ...last,
        id: messageId || last.id,
        content: `${last.content}${delta}`,
      };
    }
    streamMessagesRef.current = current;
    commitStreamingMessages();
  }, [commitStreamingMessages]);

  const appendStreamingMessage = useCallback((message: {
    id: string;
    contentType: ApiMessage['contentType'];
    text: string;
    time: string;
    payload?: Record<string, unknown>;
    assetEmoji?: string;
    assetLabel?: string;
    imageUrl?: string;
  }) => {
    const nextMessage: UiMessage = {
      id: message.id,
      sender: 'ai',
      content: message.text,
      type: message.contentType === 'image' ? 'image' : message.contentType === 'sticker' ? 'sticker' : message.contentType === 'red_packet' ? 'red_packet' : 'text',
      images: message.imageUrl ? [message.imageUrl] : undefined,
      stickerUrl: typeof message.payload?.sticker_url === 'string' ? message.payload.sticker_url : undefined,
      assetEmoji: message.assetEmoji,
      assetLabel: message.assetLabel,
      payload: message.payload,
      time: message.time || '刚刚',
      read: true,
      deliveryStatus: 'sent',
    };
    streamMessagesRef.current = [...streamMessagesRef.current, nextMessage];
    setStreamingMessages(streamMessagesRef.current);
    setStreamingBubbles(streamMessagesRef.current.filter((item) => item.type === 'text').map((item) => item.content));
  }, []);

  const acknowledgeVisibleNpcMessages = useCallback((messageIds: string[]): Promise<unknown> => {
    const ids = messageIds.filter((id) => id && !ackedVisibleMessageIdsRef.current.has(id));
    if (ids.length === 0) return Promise.resolve();
    ids.forEach((id) => ackedVisibleMessageIdsRef.current.add(id));
    const promise = acknowledgeVisibleMessages(contactId, ids)
      .catch(() => {
        ids.forEach((id) => ackedVisibleMessageIdsRef.current.delete(id));
      });
    pendingVisibleAckPromisesRef.current = [...pendingVisibleAckPromisesRef.current, promise];
    promise.finally(() => {
      pendingVisibleAckPromisesRef.current = pendingVisibleAckPromisesRef.current.filter((item) => item !== promise);
    });
    return promise;
  }, [contactId]);

  const flushVisibleMessageAcks = useCallback(async () => {
    while (pendingVisibleAckPromisesRef.current.length > 0) {
      await Promise.allSettled([...pendingVisibleAckPromisesRef.current]);
    }
  }, []);

  const promoteVisibleStreamingMessages = useCallback(() => {
    if (streamRafRef.current) {
      cancelAnimationFrame(streamRafRef.current);
      streamRafRef.current = null;
    }
    if (typingRevealTimerRef.current) {
      clearTimeout(typingRevealTimerRef.current);
      typingRevealTimerRef.current = null;
    }
    const queuedDeltas = pendingDeltaQueueRef.current;
    pendingDeltaQueueRef.current = [];
    setIsTyping(false);
    for (const item of queuedDeltas) {
      appendStreamingText(item.delta, item.isNewBubble, item.messageId);
    }
    void acknowledgeVisibleNpcMessages(queuedDeltas.filter((item) => item.isFinalChunk && item.messageId).map((item) => item.messageId as string));
    const visibleMessages = streamMessagesRef.current.filter((message) => message.content || message.type !== 'text');
    if (visibleMessages.length > 0) {
      setMessages((prev) => {
        const existingIds = new Set(prev.map((message) => message.id));
        return [...prev, ...visibleMessages.filter((message) => !existingIds.has(message.id))];
      });
    }
    streamBubbleRef.current = [];
    streamMessagesRef.current = [];
    setStreamingBubbles([]);
    setStreamingMessages([]);
  }, [acknowledgeVisibleNpcMessages, appendStreamingText]);

  const revealQueuedDeltas = useCallback(function revealQueuedDeltas() {
    if (!isMountedRef.current) return;
    const waitMs = typingVisibleUntilRef.current - Date.now();
    if (waitMs > 0) {
      if (!typingRevealTimerRef.current) {
        typingRevealTimerRef.current = setTimeout(() => {
          typingRevealTimerRef.current = null;
          revealQueuedDeltas();
        }, waitMs);
      }
      return;
    }

    const queue = pendingDeltaQueueRef.current;
    if (queue.length === 0) return;
    pendingDeltaQueueRef.current = [];
    setIsTyping(false);
    const visibleAckIds: string[] = [];
    for (const item of queue) {
      appendStreamingText(item.delta, item.isNewBubble, item.messageId);
      if (item.isFinalChunk && item.messageId) {
        visibleAckIds.push(item.messageId);
      }
    }
    void acknowledgeVisibleNpcMessages(visibleAckIds);
  }, [acknowledgeVisibleNpcMessages, appendStreamingText]);

  const triggerBufferedReply = useCallback(async (runContactId: string) => {
    if (!hasBufferedTextReplyRef.current) return;
    if (isWaitingReplyRef.current || isReplyingToBufferedTextRef.current) return;
    if (!isMountedRef.current || runContactId !== activeContactIdRef.current) return;

    hasBufferedTextReplyRef.current = false;
    isReplyingToBufferedTextRef.current = true;
    isWaitingReplyRef.current = true;
    setIsTyping(true);

    try {
      const result = await replyToRecentMessages(runContactId);
      if (!isMountedRef.current || runContactId !== activeContactIdRef.current) {
        replaceSessionRef.current(result.session);
        return;
      }
      replaceSessionRef.current(result.session);
      releaseAllTransientUrls();
      startTransition(() => {
        setMessages(prev => reconcileMessages(prev, mapApiMessages(result.session.messages)));
        setUserBalance(result.session.userProfile.redPacketBalance);
      });
      const lastMsg = result.session.messages[result.session.messages.length - 1];
      if (lastMsg) onMessageReceivedRef.current?.(lastMsg.text || '[贴纸]', runContactId);
    } finally {
      if (runContactId === activeContactIdRef.current) {
        setIsTyping(false);
        isWaitingReplyRef.current = false;
      }
      isReplyingToBufferedTextRef.current = false;
      if (hasBufferedTextReplyRef.current && runContactId === activeContactIdRef.current) {
        if (userReplyBufferTimerRef.current) clearTimeout(userReplyBufferTimerRef.current);
        userReplyBufferTimerRef.current = setTimeout(() => {
          userReplyBufferTimerRef.current = null;
          void triggerBufferedReply(runContactId);
        }, USER_REPLY_BUFFER_MS);
      }
    }
  }, [releaseAllTransientUrls]);

  const scheduleBufferedReply = useCallback((runContactId: string) => {
    if (userReplyBufferTimerRef.current) {
      clearTimeout(userReplyBufferTimerRef.current);
    }
    userReplyBufferTimerRef.current = setTimeout(() => {
      userReplyBufferTimerRef.current = null;
      void triggerBufferedReply(runContactId);
    }, USER_REPLY_BUFFER_MS);
  }, [triggerBufferedReply]);

  const doSendMessage = useCallback(async (text: string, localMessageIds: string[] = []) => {
    const runSeq = streamRunSeqRef.current + 1;
    streamRunSeqRef.current = runSeq;
    const runContactId = contactId;
    const isCurrentRun = () => (
      isMountedRef.current &&
      runSeq === streamRunSeqRef.current &&
      runContactId === activeContactIdRef.current
    );
    if (activeStreamControllerRef.current) {
      promoteVisibleStreamingMessages();
      activeStreamControllerRef.current.abort();
    }
    await flushVisibleMessageAcks();
    const streamController = new AbortController();
    activeStreamControllerRef.current = streamController;
    isWaitingReplyRef.current = true;
    streamBubbleRef.current = [];
    streamMessagesRef.current = [];
    pendingDeltaQueueRef.current = [];
    typingVisibleUntilRef.current = 0;
    setIsTyping(false);
    setStreamingBubbles([]);
    setStreamingMessages([]);

    const topicContext = activeTopicRef.current;
    try {
      const result = await sendMessageStream(runContactId, text, {
        signal: streamController.signal,
        onAck: () => {
          if (!isCurrentRun() || localMessageIds.length === 0) return;
          setMessages((prev) =>
            prev.map((m) => (localMessageIds.includes(m.id) ? { ...m, deliveryStatus: 'sent' } : m))
          );
        },
        onTypingStart: ({ durationEstimate }) => {
          if (!isCurrentRun()) return;
          const visibleMs = Math.max(TYPING_MIN_VISIBLE_MS, durationEstimate * 1000);
          typingVisibleUntilRef.current = Math.max(typingVisibleUntilRef.current, Date.now() + visibleMs);
          setIsTyping(true);
        },
        onTypingStop: () => {
          if (!isCurrentRun()) return;
          revealQueuedDeltas();
        },
        onReplyDelta: (delta, isNewBubble, messageId, isFinalChunk) => {
          if (!isCurrentRun()) return;
          pendingDeltaQueueRef.current.push({ delta, isNewBubble: isNewBubble ?? false, messageId, isFinalChunk });
          revealQueuedDeltas();
        },
        onReplyMessage: (message) => {
          if (!isCurrentRun()) return;
          setIsTyping(false);
          appendStreamingMessage(message);
          void acknowledgeVisibleNpcMessages([message.id]);
        },
      }, topicContext);
      if (topicContext) {
        activeTopicRef.current = undefined;
        if (pendingChatTopic?.npcId === runContactId) {
          setPendingChatTopic?.(null);
        }
      }
      if (!isCurrentRun()) {
        replaceSessionRef.current(result.session);
        const lastMsg = result.session.messages[result.session.messages.length - 1];
        if (lastMsg) onMessageReceivedRef.current?.(lastMsg.text || '[贴纸]', runContactId);
        return;
      }
      typingVisibleUntilRef.current = 0;
      revealQueuedDeltas();
      if (streamRafRef.current) {
        cancelAnimationFrame(streamRafRef.current);
        streamRafRef.current = null;
      }
      if (isMountedRef.current) {
        setIsTyping(false);
        setStreamingBubbles([]);
        setStreamingMessages([]);
        streamBubbleRef.current = [];
        streamMessagesRef.current = [];
        replaceSessionRef.current(result.session);
        releaseAllTransientUrls();
        startTransition(() => {
          setMessages(prev => reconcileMessages(prev, mapApiMessages(result.session.messages)));
          setUserBalance(result.session.userProfile.redPacketBalance);
        });
      }
      const lastMsg = result.session.messages[result.session.messages.length - 1];
      if (lastMsg) {
        onMessageReceivedRef.current?.(lastMsg.text || '[贴纸]', runContactId);
      }
    } catch {
      if (streamRafRef.current) {
        cancelAnimationFrame(streamRafRef.current);
        streamRafRef.current = null;
      }
      if (typingRevealTimerRef.current) {
        clearTimeout(typingRevealTimerRef.current);
        typingRevealTimerRef.current = null;
      }
      if (isCurrentRun()) {
        setIsTyping(false);
        setStreamingBubbles([]);
        setStreamingMessages([]);
        streamBubbleRef.current = [];
        streamMessagesRef.current = [];
        setMessages((prev) =>
          prev.map((m) => {
            if (localMessageIds.length > 0) {
              return localMessageIds.includes(m.id) ? { ...m, deliveryStatus: 'failed' } : m;
            }
            return m.sender === 'user' && m.deliveryStatus === 'sending' ? { ...m, deliveryStatus: 'failed' } : m;
          })
        );
      }
    } finally {
      const shouldFinalizeRun = isCurrentRun();
      if (activeStreamControllerRef.current === streamController) {
        activeStreamControllerRef.current = null;
      }
      if (shouldFinalizeRun) {
        isWaitingReplyRef.current = false;
        if (hasBufferedTextReplyRef.current) {
          scheduleBufferedReply(runContactId);
        }
      }
    }
  }, [contactId, pendingChatTopic, setPendingChatTopic, promoteVisibleStreamingMessages, flushVisibleMessageAcks, appendStreamingMessage, acknowledgeVisibleNpcMessages, releaseAllTransientUrls, revealQueuedDeltas, scheduleBufferedReply]);
  void doSendMessage;

  // Load messages when contact changes
  useEffect(() => {
    isMountedRef.current = true;
    activeContactIdRef.current = contactId;
    sessionRequestSeqRef.current += 1;
    streamRunSeqRef.current += 1;
    activeStreamControllerRef.current?.abort();
    activeStreamControllerRef.current = null;
    isWaitingReplyRef.current = false;
    hasBufferedTextReplyRef.current = false;
    isReplyingToBufferedTextRef.current = false;
    if (userReplyBufferTimerRef.current) {
      clearTimeout(userReplyBufferTimerRef.current);
      userReplyBufferTimerRef.current = null;
    }
    streamBubbleRef.current = [];
    streamMessagesRef.current = [];
    pendingDeltaQueueRef.current = [];
    typingVisibleUntilRef.current = 0;
    setIsTyping(false);
    setStreamingBubbles([]);
    setStreamingMessages([]);
    
    const seededSession = getSessionRef.current(contactId);
    startTransition(() => {
      const initialMessages = seededSession ? mapApiMessages(seededSession.messages) : [];
      setMessages(initialMessages);
      setUserBalance(seededSession?.userProfile.redPacketBalance ?? 888888);
    });

    const requestSeq = sessionRequestSeqRef.current;
    const controller = new AbortController();
    syncSession(contactId, {
      signal: controller.signal,
      markRead: markSessionReadRef.current,
    }).then((session) => {
      if (!session || !isMountedRef.current || requestSeq !== sessionRequestSeqRef.current || contactId !== activeContactIdRef.current) return;
      if (isWaitingReplyRef.current || streamMessagesRef.current.length > 0) return;
      releaseAllTransientUrls();
      startTransition(() => {
        setMessages(prev => reconcileMessages(prev, mapApiMessages(session.messages)));
        setUserBalance(session.userProfile.redPacketBalance);
      });
    }).catch(() => {
      if (controller.signal.aborted || !isMountedRef.current || requestSeq !== sessionRequestSeqRef.current) return;
      if (!seededSession) {
        startTransition(() => setMessages([]));
      }
    });

    return () => {
      controller.abort();
      if (typingRevealTimerRef.current) clearTimeout(typingRevealTimerRef.current);
      if (userReplyBufferTimerRef.current) {
        clearTimeout(userReplyBufferTimerRef.current);
        userReplyBufferTimerRef.current = null;
      }
      if (streamRafRef.current) cancelAnimationFrame(streamRafRef.current);
      activeStreamControllerRef.current?.abort();
      activeStreamControllerRef.current = null;
    };
  }, [contactId, releaseAllTransientUrls, syncSession]);

  useEffect(() => {
    if (!cachedSession || cachedSession.contact.id !== contactId) return;
    if (isWaitingReplyRef.current || streamMessagesRef.current.length > 0) return;
    const currentMessages = messagesRef.current;
    if (currentMessages.some((message) => message.deliveryStatus === 'sending')) return;
    const nextMessages = reconcileMessages(currentMessages, mapApiMessages(cachedSession.messages));
    if (messageSyncSignature(nextMessages) === messageSyncSignature(currentMessages) && userBalance === cachedSession.userProfile.redPacketBalance) {
      return;
    }
    releaseAllTransientUrls();
    startTransition(() => {
      setMessages(nextMessages);
      setUserBalance(cachedSession.userProfile.redPacketBalance);
    });
  }, [cachedSession, contactId, releaseAllTransientUrls, userBalance]);

  useEffect(() => {
    return () => {
      isMountedRef.current = false;
      streamRunSeqRef.current += 1;
      activeStreamControllerRef.current?.abort();
      activeStreamControllerRef.current = null;
      if (userReplyBufferTimerRef.current) {
        clearTimeout(userReplyBufferTimerRef.current);
        userReplyBufferTimerRef.current = null;
      }
    };
  }, []);

  const handleSendText = useCallback((text: string, fullText: string, pendingImage?: PendingImageDraft | null, clearPendingImage?: () => void) => {
    if (pendingImage) {
      const tempId = `mimg-${Date.now()}`;
      const optimisticMessage: UiMessage = {
        id: tempId,
        sender: 'user',
        content: fullText,
        type: 'image',
        images: [pendingImage.previewUrl],
        assetLabel: pendingImage.fileName,
        time: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }),
        read: false,
        deliveryStatus: 'sending',
      };
      setMessages((prev) => [...prev, optimisticMessage]);
      clearPendingImage?.();
      onMessageSent?.(fullText || '[图片]');

      bufferImageMessage(contactId, pendingImage.file, fullText).then((session) => {
        if (!session) throw new Error('图片发送失败');
        hasBufferedTextReplyRef.current = true;
        setMessages((prev) =>
          prev.map((message) => (message.id === tempId ? { ...message, deliveryStatus: 'sent' } : message))
        );
        replaceSession(session);
        scheduleBufferedReply(contactId);
      }).catch((error) => {
        setMessages((prev) =>
          prev.map((message) => (message.id === tempId ? { ...message, deliveryStatus: 'failed' } : message))
        );
        alert(error instanceof Error ? error.message : '图片发送失败');
      });
      return;
    }

    const newMsg: UiMessage = {
      id: `m${Date.now()}`,
      sender: 'user',
      content: text,
      type: 'text',
      time: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }),
      read: false,
      deliveryStatus: 'sending',
    };
    setMessages((prev) => [...prev, newMsg]);
    onMessageSent?.(text);

    bufferUserMessage(contactId, fullText).then((session) => {
      if (session) {
        hasBufferedTextReplyRef.current = true;
        setMessages((prev) =>
          prev.map((m) => (m.id === newMsg.id ? { ...m, deliveryStatus: 'sent' } : m))
        );
        replaceSession(session);
        scheduleBufferedReply(contactId);
      } else {
        setMessages((prev) =>
          prev.map((m) => (m.id === newMsg.id ? { ...m, deliveryStatus: 'failed' } : m))
        );
      }
    });
  }, [contactId, onMessageSent, replaceSession, scheduleBufferedReply]);

  const handleSendRedPacket = useCallback(async (amount: number, blessing: string) => {
    const tempId = `rp-${Date.now()}`;
    const newMsg: UiMessage = {
      id: tempId,
      sender: 'user',
      content: blessing,
      type: 'red_packet',
      payload: { amount, blessing },
      time: new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }),
      read: false,
      deliveryStatus: 'sending',
    };
    setMessages((prev) => [...prev, newMsg]);
    onMessageSent?.(blessing || '[红包]');

    try {
      const result = await bufferRedPacket(contactId, amount, blessing);
      setUserBalance(result.balanceAfter);
      if (result.session) {
        const session = result.session;
        hasBufferedTextReplyRef.current = true;
        replaceSession(session);
        releaseAllTransientUrls();
        setMessages(prev => reconcileMessages(prev, mapApiMessages(session.messages)));
        setUserBalance(session.userProfile.redPacketBalance);
        scheduleBufferedReply(contactId);
      } else {
        setMessages((prev) =>
          prev.map((m) => (m.id === tempId ? { ...m, id: result.message.id, deliveryStatus: 'sent' as const } : m))
        );
        hasBufferedTextReplyRef.current = true;
        scheduleBufferedReply(contactId);
      }
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) => (m.id === tempId ? { ...m, deliveryStatus: 'failed' as const } : m))
      );
      alert(err instanceof Error ? err.message : '发送失败');
    }
  }, [contactId, onMessageSent, releaseAllTransientUrls, replaceSession, scheduleBufferedReply]);

  return {
    messages,
    setMessages,
    isTyping,
    streamingBubbles,
    streamingMessages,
    userBalance,
    setUserBalance,
    handleSendText,
    handleSendRedPacket,
  };
}
