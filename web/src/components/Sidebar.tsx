import { useState, useEffect } from 'react';
import { MessageCircle, Users, Compass, LayoutDashboard, User } from 'lucide-react';
import { useContacts } from '../hooks/useContacts';
import { useAppContext } from '../lib/appContext';
import { fetchUserProfile } from '../lib/chatApi';

interface SidebarProps {
  activeTab: string;
  onTabChange: (tab: string) => void;
}

const navItems = [
  { id: 'chat', icon: MessageCircle, label: '聊天' },
  { id: 'contacts', icon: Users, label: '通讯录' },
  { id: 'discover', icon: Compass, label: '发现' },
  { id: 'console', icon: LayoutDashboard, label: '控制台' },
  { id: 'profile', icon: User, label: '我的' },
];

export default function Sidebar({ activeTab, onTabChange }: SidebarProps) {
  const { contacts } = useContacts();
  const { unreadMoments } = useAppContext();
  const totalUnread = contacts.reduce((sum, c) => sum + c.unread, 0);
  const [nickname, setNickname] = useState('');

  useEffect(() => {
    fetchUserProfile().then((p) => setNickname(p.nickname));
  }, []);

  return (
    <nav
      className="flex flex-col items-center py-5 h-full z-20"
      style={{ width: 72, background: '#2D3142', minWidth: 72 }}
    >
      <div className="flex flex-col items-center gap-1 flex-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          const showBadge = (item.id === 'chat' && totalUnread > 0) || (item.id === 'discover' && unreadMoments > 0);
          const badgeCount = item.id === 'chat' ? totalUnread : unreadMoments;
          return (
            <button
              key={item.id}
              onClick={() => onTabChange(item.id)}
              className="relative flex flex-col items-center justify-center w-12 h-12 rounded-xl transition-all duration-300 group"
              style={{
                background: isActive ? '#D65A31' : 'transparent',
              }}
              title={item.label}
            >
              <div className="relative">
                <Icon
                  size={20}
                  style={{ color: isActive ? '#FFFFFF' : '#8B90A3' }}
                />
                {showBadge && (
                  <span className="absolute -top-1.5 -right-2 min-w-[14px] h-[14px] rounded-full flex items-center justify-center text-[9px] font-bold px-0.5" style={{ background: '#EF4444', color: '#fff' }}>
                    {badgeCount > 99 ? '99+' : badgeCount}
                  </span>
                )}
              </div>
              <span
                className="text-xs mt-0.5"
                style={{ color: isActive ? '#FFFFFF' : '#8B90A3', fontSize: 10 }}
              >
                {item.label}
              </span>
            </button>
          );
        })}
      </div>

      <div className="mt-auto flex flex-col items-center gap-1">
        <img
          src="/images/avatar-me.jpg"
          alt="我的头像"
          className="w-9 h-9 rounded-full object-cover"
          style={{ border: '2px solid rgba(255,255,255,0.2)' }}
        />
        {nickname && (
          <span className="text-[9px] truncate max-w-[60px]" style={{ color: '#8B90A3' }} title={nickname}>
            {nickname}
          </span>
        )}
      </div>
    </nav>
  );
}
