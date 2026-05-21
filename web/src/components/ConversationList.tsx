import { useMemo, useState } from 'react';
import { Search, SlidersHorizontal, Pin } from 'lucide-react';
import { useContacts, type UiContact } from '../hooks/useContacts';
import { useAppContext } from '../lib/appContext';

interface ConversationListProps {
  activeContactId: string;
  onSelectContact: (contact: UiContact) => void;
}

const filterTabs = ['全部', '在线', '关注'];

const tagStyles: Record<string, { color: string; border: string; bg: string }> = {
  '特别关注': { color: '#D65A31', border: '#D65A31', bg: 'transparent' },
  '信任建立期': { color: '#8A8279', border: '#D0CBC3', bg: 'transparent' },
  '暧昧升温期': { color: '#D65A31', border: '#D65A31', bg: 'transparent' },
  '合作共赢期': { color: '#5B8DEF', border: '#5B8DEF', bg: 'transparent' },
  '初识探索期': { color: '#A78BFA', border: '#A78BFA', bg: 'transparent' },
};

export default function ConversationList({ activeContactId, onSelectContact }: ConversationListProps) {
  const { contacts, loading } = useContacts();
  const { openImagePreview } = useAppContext();
  const [query, setQuery] = useState('');
  const [activeTab, setActiveTab] = useState('全部');

  const sortedContacts = useMemo(() => {
    let list = [...contacts];
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      list = list.filter((c) => c.name.toLowerCase().includes(q) || c.lastMessage.toLowerCase().includes(q));
    }
    if (activeTab === '在线') {
      list = list.filter((c) => c.status === 'online');
    }
    if (activeTab === '关注') {
      list = list.filter((c) => c.tag === '特别关注');
    }
    return list.sort((a, b) => {
      if (a.pinned && !b.pinned) return -1;
      if (!a.pinned && b.pinned) return 1;
      return b.lastActivity - a.lastActivity;
    });
  }, [contacts, query, activeTab]);

  if (loading) {
    return (
      <div
        className="flex flex-col h-full items-center justify-center"
        style={{
          width: 300,
          minWidth: 300,
          background: 'var(--bg-panel)',
          borderRight: '1px solid var(--border-light)',
        }}
      >
        <div className="text-sm" style={{ color: 'var(--text-muted)' }}>加载中...</div>
      </div>
    );
  }

  return (
    <div
      className="flex flex-col h-full"
      style={{
        width: 300,
        minWidth: 300,
        background: 'var(--bg-panel)',
        borderRight: '1px solid var(--border-light)',
      }}
    >
      {/* Tabs */}
      <div className="flex items-center px-5 pt-4 pb-2 gap-5">
        {filterTabs.map((tab) => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className="relative text-sm pb-2 transition-colors"
            style={{
              color: tab === activeTab ? 'var(--text-primary)' : 'var(--text-muted)',
              fontWeight: tab === activeTab ? 600 : 400,
            }}
          >
            {tab}
            {tab === activeTab && (
              <span
                className="absolute bottom-0 left-0 right-0 h-0.5 rounded-full"
                style={{ background: 'var(--text-primary)' }}
              />
            )}
          </button>
        ))}
      </div>

      {/* Search bar */}
      <div className="px-4 pb-3">
        <div
          className="flex items-center gap-2 px-3 py-2 rounded-full"
          style={{ background: 'var(--bg-input)' }}
        >
          <Search size={15} style={{ color: 'var(--text-muted)' }} />
          <input
            type="text"
            placeholder="搜索联系人或内容"
            className="bg-transparent text-sm outline-none flex-1"
            style={{ color: 'var(--text-primary)' }}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <SlidersHorizontal size={15} style={{ color: 'var(--text-muted)' }} />
        </div>
      </div>

      {/* Contact list */}
      <div className="flex-1 overflow-y-auto scrollbar-thin">
        {sortedContacts.map((contact) => {
          const isActive = contact.id === activeContactId;
          const tagStyle = tagStyles[contact.tag] || tagStyles['信任建立期'];
          return (
            <button
              key={contact.id}
              onClick={() => onSelectContact(contact)}
              className="w-full flex items-start gap-3 px-4 py-3 text-left transition-colors relative"
              style={{
                background: isActive ? 'rgba(214, 90, 49, 0.06)' : 'transparent',
              }}
              onMouseEnter={(e) => {
                if (!isActive) e.currentTarget.style.background = 'rgba(0,0,0,0.02)';
              }}
              onMouseLeave={(e) => {
                if (!isActive) e.currentTarget.style.background = 'transparent';
              }}
            >
              {/* Active indicator */}
              {isActive && (
                <span
                  className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-10 rounded-r-full"
                  style={{ background: '#D65A31' }}
                />
              )}

              {/* Avatar */}
              <div className="relative flex-shrink-0">
                <img
                  src={contact.avatar}
                  alt={contact.name}
                  className="w-11 h-11 rounded-full object-cover cursor-zoom-in"
                  onDoubleClick={(event) => {
                    event.stopPropagation();
                    openImagePreview([contact.avatar], 0);
                  }}
                  title="双击查看大图"
                />
                {contact.status === 'online' && (
                  <span
                    className="absolute bottom-0.5 right-0.5 w-2.5 h-2.5 rounded-full border-2"
                    style={{
                      background: '#52C41A',
                      borderColor: 'var(--bg-panel)',
                    }}
                  />
                )}
                {contact.unread > 0 && contact.status !== 'online' && (
                  <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 rounded-full flex items-center justify-center text-[10px] font-bold px-1" style={{ background: '#EF4444', color: '#fff', border: '2px solid var(--bg-panel)' }}>
                    {contact.unread > 99 ? '99+' : contact.unread}
                  </span>
                )}
              </div>

              {/* Content */}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-0.5">
                  <span className={`text-sm truncate ${contact.unread > 0 ? 'font-bold' : 'font-semibold'}`} style={{ color: 'var(--text-primary)' }}>
                    {contact.name}
                  </span>
                  {contact.pinned && <Pin size={10} style={{ color: 'var(--text-muted)' }} />}
                  <span
                    className="text-xs px-1.5 py-0.5 rounded flex-shrink-0"
                    style={{
                      color: tagStyle.color,
                      border: `1px solid ${tagStyle.border}`,
                      background: tagStyle.bg,
                      fontSize: 10,
                    }}
                  >
                    {contact.tag}
                  </span>
                </div>
                <p className={`text-xs truncate text-left ${contact.unread > 0 ? 'font-medium' : ''}`} style={{ color: contact.unread > 0 ? 'var(--text-primary)' : 'var(--text-secondary)' }}>
                  {contact.lastMessage}
                </p>
              </div>

              {/* Right side */}
              <div className="flex flex-col items-end gap-1 flex-shrink-0">
                <span className="text-xs" style={{ color: contact.unread > 0 ? 'var(--accent)' : 'var(--text-muted)' }}>{contact.time}</span>
                {contact.unread > 0 && (
                  <span
                    className="min-w-[18px] h-[18px] rounded-full flex items-center justify-center text-[10px] font-bold px-1"
                    style={{
                      background: '#EF4444',
                      color: '#fff',
                    }}
                  >
                    {contact.unread > 99 ? '99+' : contact.unread}
                  </span>
                )}
              </div>
            </button>
          );
        })}
        {sortedContacts.length === 0 && (
          <div className="flex flex-col items-center justify-center py-12" style={{ color: 'var(--text-muted)' }}>
            <span className="text-sm">未找到联系人</span>
          </div>
        )}
      </div>
    </div>
  );
}
