import { useEffect } from 'react';
import { Copy, Reply, RotateCcw } from 'lucide-react';
import type { UiMessage } from './MessageBubble';

export interface ContextMenuState {
  x: number;
  y: number;
  msg: UiMessage;
}

interface ContextMenuProps {
  menu: ContextMenuState | null;
  onClose: () => void;
  onReply: (msg: UiMessage) => void;
  onRetract: (msgId: string) => void;
}

export default function ContextMenu({ menu, onClose, onReply, onRetract }: ContextMenuProps) {
  useEffect(() => {
    if (menu) {
      const handler = () => onClose();
      window.addEventListener('click', handler);
      return () => window.removeEventListener('click', handler);
    }
  }, [menu, onClose]);

  if (!menu) return null;

  return (
    <div
      className="fixed z-50 rounded-lg py-1 shadow-xl"
      style={{
        left: menu.x,
        top: menu.y,
        background: '#FFFFFF',
        boxShadow: '0 4px 20px rgba(0,0,0,0.12)',
        minWidth: 120,
      }}
    >
      <button
        onClick={() => {
          navigator.clipboard.writeText(menu.msg.content);
          onClose();
        }}
        className="w-full text-left px-3 py-2 text-xs flex items-center gap-2 hover:bg-black/5 transition-colors"
        style={{ color: 'var(--text-primary)' }}
      >
        <Copy size={12} /> 复制
      </button>
      <button
        onClick={() => {
          onReply(menu.msg);
          onClose();
        }}
        className="w-full text-left px-3 py-2 text-xs flex items-center gap-2 hover:bg-black/5 transition-colors"
        style={{ color: 'var(--text-primary)' }}
      >
        <Reply size={12} /> 回复
      </button>
      {menu.msg.sender === 'user' && (
        <button
          onClick={() => {
            onRetract(menu.msg.id);
            onClose();
          }}
          className="w-full text-left px-3 py-2 text-xs flex items-center gap-2 hover:bg-black/5 transition-colors"
          style={{ color: '#EF4444' }}
        >
          <RotateCcw size={12} /> 撤回
        </button>
      )}
    </div>
  );
}
