import { useRef, useState } from 'react';
import { ImagePlus, Loader2, X } from 'lucide-react';
import { createChannelPost } from '../lib/channelApi';
import { useAppContext } from '../lib/appContext';

const MAX_IMAGES = 9;

type PendingImage = {
  id: string;
  previewUrl: string;
  imageBase64: string;
  imageContentType: string;
};

interface MomentComposerProps {
  isOpen: boolean;
  onClose: () => void;
  onPublished?: () => void;
}

function readFileAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('读取图片失败'));
    reader.readAsDataURL(file);
  });
}

function splitDataUrl(dataUrl: string): { imageBase64: string; imageContentType: string } {
  const match = dataUrl.match(/^data:(image\/[a-zA-Z0-9.+-]+);base64,(.+)$/);
  if (!match) {
    throw new Error('图片格式无效');
  }
  return { imageContentType: match[1], imageBase64: match[2] };
}

export default function MomentComposer({ isOpen, onClose, onPublished }: MomentComposerProps) {
  const { pushToast } = useAppContext();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [content, setContent] = useState('');
  const [images, setImages] = useState<PendingImage[]>([]);
  const [publishing, setPublishing] = useState(false);

  if (!isOpen) return null;

  const reset = () => {
    setContent('');
    images.forEach((img) => URL.revokeObjectURL(img.previewUrl));
    setImages([]);
  };

  const handleClose = () => {
    if (publishing) return;
    reset();
    onClose();
  };

  const handlePickImages = async (files: FileList | null) => {
    if (!files?.length) return;
    const remaining = MAX_IMAGES - images.length;
    if (remaining <= 0) {
      pushToast({ title: '提示', message: `最多只能选 ${MAX_IMAGES} 张图片` });
      return;
    }
    if (files.length > remaining) {
      pushToast({ title: '提示', message: `最多只能选 ${MAX_IMAGES} 张图片，已保留前 ${remaining} 张` });
    }
    const selected = Array.from(files).slice(0, remaining);
    const next: PendingImage[] = [];
    for (const file of selected) {
      if (!file.type.startsWith('image/')) continue;
      const dataUrl = await readFileAsDataUrl(file);
      const { imageBase64, imageContentType } = splitDataUrl(dataUrl);
      next.push({
        id: `${Date.now()}_${Math.random()}`,
        previewUrl: URL.createObjectURL(file),
        imageBase64,
        imageContentType,
      });
    }
    setImages((prev) => [...prev, ...next]);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const removeImage = (id: string) => {
    setImages((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((item) => item.id !== id);
    });
  };

  const handlePublish = async () => {
    const text = content.trim();
    if (!text && images.length === 0) {
      pushToast({ title: '提示', message: '写点文字或选张图再发吧' });
      return;
    }
    setPublishing(true);
    try {
      await createChannelPost({
        content: text,
        images: images.map((item) => ({
          imageBase64: item.imageBase64,
          imageContentType: item.imageContentType,
        })),
      });
      pushToast({ title: '已发布', message: '朋友圈已发布' });
      reset();
      onPublished?.();
      onClose();
    } catch (error) {
      pushToast({
        title: '发布失败',
        message: error instanceof Error ? error.message : '请稍后再试',
      });
    } finally {
      setPublishing(false);
    }
  };

  return (
    <ComposerOverlay onClose={handleClose}>
      <div className="flex items-center justify-between mb-4">
        <button
          type="button"
          onClick={handleClose}
          className="text-sm px-2 py-1 rounded-lg"
          style={{ color: 'var(--text-secondary)' }}
          disabled={publishing}
        >
          取消
        </button>
        <h2 className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>
          发表朋友圈
        </h2>
        <button
          type="button"
          onClick={() => void handlePublish()}
          disabled={publishing}
          className="text-sm px-3 py-1 rounded-lg font-medium flex items-center gap-1"
          style={{ background: '#D65A31', color: '#fff', opacity: publishing ? 0.7 : 1 }}
        >
          {publishing ? <Loader2 size={14} className="animate-spin" /> : null}
          发表
        </button>
      </div>

      <textarea
        value={content}
        onChange={(e) => setContent(e.target.value)}
        placeholder="这一刻的想法…"
        rows={5}
        maxLength={2000}
        className="w-full resize-none rounded-xl px-3 py-3 text-sm outline-none mb-4"
        style={{
          background: 'rgba(255,255,255,0.85)',
          border: '1px solid rgba(0,0,0,0.06)',
          color: 'var(--text-primary)',
        }}
      />

      {images.length > 0 ? (
        <div className="grid grid-cols-3 gap-2">
          {images.map((item) => (
            <div key={item.id} className="relative aspect-square rounded-lg overflow-hidden bg-black/5">
              <img src={item.previewUrl} alt="" className="w-full h-full object-cover" />
              <button
                type="button"
                onClick={() => removeImage(item.id)}
                className="absolute top-1 right-1 w-6 h-6 rounded-full flex items-center justify-center"
                style={{ background: 'rgba(0,0,0,0.55)', color: '#fff' }}
              >
                <X size={14} />
              </button>
            </div>
          ))}
        </div>
      ) : null}

      <button
        type="button"
        onClick={() => fileInputRef.current?.click()}
        disabled={images.length >= MAX_IMAGES || publishing}
        className="mt-4 flex items-center gap-2 text-sm px-3 py-2 rounded-lg"
        style={{ background: 'rgba(0,0,0,0.04)', color: 'var(--text-secondary)' }}
      >
        <ImagePlus size={16} />
        添加图片（{images.length}/{MAX_IMAGES}）
      </button>
      <input
        ref={fileInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/gif"
        multiple
        className="hidden"
        onChange={(e) => void handlePickImages(e.target.files)}
      />
    </ComposerOverlay>
  );
}

function ComposerOverlay({ children, onClose }: { children: React.ReactNode; onClose: () => void }) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4"
      style={{ background: 'rgba(0,0,0,0.45)' }}
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-2xl p-5 shadow-xl"
        style={{ background: 'var(--bg-chat)' }}
        onClick={(e) => e.stopPropagation()}
      >
        {children}
      </div>
    </div>
  );
}
