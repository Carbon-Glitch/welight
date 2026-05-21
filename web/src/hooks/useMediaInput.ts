import { useState, useRef, useCallback, useEffect } from 'react';
import type { PendingImageDraft } from '../components/chat/MessageBubble';

export function useMediaInput(contactId: string) {
  const [pendingImage, setPendingImage] = useState<PendingImageDraft | null>(null);
  const transientObjectUrlsRef = useRef<Set<string>>(new Set());

  const releaseObjectUrl = useCallback((url: string) => {
    if (!url) return;
    if (transientObjectUrlsRef.current.delete(url)) {
      URL.revokeObjectURL(url);
    }
  }, []);

  const releaseAllTransientUrls = useCallback(() => {
    for (const url of transientObjectUrlsRef.current) {
      URL.revokeObjectURL(url);
    }
    transientObjectUrlsRef.current.clear();
  }, []);

  const clearPendingImage = useCallback(() => {
    setPendingImage((current) => {
      if (current) {
        releaseObjectUrl(current.previewUrl);
      }
      return null;
    });
  }, [releaseObjectUrl]);

  const handleImageSelected = useCallback((file: File | null) => {
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      alert('只能发送图片文件');
      return;
    }
    if (file.size > 8 * 1024 * 1024) {
      alert('图片不能超过 8MB');
      return;
    }
    setPendingImage((current) => {
      if (current) {
        releaseObjectUrl(current.previewUrl);
      }
      const previewUrl = URL.createObjectURL(file);
      transientObjectUrlsRef.current.add(previewUrl);
      return {
        file,
        previewUrl,
        fileName: file.name,
      };
    });
  }, [releaseObjectUrl]);

  // Clean up on unmount
  useEffect(() => {
    return () => {
      releaseAllTransientUrls();
    };
  }, [releaseAllTransientUrls]);

  // Clear draft when contact changes
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    clearPendingImage();
  }, [clearPendingImage, contactId]);

  return {
    pendingImage,
    setPendingImage,
    handleImageSelected,
    clearPendingImage,
    releaseAllTransientUrls,
  };
}
