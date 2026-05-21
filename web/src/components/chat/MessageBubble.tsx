import { memo } from 'react';

// ────────────────────────────────────────────
//  Types
// ────────────────────────────────────────────

export interface UiMessage {
  id: string;
  sender: 'user' | 'ai';
  content: string;
  type: 'text' | 'image' | 'sticker' | 'red_packet';
  images?: string[];
  stickerUrl?: string;
  assetEmoji?: string;
  assetLabel?: string;
  payload?: Record<string, unknown>;
  time: string;
  read: boolean;
  deliveryStatus?: 'sending' | 'sent' | 'failed';
}

export interface PendingImageDraft {
  file: File;
  previewUrl: string;
  fileName: string;
}

// ────────────────────────────────────────────
//  RedPacketBubble
// ────────────────────────────────────────────

export function RedPacketBubble({ msg, onClick }: { msg: UiMessage; onClick: () => void }) {
  const isClaimed = msg.payload?.red_packet_status === 'claimed';
  return (
    <div
      className="w-[220px] px-4 py-3 cursor-pointer select-none transition-all duration-200"
      style={{
        background: isClaimed
          ? '#F5F5F5'
          : 'linear-gradient(135deg, #FA5151 0%, #F05656 100%)',
        borderRadius: msg.sender === 'user' ? '12px 12px 4px 12px' : '12px 12px 12px 4px',
        boxShadow: isClaimed
          ? '0 1px 3px rgba(0,0,0,0.08)'
          : '0 2px 6px rgba(250,81,81,0.25)',
      }}
      onClick={onClick}
    >
      <div className="flex items-center gap-2.5 mb-2">
        <span
          className="text-2xl leading-none"
          style={{ filter: isClaimed ? 'grayscale(0.6)' : 'none', opacity: isClaimed ? 0.6 : 1 }}
        >
          🧧
        </span>
        <span
          className="text-sm font-medium line-clamp-1"
          style={{ color: isClaimed ? '#999' : '#fff' }}
        >
          {msg.content || '恭喜发财，大吉大利'}
        </span>
      </div>
      <div
        className="text-[10px] pt-1.5"
        style={{
          borderTop: `1px solid ${isClaimed ? 'rgba(0,0,0,0.06)' : 'rgba(255,255,255,0.15)'}`,
          color: isClaimed ? '#bbb' : 'rgba(255,255,255,0.6)',
        }}
      >
        {isClaimed ? '已领取' : '微信红包'}
      </div>
    </div>
  );
}

// ────────────────────────────────────────────
//  MessageBubble
// ────────────────────────────────────────────

export interface MessageBubbleProps {
  msg: UiMessage;
  contactAvatar: string;
  contactName: string;
  userAvatar: string;
  isConsecutive: boolean;
  isLastOfGroup: boolean;
  animationDelay: number;
  onAvatarClick: () => void;
  onAvatarDoubleClick: () => void;
  onImagePreview: (images: string[], index: number) => void;
  onContextMenu: (e: React.MouseEvent, msg: UiMessage) => void;
  onRedPacketClick?: (msg: UiMessage) => void;
}

function MessageBubble({
  msg,
  contactAvatar,
  contactName,
  userAvatar,
  isConsecutive,
  isLastOfGroup,
  animationDelay,
  onAvatarClick,
  onAvatarDoubleClick,
  onImagePreview,
  onContextMenu,
  onRedPacketClick,
}: MessageBubbleProps) {
  const stickerUrl = msg.stickerUrl || (typeof msg.payload?.sticker_url === 'string' ? msg.payload.sticker_url : '');
  return (
    <div
      className={`flex ${msg.sender === 'user' ? 'justify-end' : 'justify-start'} ${isConsecutive ? 'mb-1' : 'mb-4'} bubble-enter`}
      style={{ animationDelay: `${animationDelay}ms` }}
      onContextMenu={(e) => onContextMenu(e, msg)}
    >
      {msg.sender === 'ai' && !isConsecutive && (
        <button
          onClick={onAvatarClick}
          onDoubleClick={onAvatarDoubleClick}
          className="w-8 h-8 rounded-full object-cover mr-2 self-start flex-shrink-0 cursor-pointer hover:opacity-80 transition-opacity p-0 border-0 bg-transparent"
          type="button"
          title="双击查看大图"
        >
          <img
            src={contactAvatar}
            alt={contactName}
            className="w-8 h-8 rounded-full object-cover cursor-zoom-in"
          />
        </button>
      )}
      {msg.sender === 'ai' && isConsecutive && <div className="w-8 h-8 mr-2 flex-shrink-0" />}
      <div className={`max-w-[70%] ${msg.sender === 'user' ? 'items-end' : 'items-start'}`}>
        {msg.type === 'sticker' ? (
          <div
            className="px-2 py-2 flex items-center gap-1.5"
            style={{
              background: stickerUrl ? 'transparent' : '#FFFFFF',
              borderRadius: msg.sender === 'user' ? '18px 18px 4px 18px' : '18px 18px 18px 4px',
              boxShadow: stickerUrl ? 'none' : '0 1px 2px rgba(0,0,0,0.06)',
            }}
          >
            {stickerUrl ? (
              <img
                src={stickerUrl}
                alt={msg.assetLabel || '表情包'}
                className="max-w-[132px] max-h-[132px] rounded-lg object-contain"
                loading="lazy"
              />
            ) : (
              <span className="text-2xl leading-none">{msg.assetEmoji || '🎭'}</span>
            )}
          </div>
        ) : msg.type === 'text' ? (
          msg.payload?.style === 'long_essay' ? (
            <div
              className="px-5 py-4 text-sm leading-relaxed whitespace-pre-wrap relative overflow-hidden transition-all duration-300 hover:shadow-md"
              style={{
                background: 'linear-gradient(135deg, #FFFDFB 0%, #FFF3EA 100%)',
                color: '#4A2E1B',
                borderRadius: '20px 20px 20px 6px',
                boxShadow: '0 4px 12px rgba(214, 90, 49, 0.08), inset 0 1px 0 rgba(255,255,255,0.6)',
                border: '1px solid rgba(214, 90, 49, 0.15)',
                fontFamily: 'system-ui, -apple-system, sans-serif',
              }}
            >
              <div className="flex items-center gap-1 text-[10px] uppercase tracking-wider font-semibold text-[#D65A31]/80 mb-2 border-b border-[#D65A31]/10 pb-1.5 select-none">
                <span>✦</span>
                <span>心扉密语</span>
                {typeof msg.payload?.emotional_trigger === 'string' && msg.payload.emotional_trigger && (
                  <span className="text-[#8C6249]/70 font-normal"> · {msg.payload.emotional_trigger}</span>
                )}
                <span className="ml-auto text-xs">✉</span>
              </div>
              <div className="text-[13.5px] leading-loose text-[#3A2312] font-normal selection:bg-orange-200">
                {msg.content}
              </div>
            </div>
          ) : (
            <div
              className="px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap"
              style={{
                background: msg.sender === 'user' ? '#D65A31' : '#FFFFFF',
                color: msg.sender === 'user' ? '#fff' : 'var(--text-primary)',
                borderRadius: msg.sender === 'user' ? '18px 18px 4px 18px' : '18px 18px 18px 4px',
                boxShadow: '0 1px 2px rgba(0,0,0,0.06)',
              }}
            >
              {msg.content}
            </div>
          )
        ) : msg.type === 'red_packet' ? (
          <RedPacketBubble
            msg={msg}
            onClick={() => onRedPacketClick?.(msg)}
          />
        ) : (
          <div className="flex flex-col gap-2">
            {!!msg.content && (
              <div
                className="px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap"
                style={{
                  background: msg.sender === 'user' ? '#D65A31' : '#FFFFFF',
                  color: msg.sender === 'user' ? '#fff' : 'var(--text-primary)',
                  borderRadius: msg.sender === 'user' ? '18px 18px 4px 18px' : '18px 18px 18px 4px',
                  boxShadow: '0 1px 2px rgba(0,0,0,0.06)',
                }}
              >
                {msg.content}
              </div>
            )}
            <div className="flex gap-2 flex-wrap">
              {msg.images?.map((img, idx) => (
                <img
                  key={idx}
                  src={img}
                  alt="分享"
                  className="rounded-lg object-cover cursor-zoom-in"
                  style={{ width: 120, height: 90 }}
                  onClick={() => onImagePreview(msg.images || [], idx)}
                  onDoubleClick={() => onImagePreview(msg.images || [], idx)}
                  title="双击查看大图"
                />
              ))}
            </div>
          </div>
        )}
        {isLastOfGroup && (
          <div className="flex items-center gap-1.5 mt-1 px-1">
            <span className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{msg.time}</span>
            {msg.sender === 'user' && msg.deliveryStatus === 'sending' && (
              <span className="w-2.5 h-2.5 rounded-full border-2 border-t-transparent animate-spin" style={{ borderColor: 'var(--text-muted)', borderTopColor: 'transparent' }} />
            )}
            {msg.sender === 'user' && msg.deliveryStatus === 'failed' && (
              <span className="w-3 h-3 rounded-full flex items-center justify-center text-[8px] font-bold" style={{ background: '#EF4444', color: '#fff' }}>!</span>
            )}
            {msg.sender === 'user' && msg.deliveryStatus !== 'sending' && msg.deliveryStatus !== 'failed' && (
              <span className="text-[10px]" style={{ color: 'var(--text-muted)' }}>{msg.read ? '已读' : '已送达'}</span>
            )}
          </div>
        )}
      </div>
      {msg.sender === 'user' && !isConsecutive && (
        <div className="w-8 h-8 rounded-full object-cover ml-2 self-start flex-shrink-0 overflow-hidden">
          <img
            src={userAvatar}
            alt="我"
            className="w-8 h-8 rounded-full object-cover"
          />
        </div>
      )}
      {msg.sender === 'user' && isConsecutive && <div className="w-8 h-8 ml-2 flex-shrink-0" />}
    </div>
  );
}

export const MemoMessageBubble = memo(MessageBubble, (prev, next) => {
  return (
    prev.msg.id === next.msg.id &&
    prev.msg.content === next.msg.content &&
    prev.msg.deliveryStatus === next.msg.deliveryStatus &&
    prev.msg.type === next.msg.type &&
    prev.msg.time === next.msg.time &&
    prev.msg.read === next.msg.read &&
    prev.msg.payload === next.msg.payload &&
    prev.isConsecutive === next.isConsecutive &&
    prev.isLastOfGroup === next.isLastOfGroup &&
    prev.contactAvatar === next.contactAvatar &&
    prev.contactName === next.contactName &&
    prev.userAvatar === next.userAvatar &&
    prev.onRedPacketClick === next.onRedPacketClick
  );
});
