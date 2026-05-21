import { useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, X } from 'lucide-react';

interface ImagePreviewLightboxProps {
  images: string[];
  startIndex?: number;
  onClose: () => void;
}

export default function ImagePreviewLightbox({
  images,
  startIndex = 0,
  onClose,
}: ImagePreviewLightboxProps) {
  const safeImages = useMemo(() => images.filter(Boolean), [images]);
  const initialIndex = Math.min(Math.max(startIndex, 0), Math.max(safeImages.length - 1, 0));
  const [current, setCurrent] = useState(initialIndex);
  const safeCurrent = Math.min(current, Math.max(safeImages.length - 1, 0));

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
      if (event.key === 'ArrowLeft') {
        setCurrent((value) => Math.max(0, value - 1));
      }
      if (event.key === 'ArrowRight') {
        setCurrent((value) => Math.min(safeImages.length - 1, value + 1));
      }
    };

    document.addEventListener('keydown', handleKey);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener('keydown', handleKey);
    };
  }, [onClose, safeImages.length]);

  if (safeImages.length === 0) return null;

  return (
    <div
      className="fixed inset-0 z-[260] flex items-center justify-center"
      style={{ background: 'rgba(7, 10, 14, 0.94)' }}
      onClick={onClose}
    >
      <button
        type="button"
        className="absolute top-4 right-4 w-11 h-11 rounded-full flex items-center justify-center transition-colors hover:bg-white/20"
        style={{ background: 'rgba(255,255,255,0.12)' }}
        onClick={onClose}
        aria-label="关闭大图预览"
      >
        <X size={20} color="#fff" />
      </button>

      {safeImages.length > 1 && (
        <>
          <button
            type="button"
            className="absolute left-4 top-1/2 -translate-y-1/2 w-11 h-11 rounded-full flex items-center justify-center transition-colors hover:bg-white/20"
            style={{ background: 'rgba(255,255,255,0.12)' }}
            onClick={(event) => {
              event.stopPropagation();
              setCurrent((value) => Math.max(0, value - 1));
            }}
            aria-label="查看上一张图片"
          >
            <ChevronLeft size={20} color="#fff" />
          </button>
          <button
            type="button"
            className="absolute right-4 top-1/2 -translate-y-1/2 w-11 h-11 rounded-full flex items-center justify-center transition-colors hover:bg-white/20"
            style={{ background: 'rgba(255,255,255,0.12)' }}
            onClick={(event) => {
              event.stopPropagation();
              setCurrent((value) => Math.min(safeImages.length - 1, value + 1));
            }}
            aria-label="查看下一张图片"
          >
            <ChevronRight size={20} color="#fff" />
          </button>
        </>
      )}

      <div
        className="flex flex-col items-center gap-4 px-4"
        onClick={(event) => event.stopPropagation()}
      >
        <img
          src={safeImages[safeCurrent]}
          alt="预览大图"
          className="max-w-[92vw] max-h-[82vh] object-contain rounded-2xl"
          draggable={false}
        />
        <div
          className="px-3 py-1.5 rounded-full text-xs tracking-[0.18em] uppercase"
          style={{ background: 'rgba(255,255,255,0.1)', color: 'rgba(255,255,255,0.76)' }}
        >
          {safeImages.length > 1 ? `${safeCurrent + 1} / ${safeImages.length}` : 'Image Preview'}
        </div>
      </div>
    </div>
  );
}
