import { useState } from 'react';
import { Heart, MessageCircle, MapPinned } from 'lucide-react';
import type { ChannelPost } from '../lib/types';
import { AVATAR_FALLBACK, getAvatarUrl } from '../lib/momentDisplay';

export function MomentImageGrid({ images, onImagePreview }: { images: string[]; onImagePreview: (index: number) => void }) {
  const count = images.length;
  if (count === 0) return null;

  const gridClass = (() => {
    if (count === 1) return '';
    if (count === 2) return 'grid grid-cols-2 gap-1';
    if (count === 3) return 'grid grid-cols-3 gap-1';
    if (count === 4) return 'grid grid-cols-2 gap-1';
    return 'grid grid-cols-3 gap-1';
  })();

  if (count === 1) {
    return (
      <div className="mt-2" style={{ width: '70%', maxWidth: 280 }}>
        <img
          src={images[0]}
          alt=""
          className="w-full h-auto rounded-lg object-cover cursor-zoom-in"
          style={{ maxHeight: 360 }}
          onClick={() => onImagePreview(0)}
          onDoubleClick={() => onImagePreview(0)}
          loading="lazy"
          title="双击查看大图"
        />
      </div>
    );
  }

  const itemHeight = count <= 4 ? 140 : 110;

  return (
    <div className={`mt-2 ${gridClass}`} style={{ maxWidth: count <= 2 ? 320 : 360 }}>
      {images.map((url, idx) => (
        <div
          key={idx}
          className="relative overflow-hidden rounded-lg cursor-pointer bg-gray-100"
          style={{ height: itemHeight }}
          onClick={() => onImagePreview(idx)}
          onDoubleClick={() => onImagePreview(idx)}
          title="双击查看大图"
        >
          <img
            src={url}
            alt=""
            className="w-full h-full object-cover cursor-zoom-in"
            loading="lazy"
          />
        </div>
      ))}
    </div>
  );
}

export function MomentCard({
  post,
  onReact,
  onGreet,
  onComment,
  onChatFromPost,
  onImagePreview,
}: {
  post: ChannelPost;
  onReact: (postId: string, emoji: string) => void;
  onGreet: (postId: string) => void;
  onComment: (postId: string, content: string) => void;
  onChatFromPost?: (postId: string, npcId: string) => void;
  onImagePreview: (images: string[], index: number) => void;
}) {
  const images = post.imageUrls?.length ? post.imageUrls : (post.imageUrl ? [post.imageUrl] : []);
  const totalReactions = post.reactions.reduce((sum, r) => sum + r.count, 0);
  const commentCount = post.comments?.length ?? 0;
  const [showCommentInput, setShowCommentInput] = useState(false);
  const [commentText, setCommentText] = useState('');

  const submitComment = () => {
    const text = commentText.trim();
    if (!text) return;
    onComment(post.id, text);
    setCommentText('');
    setShowCommentInput(false);
  };

  return (
    <div
      className="rounded-xl p-4 transition-all duration-300"
      style={{ background: 'rgba(255,255,255,0.75)', border: '1px solid rgba(0,0,0,0.04)' }}
    >
      {/* Header: avatar + name + time */}
      <div className="flex items-start gap-3">
        <img
          src={getAvatarUrl(post)}
          alt={post.author}
          className="w-10 h-10 rounded-lg object-cover flex-shrink-0 cursor-zoom-in"
          style={{ border: '1px solid rgba(0,0,0,0.06)' }}
          onDoubleClick={(event) => {
            event.stopPropagation();
            onImagePreview([getAvatarUrl(post)], 0);
          }}
          title="双击查看大图"
        />
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>{post.author}</h3>
            <span className="text-xs flex-shrink-0" style={{ color: 'var(--text-muted)' }}>{post.time}</span>
          </div>

          {/* Content */}
          <p className="text-sm leading-relaxed mt-1 whitespace-pre-wrap" style={{ color: 'var(--text-primary)' }}>
            {post.content}
          </p>

          {/* Image grid */}
          <MomentImageGrid images={images} onImagePreview={(idx) => onImagePreview(images, idx)} />

          {/* Location hint */}
          {post.locationHint ? (
            <div className="flex items-center gap-1 mt-2">
              <MapPinned size={12} style={{ color: 'var(--text-muted)' }} />
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>{post.locationHint}</span>
            </div>
          ) : null}

          {/* Action bar */}
          <div className="flex items-center justify-between mt-3 pt-3" style={{ borderTop: '1px solid rgba(0,0,0,0.04)' }}>
            <div className="flex items-center gap-4">
              <button
                onClick={() => onReact(post.id, '❤️')}
                className="flex items-center gap-1 text-xs hover:opacity-70 transition-opacity"
                style={{ color: 'var(--text-muted)' }}
              >
                <Heart size={14} />
                <span>{totalReactions}</span>
              </button>
              <button
                onClick={() => setShowCommentInput((s) => !s)}
                className="flex items-center gap-1 text-xs hover:opacity-70 transition-opacity"
                style={{ color: 'var(--text-muted)' }}
              >
                <MessageCircle size={14} />
                <span>{commentCount}</span>
              </button>
            </div>

            <div className="flex items-center gap-2 flex-wrap justify-end">
              {onChatFromPost ? (
                <button
                  type="button"
                  onClick={() => onChatFromPost(post.id, post.isUserPost ? '' : (post.unlockNpcId || post.authorNpcId || ''))}
                  className="text-xs px-3 py-1.5 rounded-full font-medium"
                  style={{ background: 'rgba(214,90,49,0.12)', color: '#D65A31', border: '1px solid rgba(214,90,49,0.25)' }}
                >
                  聊这条
                </button>
              ) : null}
              {!post.isUserPost && !post.isContactUnlocked && post.unlockNpcId ? (
                <button
                  onClick={() => onGreet(post.id)}
                  className="text-xs px-3 py-1.5 rounded-full font-medium"
                  style={{ background: '#D65A31', color: '#fff' }}
                >
                  {post.greetLabel}
                </button>
              ) : !post.isUserPost ? (
                <span className="text-xs italic" style={{ color: 'var(--text-muted)' }}>{post.teaser}</span>
              ) : null}
            </div>
          </div>

          {/* Reactions display */}
          {post.reactions.length > 0 && (
            <div className="flex items-center gap-2 mt-2 flex-wrap">
              {post.reactions.map((r) => (
                <span
                  key={r.emoji}
                  className="text-xs px-2 py-0.5 rounded-full flex items-center gap-1"
                  style={{ background: 'rgba(214,90,49,0.08)', color: '#D65A31' }}
                >
                  {r.emoji} {r.count}
                </span>
              ))}
            </div>
          )}

          {/* Comments section */}
          {(commentCount > 0 || showCommentInput) && (
            <div className="mt-3 rounded-lg p-3" style={{ background: 'rgba(0,0,0,0.02)' }}>
              {/* Comment list */}
              {post.comments && post.comments.length > 0 && (
                <div className="flex flex-col gap-2 mb-2">
                  {post.comments.map((comment) => (
                    <div key={comment.id} className="flex items-start gap-2">
                      <img
                        src={comment.avatarUrl || AVATAR_FALLBACK[comment.authorNpcId] || '/images/avatar-me.jpg'}
                        alt={comment.author}
                        className="w-6 h-6 rounded-full object-cover flex-shrink-0 mt-0.5 cursor-zoom-in"
                        onDoubleClick={(event) => {
                          event.stopPropagation();
                          onImagePreview([comment.avatarUrl || AVATAR_FALLBACK[comment.authorNpcId] || '/images/avatar-me.jpg'], 0);
                        }}
                        title="双击查看大图"
                      />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-baseline gap-1.5 flex-wrap">
                          <span className="text-xs font-medium" style={{ color: '#D65A31' }}>{comment.author}</span>
                          {comment.isReply && comment.replyToAuthor && (
                            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>回复 {comment.replyToAuthor}：</span>
                          )}
                        </div>
                        <p className="text-xs leading-relaxed mt-0.5" style={{ color: 'var(--text-primary)' }}>{comment.content}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Comment input */}
              {showCommentInput && (
                <div className="flex items-center gap-2 mt-2 pt-2" style={{ borderTop: commentCount > 0 ? '1px solid rgba(0,0,0,0.04)' : 'none' }}>
                  <input
                    type="text"
                    value={commentText}
                    onChange={(e) => setCommentText(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') submitComment(); }}
                    placeholder="写下你的评论..."
                    className="flex-1 text-xs px-3 py-2 rounded-full outline-none"
                    style={{ background: 'rgba(0,0,0,0.04)', color: 'var(--text-primary)' }}
                    autoFocus
                  />
                  <button
                    onClick={submitComment}
                    disabled={!commentText.trim()}
                    className="text-xs px-3 py-2 rounded-full font-medium disabled:opacity-40"
                    style={{ background: '#D65A31', color: '#fff' }}
                  >
                    发送
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
