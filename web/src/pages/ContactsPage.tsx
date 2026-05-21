import { useState } from 'react';
import { Search, UserPlus, Users, Tag } from 'lucide-react';
import { useContacts, type UiContact } from '../hooks/useContacts';
import { useNpcArchive } from '../hooks/useNpcArchive';
import { useAppContext } from '../lib/appContext';

const categories = [
  { id: 'new', icon: UserPlus, label: '新的朋友' },
  { id: 'groups', icon: Users, label: '群聊' },
  { id: 'tags', icon: Tag, label: '标签' },
];

const tagStyles: Record<string, { color: string; border: string }> = {
  '特别关注': { color: '#D65A31', border: '#D65A31' },
  '信任建立期': { color: '#8A8279', border: '#D0CBC3' },
  '暧昧升温期': { color: '#D65A31', border: '#D65A31' },
  '合作共赢期': { color: '#5B8DEF', border: '#5B8DEF' },
  '初识探索期': { color: '#A78BFA', border: '#A78BFA' },
};

export default function ContactsPage() {
  const { contacts } = useContacts();
  const { setActiveTab, setActiveContact, openImagePreview } = useAppContext();
  const [selectedContact, setSelectedContact] = useState<UiContact | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const resolvedSelectedContact = selectedContact ? contacts.find((contact) => contact.id === selectedContact.id) ?? selectedContact : null;
  const { archive, loading: archiveLoading } = useNpcArchive(resolvedSelectedContact?.id);

  const filteredContacts = contacts.filter(
    (c) => c.name.toLowerCase().includes(searchQuery.toLowerCase()) || c.tag.includes(searchQuery)
  );

  const handleSendMessage = (contact: UiContact) => {
    setActiveContact(contact);
    setActiveTab('chat');
  };

  return (
    <div className="flex h-full">
      {/* Left panel */}
      <div
        className="flex flex-col h-full"
        style={{
          width: 300,
          minWidth: 300,
          background: 'var(--bg-panel)',
          borderRight: '1px solid var(--border-light)',
        }}
      >
        <div className="p-4">
          <div
            className="flex items-center gap-2 px-3 py-2 rounded-full"
            style={{ background: 'var(--bg-input)' }}
          >
            <Search size={15} style={{ color: 'var(--text-muted)' }} />
            <input
              type="text"
              placeholder="搜索联系人"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="bg-transparent text-sm outline-none flex-1"
              style={{ color: 'var(--text-primary)' }}
            />
          </div>
        </div>

        <div className="px-4 pb-2">
          {categories.map((cat) => {
            const Icon = cat.icon;
            return (
              <button
                key={cat.id}
                className="flex items-center gap-3 w-full px-3 py-2.5 rounded-xl text-left transition-colors hover:bg-black/[0.02]"
              >
                <div
                  className="w-8 h-8 rounded-lg flex items-center justify-center"
                  style={{ background: 'rgba(214, 90, 49, 0.08)' }}
                >
                  <Icon size={16} style={{ color: '#D65A31' }} />
                </div>
                <span className="text-sm" style={{ color: 'var(--text-primary)' }}>{cat.label}</span>
              </button>
            );
          })}
        </div>

        <div className="flex-1 overflow-y-auto scrollbar-thin px-4">
          <div className="text-xs font-medium py-2" style={{ color: 'var(--text-muted)' }}>
            全部联系人 ({filteredContacts.length})
          </div>
          {filteredContacts.map((contact) => {
            const ts = tagStyles[contact.tag] || tagStyles['信任建立期'];
            return (
              <button
              key={contact.id}
              onClick={() => setSelectedContact(contact)}
              className="flex items-center gap-3 w-full px-3 py-2.5 rounded-xl text-left transition-colors"
              style={{
                  background: resolvedSelectedContact?.id === contact.id ? 'rgba(214,90,49,0.06)' : 'transparent',
                }}
            >
                <img
                  src={contact.avatar}
                  alt={contact.name}
                  className="w-10 h-10 rounded-full object-cover cursor-zoom-in"
                  onDoubleClick={(event) => {
                    event.stopPropagation();
                    openImagePreview([contact.avatar], 0);
                  }}
                  title="双击查看大图"
                />
                <div className="flex-1 min-w-0">
                  <span className="text-sm font-medium" style={{ color: 'var(--text-primary)' }}>{contact.name}</span>
                  <span
                    className="ml-2 text-xs px-1.5 py-0.5 rounded"
                    style={{ color: ts.color, border: `1px solid ${ts.border}`, fontSize: 10 }}
                  >
                    {contact.tag}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Right panel */}
      <div className="flex-1 flex items-center justify-center p-8" style={{ background: 'var(--bg-chat)' }}>
        {resolvedSelectedContact ? (
          <div
            className="w-full max-w-md rounded-2xl p-8"
            style={{
              background: 'rgba(255,255,255,0.7)',
              border: '1px solid rgba(0,0,0,0.04)',
            }}
          >
            <div className="flex flex-col items-center mb-6">
                <img
                src={resolvedSelectedContact.avatar}
                alt={resolvedSelectedContact.name}
                className="w-20 h-20 rounded-full object-cover mb-3 cursor-zoom-in"
                style={{ border: '2px solid rgba(0,0,0,0.06)' }}
                onDoubleClick={() => openImagePreview([resolvedSelectedContact.avatar], 0)}
                title="双击查看大图"
              />
              <h2 className="text-xl font-semibold" style={{ color: 'var(--text-primary)' }}>{resolvedSelectedContact.name}</h2>
              <p className="text-sm mt-2 text-center" style={{ color: 'var(--text-secondary)' }}>
                {archive?.profile.tagline || resolvedSelectedContact.bio}
              </p>
              <span
                className="text-xs px-2 py-0.5 rounded-full mt-2"
                style={{
                  background: 'rgba(214,90,49,0.08)',
                  color: '#D65A31',
                  border: '1px solid rgba(214,90,49,0.15)',
                }}
              >
                {resolvedSelectedContact.tag}
              </span>
            </div>
            <div className="flex flex-wrap gap-2 mb-5">
              {(archive?.profile.displayTags || [resolvedSelectedContact.tag]).slice(0, 6).map((tag) => (
                <span
                  key={tag}
                  className="text-xs px-3 py-1.5 rounded-full"
                  style={{
                    background: 'rgba(214,90,49,0.08)',
                    color: '#D65A31',
                    border: '1px solid rgba(214,90,49,0.15)',
                  }}
                >
                  {tag}
                </span>
              ))}
            </div>
            {archiveLoading ? (
              <div className="py-8 text-sm text-center" style={{ color: 'var(--text-muted)' }}>档案加载中...</div>
            ) : (
              <>
                <div className="space-y-3 mb-6">
                  {[
                    { label: '当前状态', value: resolvedSelectedContact.statusLabel },
                    { label: '角色定位', value: archive?.profile.roleLabel || resolvedSelectedContact.tag },
                    { label: '所在城市', value: archive?.profile.city || '未公开' },
                    { label: '建议切口', value: resolvedSelectedContact.responseHint },
                  ].map((item) => (
                    <div key={item.label} className="flex justify-between gap-4 py-2" style={{ borderBottom: '1px solid rgba(0,0,0,0.04)' }}>
                      <span className="text-sm shrink-0" style={{ color: 'var(--text-muted)' }}>{item.label}</span>
                      <span className="text-sm text-right" style={{ color: 'var(--text-primary)' }}>{item.value}</span>
                    </div>
                  ))}
                </div>

                <div className="space-y-4 mb-6">
                  <section>
                    <h3 className="text-xs mb-2" style={{ color: 'var(--text-muted)' }}>人物外壳</h3>
                    <p className="text-sm leading-6" style={{ color: 'var(--text-primary)' }}>
                      {archive?.profile.publicIdentity || resolvedSelectedContact.bio}
                    </p>
                  </section>

                  <section>
                    <h3 className="text-xs mb-2" style={{ color: 'var(--text-muted)' }}>TA 眼中的你</h3>
                    <p className="text-sm leading-6" style={{ color: 'var(--text-primary)' }}>
                      {archive?.memory.taPerception || '还在继续观察你。'}
                    </p>
                  </section>

                  <section>
                    <h3 className="text-xs mb-2" style={{ color: 'var(--text-muted)' }}>TA 的记忆</h3>
                    <div className="space-y-2">
                      {(archive?.memory.memoryEntries || []).length ? (
                        (archive?.memory.memoryEntries || []).slice(0, 5).map((item) => (
                          <div key={item} className="px-3 py-2 rounded-lg" style={{ background: 'rgba(0,0,0,0.02)' }}>
                            <span className="text-sm" style={{ color: 'var(--text-primary)' }}>{item}</span>
                          </div>
                        ))
                      ) : (
                        <p className="text-sm leading-6" style={{ color: 'var(--text-primary)' }}>
                          还没有形成清晰记忆。
                        </p>
                      )}
                    </div>
                  </section>

                  {!!archive?.secretState.activeHints.length && (
                    <section>
                      <h3 className="text-xs mb-2" style={{ color: 'var(--text-muted)' }}>未说透的线索</h3>
                      <div className="space-y-2">
                        {archive.secretState.activeHints.slice(0, 2).map((item) => (
                          <div key={item} className="px-3 py-2 rounded-lg" style={{ background: 'rgba(214,90,49,0.06)' }}>
                            <span className="text-sm" style={{ color: '#D65A31' }}>{item}</span>
                          </div>
                        ))}
                      </div>
                    </section>
                  )}
                </div>
              </>
            )}
            <div className="flex gap-3">
              <button
                onClick={() => handleSendMessage(resolvedSelectedContact)}
                className="flex-1 py-2.5 rounded-full text-sm font-medium"
                style={{ background: '#D65A31', color: '#fff' }}
              >
                发消息
              </button>
              <button
                className="flex-1 py-2.5 rounded-full text-sm font-medium"
                style={{ background: 'rgba(0,0,0,0.04)', color: 'var(--text-primary)', border: '1px solid rgba(0,0,0,0.06)' }}
              >
                语音通话
              </button>
            </div>
          </div>
        ) : (
          <div className="text-center">
            <Users size={48} style={{ color: 'var(--text-muted)' }} className="mx-auto mb-4" />
            <p className="text-lg font-medium" style={{ color: 'var(--text-muted)' }}>选择一个联系人查看详情</p>
          </div>
        )}
      </div>
    </div>
  );
}
