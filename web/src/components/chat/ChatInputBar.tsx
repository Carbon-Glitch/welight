import { useState, useRef, useEffect, useCallback } from 'react';
import { Smile, Image, Camera, Mic, Heart, X } from 'lucide-react';
import type { UiMessage, PendingImageDraft } from './MessageBubble';

const EMOJIS = ['😀','😂','🥰','😘','😊','🙄','😏','😭','😡','❤️','💔','🎉','🔥','👍','👎','🤝','🌹','🍵','🌙','✨','🐶','🐱','🌊','☕'];

interface ChatInputBarProps {
  contactName: string;
  responseHint: string;
  pendingImage: PendingImageDraft | null;
  replyTo: UiMessage | null;
  onSend: (text: string, fullText: string) => void;
  onImageSelected: (file: File | null) => void;
  onClearPendingImage: () => void;
  onOpenRedPacket: () => void;
  onCancelReply: () => void;
  onImagePreview: (images: string[], index: number) => void;
  /** Expose the textarea ref so parent can call .focus() */
  textareaRef?: React.RefObject<HTMLTextAreaElement | null>;
}

export default function ChatInputBar({
  contactName,
  responseHint,
  pendingImage,
  replyTo,
  onSend,
  onImageSelected,
  onClearPendingImage,
  onOpenRedPacket,
  onCancelReply,
  onImagePreview,
  textareaRef: externalTextareaRef,
}: ChatInputBarProps) {
  const [inputText, setInputText] = useState('');
  const [showEmojiPanel, setShowEmojiPanel] = useState(false);
  const internalTextareaRef = useRef<HTMLTextAreaElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);

  // Merge internal and external ref
  const textareaRef = externalTextareaRef || internalTextareaRef;

  const insertEmoji = (emoji: string) => {
    setInputText((prev) => prev + emoji);
    textareaRef.current?.focus();
  };

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`;
  }, [inputText, textareaRef]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleImageInputChange = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    onImageSelected(e.target.files?.[0] ?? null);
    e.target.value = '';
  }, [onImageSelected]);

  const handleSend = () => {
    const text = inputText.trim();
    if (!text && !pendingImage) return;
    const replyPrefix = replyTo ? `[回复 ${replyTo.sender === 'user' ? '自己' : contactName}：${replyTo.content}]\n` : '';
    const fullText = text ? replyPrefix + text : '';
    onSend(text, fullText);
    setInputText('');
    setShowEmojiPanel(false);
  };

  return (
    <>
      {/* Reply banner */}
      {replyTo && (
        <div className="px-5 pt-2 flex items-center gap-2" style={{ background: 'var(--bg-chat)' }}>
          <div className="flex-1 text-xs truncate px-2 py-1 rounded" style={{ background: 'rgba(0,0,0,0.03)', color: 'var(--text-secondary)' }}>
            回复 {replyTo.sender === 'user' ? '自己' : contactName}：{replyTo.content}
          </div>
          <button onClick={onCancelReply} className="text-xs" style={{ color: 'var(--text-muted)' }}>取消</button>
        </div>
      )}

      {/* Input area */}
      <div
        className="px-5 py-3 shrink-0 relative"
        style={{ borderTop: '1px solid var(--border-light)' }}
      >
        <div className="flex items-center gap-2 mb-2">
          <button
            onClick={() => setShowEmojiPanel((v) => !v)}
            className={`w-8 h-8 rounded-lg flex items-center justify-center transition-colors ${showEmojiPanel ? 'bg-black/10' : 'hover:bg-black/5'}`}
          >
            <Smile size={19} style={{ color: showEmojiPanel ? '#D65A31' : 'var(--text-secondary)' }} />
          </button>
          <button
            onClick={() => imageInputRef.current?.click()}
            className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors"
            title="发送图片"
            type="button"
          >
            <Image size={19} style={{ color: pendingImage ? '#D65A31' : 'var(--text-secondary)' }} />
          </button>
          <button
            onClick={() => cameraInputRef.current?.click()}
            className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors"
            title="拍照发送"
            type="button"
          >
            <Camera size={19} style={{ color: 'var(--text-secondary)' }} />
          </button>
          <button className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors">
            <Mic size={19} style={{ color: 'var(--text-secondary)' }} />
          </button>
          <button
            onClick={onOpenRedPacket}
            className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors"
            title="发红包"
          >
            <span className="text-lg leading-none">🧧</span>
          </button>
          <button className="w-8 h-8 rounded-lg flex items-center justify-center hover:bg-black/5 transition-colors">
            <Heart size={19} style={{ color: 'var(--text-secondary)' }} />
          </button>
        </div>

        {/* Emoji panel */}
        {showEmojiPanel && (
          <div
            className="absolute left-5 bottom-[88px] rounded-xl p-3 grid grid-cols-6 gap-2 z-20"
            style={{ background: '#FFFFFF', boxShadow: '0 4px 20px rgba(0,0,0,0.1)', width: 240 }}
          >
            {EMOJIS.map((emoji) => (
              <button
                key={emoji}
                onClick={() => insertEmoji(emoji)}
                className="text-xl hover:bg-black/5 rounded-lg transition-colors py-1"
              >
                {emoji}
              </button>
            ))}
          </div>
        )}

        <input
          ref={imageInputRef}
          type="file"
          accept="image/*"
          className="hidden"
          onChange={handleImageInputChange}
        />
        <input
          ref={cameraInputRef}
          type="file"
          accept="image/*"
          capture="environment"
          className="hidden"
          onChange={handleImageInputChange}
        />

        {pendingImage && (
          <div
            className="mb-3 p-2 rounded-2xl flex items-center gap-3"
            style={{ background: 'rgba(0,0,0,0.03)', border: '1px solid var(--border-light)' }}
          >
            <img
              src={pendingImage.previewUrl}
              alt="待发送图片"
              className="w-16 h-16 rounded-xl object-cover cursor-zoom-in"
              onClick={() => onImagePreview([pendingImage.previewUrl], 0)}
            />
            <div className="flex-1 min-w-0">
              <div className="text-xs font-medium truncate" style={{ color: 'var(--text-primary)' }}>
                {pendingImage.fileName}
              </div>
              <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                图片会和当前输入框里的文字一起发送给对方
              </div>
            </div>
            <button
              onClick={onClearPendingImage}
              className="w-7 h-7 rounded-full flex items-center justify-center hover:bg-black/5 transition-colors"
              type="button"
              title="取消图片"
            >
              <X size={14} style={{ color: 'var(--text-secondary)' }} />
            </button>
          </div>
        )}

        <div className="flex items-end gap-2">
          <textarea
            ref={textareaRef}
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={responseHint || '写下想对他说的话...'}
            rows={1}
            className="flex-1 bg-transparent text-sm outline-none resize-none py-2.5 px-3 rounded-xl"
            style={{
              color: 'var(--text-primary)',
              background: '#FFFFFF',
              border: '1px solid var(--border-light)',
              minHeight: 40,
              maxHeight: 120,
            }}
          />
          <button
            onClick={handleSend}
            disabled={!inputText.trim() && !pendingImage}
            className="px-5 py-2 rounded-full text-sm font-medium transition-all duration-300 hover:opacity-90 disabled:opacity-40 disabled:cursor-not-allowed"
            style={{ background: '#D65A31', color: '#fff' }}
          >
            发送
          </button>
        </div>
      </div>
    </>
  );
}
