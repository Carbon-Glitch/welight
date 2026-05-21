import { Search, Phone, Video, MoreHorizontal, Code } from 'lucide-react';
import type { UiContact } from '../../hooks/useContacts';

interface ChatHeaderProps {
  contact: UiContact;
  isTyping: boolean;
  onAvatarClick: () => void;
  onAvatarDoubleClick: () => void;
  onDevPreviewOpen: () => void;
}

export default function ChatHeader({
  contact,
  isTyping,
  onAvatarClick,
  onAvatarDoubleClick,
  onDevPreviewOpen,
}: ChatHeaderProps) {
  return (
    <div
      className="flex items-center justify-between px-5 py-3 shrink-0"
      style={{ borderBottom: '1px solid var(--border-light)' }}
    >
      <div className="flex items-center gap-3">
        <button
          onClick={onAvatarClick}
          onDoubleClick={onAvatarDoubleClick}
          className="relative cursor-pointer hover:opacity-80 transition-opacity"
          type="button"
          title="双击查看大图"
        >
          <img
            src={contact.avatar}
            alt={contact.name}
            className="w-9 h-9 rounded-full object-cover cursor-zoom-in"
          />
          {contact.status !== 'offline' && (
            <span
              className="absolute bottom-0 right-0 w-2.5 h-2.5 rounded-full border-2"
              style={{ background: contact.status === 'online' ? '#52C41A' : '#D65A31', borderColor: 'var(--bg-chat)' }}
            />
          )}
        </button>
        <div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>
              {isTyping ? '对方正在输入...' : contact.name}
            </span>
            <span
              className="text-xs px-1.5 py-0.5 rounded"
              style={{
                color: '#D65A31',
                border: '1px solid #D65A31',
                fontSize: 10,
              }}
            >
              特别关注
            </span>
          </div>
          <span className="text-xs" style={{ color: 'var(--text-secondary)' }}>
            {contact.statusLabel} · {contact.tag}
          </span>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <button className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors">
          <Search size={17} style={{ color: 'var(--text-secondary)' }} />
        </button>
        <button className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors">
          <Phone size={17} style={{ color: 'var(--text-secondary)' }} />
        </button>
        <button className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors">
          <Video size={17} style={{ color: 'var(--text-secondary)' }} />
        </button>
        <button
          className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors"
          title="开发者预览"
          onClick={onDevPreviewOpen}
        >
          <Code size={17} style={{ color: 'var(--text-secondary)' }} />
        </button>
        <button className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors">
          <MoreHorizontal size={17} style={{ color: 'var(--text-secondary)' }} />
        </button>
      </div>
    </div>
  );
}
