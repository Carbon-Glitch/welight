import { ChevronDown } from 'lucide-react';
import { MemoMessageBubble, type UiMessage } from './MessageBubble';

interface MessageListProps {
  messages: UiMessage[];
  streamingMessages: UiMessage[];
  contactName: string;
  contactAvatar: string;
  userAvatar: string;
  scrollRef: React.RefObject<HTMLDivElement | null>;
  showScrollToBottom: boolean;
  onAvatarClick: () => void;
  onAvatarDoubleClick: () => void;
  onImagePreview: (images: string[], index: number) => void;
  onContextMenu: (e: React.MouseEvent, msg: UiMessage) => void;
  onRedPacketClick: (msg: UiMessage) => void;
}

export default function MessageList({
  messages,
  streamingMessages,
  contactName,
  contactAvatar,
  userAvatar,
  scrollRef,
  showScrollToBottom,
  onAvatarClick,
  onAvatarDoubleClick,
  onImagePreview,
  onContextMenu,
  onRedPacketClick,
}: MessageListProps) {
  return (
    <>
      {/* Messages area */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto scrollbar-thin px-5 py-4">
        {/* Date separator */}
        <div className="flex items-center justify-center mb-5">
          <span
            className="text-xs px-3 py-1 rounded-full"
            style={{ background: 'rgba(0,0,0,0.04)', color: 'var(--text-muted)' }}
          >
            今天
          </span>
        </div>

        {/* Messages */}
        {messages.map((msg, idx) => {
          const isConsecutive = idx > 0 && messages[idx - 1].sender === msg.sender;
          const isLastOfGroup = idx === messages.length - 1 || messages[idx + 1].sender !== msg.sender;
          return (
            <MemoMessageBubble
              key={msg.id}
              msg={msg}
              contactAvatar={contactAvatar}
              contactName={contactName}
              userAvatar={userAvatar}
              isConsecutive={isConsecutive}
              isLastOfGroup={isLastOfGroup}
              animationDelay={0}
              onAvatarClick={onAvatarClick}
              onAvatarDoubleClick={onAvatarDoubleClick}
              onImagePreview={onImagePreview}
              onContextMenu={onContextMenu}
              onRedPacketClick={onRedPacketClick}
            />
          );
        })}

        {/* Streaming messages */}
        {streamingMessages.map((msg, idx) => {
          const isConsecutive = idx > 0 && streamingMessages[idx - 1].sender === msg.sender;
          const isLastOfGroup = idx === streamingMessages.length - 1 || streamingMessages[idx + 1].sender !== msg.sender;
          return (
            <MemoMessageBubble
              key={msg.id}
              msg={msg}
              contactAvatar={contactAvatar}
              contactName={contactName}
              userAvatar={userAvatar}
              isConsecutive={isConsecutive}
              isLastOfGroup={isLastOfGroup}
              animationDelay={idx * 24}
              onAvatarClick={onAvatarClick}
              onAvatarDoubleClick={onAvatarDoubleClick}
              onImagePreview={onImagePreview}
              onContextMenu={onContextMenu}
              onRedPacketClick={onRedPacketClick}
            />
          );
        })}
      </div>

      {/* Scroll to bottom */}
      {showScrollToBottom && (
        <button
          onClick={() => {
            if (scrollRef.current) {
              scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
            }
          }}
          className="absolute bottom-20 right-6 w-9 h-9 rounded-full flex items-center justify-center shadow-lg transition-transform hover:scale-105 z-10"
          style={{ background: '#FFFFFF', boxShadow: '0 2px 8px rgba(0,0,0,0.12)' }}
        >
          <ChevronDown size={18} style={{ color: 'var(--text-secondary)' }} />
        </button>
      )}
    </>
  );
}
