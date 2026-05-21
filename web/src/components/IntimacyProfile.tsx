import type { ReactNode } from 'react';
import { useEffect, useRef, useState } from 'react';
import { X, Barcode, Camera, ChevronRight } from 'lucide-react';
import gsap from 'gsap';

import { useNpcArchive } from '../hooks/useNpcArchive';
import type { UiContact } from '../hooks/useContacts';
import { useAppContext } from '../lib/appContext';
import { fetchNpcChannelPosts } from '../lib/channelApi';

interface IntimacyProfileProps {
  isOpen: boolean;
  onClose: () => void;
  contact: UiContact | null;
}

function SectionTitle({ children }: { children: string }) {
  return (
    <h3 className="text-sm font-semibold mb-3" style={{ color: 'var(--text-primary)' }}>
      {children}
    </h3>
  );
}

function Chip({ children, accent = false }: { children: ReactNode; accent?: boolean }) {
  return (
    <span
      className="text-xs px-3 py-1.5 rounded-full"
      style={{
        background: accent ? 'rgba(214, 90, 49, 0.08)' : 'rgba(255,255,255,0.8)',
        color: accent ? '#D65A31' : 'var(--text-secondary)',
        border: accent ? '1px solid rgba(214, 90, 49, 0.15)' : '1px solid rgba(0,0,0,0.06)',
      }}
    >
      {children}
    </span>
  );
}

export default function IntimacyProfile({ isOpen, onClose, contact }: IntimacyProfileProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  const { archive, loading } = useNpcArchive(contact?.id);
  const { openImagePreview, openNpcMoments } = useAppContext();
  const [postCount, setPostCount] = useState<{ npcId: string; count: number } | null>(null);
  const memoryEntries = archive?.memory.memoryEntries || [];

  useEffect(() => {
    if (!isOpen || !contact) return;
    let cancelled = false;
    fetchNpcChannelPosts(contact.id)
      .then((posts) => {
        if (!cancelled) setPostCount({ npcId: contact.id, count: posts.length });
      })
      .catch(() => {
        if (!cancelled) setPostCount({ npcId: contact.id, count: 0 });
      });
    return () => { cancelled = true; };
  }, [isOpen, contact]);

  useEffect(() => {
    if (!panelRef.current) return;
    if (isOpen) {
      gsap.to(panelRef.current, {
        x: 0,
        duration: 0.4,
        ease: 'cubic-bezier(0.16, 1, 0.3, 1)',
      });
    } else {
      gsap.to(panelRef.current, {
        x: '100%',
        duration: 0.4,
        ease: 'cubic-bezier(0.16, 1, 0.3, 1)',
      });
    }
  }, [isOpen]);

  if (!contact) return null;

  return (
    <>
      {isOpen && (
        <div
          className="fixed inset-0 z-30"
          style={{ background: 'rgba(0,0,0,0.15)' }}
          onClick={onClose}
        />
      )}

      <div
        ref={panelRef}
        className="fixed top-0 right-0 h-full z-40 overflow-y-auto scrollbar-thin"
        style={{
          width: 360,
          transform: 'translateX(100%)',
          background: '#EDE7DD',
          borderLeft: '1px solid rgba(0,0,0,0.06)',
        }}
      >
        <button
          onClick={onClose}
          className="absolute top-3 right-3 w-7 h-7 rounded-full flex items-center justify-center transition-colors z-10"
          style={{ background: 'rgba(0,0,0,0.06)' }}
        >
          <X size={14} style={{ color: 'var(--text-secondary)' }} />
        </button>

        <div className="p-5 pt-10">
          <div className="mb-5 relative">
            <div
              className="absolute -top-2 -left-2 w-16 h-8 rounded-sm"
              style={{
                background: 'linear-gradient(135deg, #2D3142 0%, #D65A31 100%)',
                opacity: 0.85,
                transform: 'rotate(-2deg)',
              }}
            />
            <h2
              className="text-2xl font-bold relative"
              style={{
                color: '#2D3142',
                fontFamily: "'PingFang SC', 'Noto Sans SC', serif",
                letterSpacing: '0.05em',
              }}
            >
              关系档案
            </h2>
            <p
              className="text-xs mt-1 italic"
              style={{ color: 'var(--text-muted)', fontFamily: "'DM Sans', sans-serif" }}
            >
              Character Archive
            </p>
          </div>

          <div
            className="rounded-xl p-4 mb-4"
            style={{
              background: 'rgba(255,255,255,0.65)',
              border: '1px solid rgba(0,0,0,0.04)',
            }}
          >
            <div className="flex items-center gap-3 mb-3">
              <img
                src={contact.avatar}
                alt={contact.name}
                className="w-14 h-14 rounded-full object-cover cursor-zoom-in"
                onDoubleClick={() => openImagePreview([contact.avatar], 0)}
                title="双击查看大图"
              />
              <div>
                <h3 className="text-base font-semibold" style={{ color: 'var(--text-primary)' }}>{contact.name}</h3>
                <p className="text-xs mt-1" style={{ color: 'var(--text-secondary)' }}>
                  {archive?.profile.tagline || contact.bio}
                </p>
                <p className="text-xs mt-1" style={{ color: 'var(--text-muted)' }}>
                  {contact.statusLabel} · {archive?.profile.city || '未公开'}
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {(archive?.profile.displayTags || [contact.tag]).slice(0, 6).map((tag) => (
                <Chip key={tag} accent>{tag}</Chip>
              ))}
            </div>

            {/* 朋友圈入口 */}
            <button
              onClick={() => {
                openNpcMoments(contact.id);
                onClose();
              }}
              className="w-full flex items-center justify-between mt-3 px-3 py-2.5 rounded-lg transition-colors hover:bg-black/5"
              style={{ background: 'rgba(0,0,0,0.02)' }}
            >
              <div className="flex items-center gap-2">
                <Camera size={16} style={{ color: 'var(--text-secondary)' }} />
                <span className="text-sm" style={{ color: 'var(--text-primary)' }}>朋友圈</span>
              </div>
              <div className="flex items-center gap-1">
                {postCount?.npcId === contact.id && postCount.count > 0 && (
                  <span className="text-xs" style={{ color: 'var(--text-muted)' }}>{postCount.count} 条动态</span>
                )}
                <ChevronRight size={14} style={{ color: 'var(--text-muted)' }} />
              </div>
            </button>
          </div>

          {loading ? (
            <div className="py-12 text-center text-sm" style={{ color: 'var(--text-muted)' }}>
              正在整理 TA 的记忆...
            </div>
          ) : (
            <>
              <div
                className="rounded-xl p-4 mb-4"
                style={{
                  background: 'rgba(255,255,255,0.65)',
                  border: '1px solid rgba(0,0,0,0.04)',
                }}
              >
                <SectionTitle>人物外壳</SectionTitle>
                <p className="text-sm leading-6 mb-3" style={{ color: 'var(--text-primary)' }}>
                  {archive?.profile.publicIdentity || contact.bio}
                </p>
                <p className="text-xs leading-6" style={{ color: 'var(--text-secondary)' }}>
                  {archive?.profile.socialPresence || '她还没有完全把自己公开给你看。'}
                </p>
              </div>

              <div
                className="rounded-xl p-4 mb-4"
                style={{
                  background: 'rgba(255,255,255,0.65)',
                  border: '1px solid rgba(0,0,0,0.04)',
                }}
              >
                <SectionTitle>TA 眼中的你</SectionTitle>
                <p className="text-sm leading-6" style={{ color: 'var(--text-secondary)' }}>
                  {archive?.memory.taPerception || '她还在继续观察你。'}
                </p>
              </div>

              <div
                className="rounded-xl p-4 mb-4"
                style={{
                  background: 'rgba(255,255,255,0.65)',
                  border: '1px solid rgba(0,0,0,0.04)',
                }}
              >
                <SectionTitle>TA 的记忆</SectionTitle>
                <div className="space-y-2">
                  {memoryEntries.length ? (
                    memoryEntries.slice(0, 5).map((item) => (
                      <div key={item} className="px-3 py-2 rounded-lg" style={{ background: 'rgba(0,0,0,0.02)' }}>
                        <span className="text-sm" style={{ color: 'var(--text-primary)' }}>{item}</span>
                      </div>
                    ))
                  ) : (
                    <p className="text-sm leading-6" style={{ color: 'var(--text-secondary)' }}>
                      还没有形成清晰记忆。
                    </p>
                  )}
                </div>
              </div>

              {!!archive?.visibleSignals.length && (
                <div
                  className="rounded-xl p-4 mb-4"
                  style={{
                    background: 'rgba(255,255,255,0.65)',
                    border: '1px solid rgba(0,0,0,0.04)',
                  }}
                >
                  <SectionTitle>最近露出的线索</SectionTitle>
                  <div className="space-y-3">
                    {archive.visibleSignals.slice(0, 3).map((signal) => (
                      <div key={signal.id}>
                        <p className="text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                          {signal.source} · {signal.timeLabel}
                        </p>
                        <p className="text-sm leading-6" style={{ color: 'var(--text-primary)' }}>
                          {signal.summary}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {!!archive?.knownPeople.length && (
                <div
                  className="rounded-xl p-4 mb-4"
                  style={{
                    background: 'rgba(255,255,255,0.65)',
                    border: '1px solid rgba(0,0,0,0.04)',
                  }}
                >
                  <SectionTitle>她认识的人</SectionTitle>
                  <div className="space-y-3">
                    {archive.knownPeople.slice(0, 3).map((person) => (
                      <div key={person.npcId} className="px-3 py-2 rounded-lg" style={{ background: 'rgba(0,0,0,0.02)' }}>
                        <p className="text-sm" style={{ color: 'var(--text-primary)' }}>
                          {person.name} · {person.relationshipType || '认识的人'}
                        </p>
                        <p className="text-xs mt-1" style={{ color: 'var(--text-secondary)' }}>
                          {person.publicSummary || person.privateBias}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {!!archive?.secretState.activeHints.length && (
                <div
                  className="rounded-xl p-4 mb-4"
                  style={{
                    background: 'rgba(255,255,255,0.65)',
                    border: '1px solid rgba(0,0,0,0.04)',
                  }}
                >
                  <SectionTitle>未说透的部分</SectionTitle>
                  <div className="space-y-2">
                    {archive.secretState.activeHints.slice(0, 2).map((item) => (
                      <div key={item} className="px-3 py-2 rounded-lg" style={{ background: 'rgba(214, 90, 49, 0.06)' }}>
                        <span className="text-sm" style={{ color: '#D65A31' }}>{item}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {!!archive?.profile.plotlineRecommendations.length && (
                <div
                  className="rounded-xl p-4 mb-4"
                  style={{
                    background: 'rgba(255,255,255,0.65)',
                    border: '1px solid rgba(0,0,0,0.04)',
                  }}
                >
                  <SectionTitle>关系钩子</SectionTitle>
                  <div className="flex flex-wrap gap-2">
                    {archive.profile.plotlineRecommendations.slice(0, 5).map((item) => (
                      <Chip key={item} accent>{item}</Chip>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}

          <div className="flex items-center justify-center pt-2 pb-4 opacity-40">
            <Barcode size={60} style={{ color: 'var(--text-primary)' }} />
          </div>
        </div>
      </div>
    </>
  );
}
