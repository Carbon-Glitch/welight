import { useState, useEffect } from 'react';
import { Shield, Eye, Bell, Palette, Info, LogOut, ChevronRight, Edit2, Check, X, Wallet } from 'lucide-react';
import { fetchUserProfile, updateUserProfile } from '../lib/chatApi';
import UserMomentsSection from '../components/UserMomentsSection';
import type { UserProfileSnapshot } from '../lib/types';

const settings = [
  { icon: Shield, label: '账号与安全', desc: '密码、绑定手机' },
  { icon: Eye, label: '隐私设置', desc: '谁可以看我的动态' },
  { icon: Bell, label: '通知设置', desc: '消息提醒方式' },
  { icon: Palette, label: '主题切换', desc: '深色 / 浅色模式' },
  { icon: Info, label: '关于微光', desc: '版本 v2.1.0' },
];

export default function ProfilePage() {
  const [profile, setProfile] = useState<UserProfileSnapshot>({ nickname: '', gender: '', redPacketBalance: 888888 });
  const [isEditing, setIsEditing] = useState(false);
  const [draftNickname, setDraftNickname] = useState('');
  const [draftGender, setDraftGender] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchUserProfile().then(setProfile);
  }, []);

  const startEdit = () => {
    setDraftNickname(profile.nickname);
    setDraftGender(profile.gender || '未知');
    setIsEditing(true);
  };

  const cancelEdit = () => {
    setIsEditing(false);
  };

  const saveEdit = async () => {
    setLoading(true);
    const updated = await updateUserProfile(draftNickname.trim(), draftGender);
    setProfile(updated);
    setIsEditing(false);
    setLoading(false);
  };

  const displayName = profile.nickname || '我';
  const displayGender = profile.gender || '未知';

  return (
    <div className="h-full overflow-y-auto scrollbar-thin" style={{ background: 'var(--bg-chat)' }}>
      <div className="max-w-lg mx-auto py-12 px-6">
        {/* Avatar and info */}
        <div className="flex flex-col items-center mb-10">
          <div className="relative mb-4">
            <img
              src="/images/avatar-me.jpg"
              alt="我的头像"
              className="w-28 h-28 rounded-full object-cover"
              style={{ border: '2px solid rgba(0,0,0,0.06)' }}
            />
            <div
              className="absolute bottom-1 right-1 w-5 h-5 rounded-full"
              style={{ background: '#52C41A', border: '2px solid var(--bg-chat)' }}
            />
          </div>

          {isEditing ? (
            <div className="w-full max-w-xs space-y-3">
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>昵称</label>
                <input
                  type="text"
                  value={draftNickname}
                  onChange={(e) => setDraftNickname(e.target.value)}
                  maxLength={64}
                  className="w-full px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ background: 'rgba(255,255,255,0.8)', border: '1px solid rgba(0,0,0,0.08)', color: 'var(--text-primary)' }}
                  placeholder="输入昵称"
                />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>性别</label>
                <select
                  value={draftGender}
                  onChange={(e) => setDraftGender(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg text-sm outline-none"
                  style={{ background: 'rgba(255,255,255,0.8)', border: '1px solid rgba(0,0,0,0.08)', color: 'var(--text-primary)' }}
                >
                  <option value="未知">未知</option>
                  <option value="男">男</option>
                  <option value="女">女</option>
                </select>
              </div>
              <div className="flex gap-2 justify-center pt-1">
                <button
                  onClick={cancelEdit}
                  className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs transition-opacity hover:opacity-80"
                  style={{ background: 'rgba(0,0,0,0.04)', color: 'var(--text-secondary)' }}
                >
                  <X size={14} /> 取消
                </button>
                <button
                  onClick={saveEdit}
                  disabled={loading}
                  className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs transition-opacity hover:opacity-90 disabled:opacity-50"
                  style={{ background: '#D65A31', color: '#fff' }}
                >
                  <Check size={14} /> {loading ? '保存中...' : '保存'}
                </button>
              </div>
            </div>
          ) : (
            <>
              <div className="flex items-center gap-2 mb-1">
                <h1 className="text-xl font-semibold" style={{ color: 'var(--text-primary)' }}>{displayName}</h1>
                <button
                  onClick={startEdit}
                  className="p-1 rounded-md transition-colors hover:bg-black/[0.04]"
                  title="编辑资料"
                >
                  <Edit2 size={14} style={{ color: 'var(--text-muted)' }} />
                </button>
              </div>
              <p className="text-sm mb-1" style={{ color: 'var(--text-muted)', fontFamily: "'DM Sans', sans-serif" }}>
                UID: 288391047
              </p>
              <p className="text-sm mb-3" style={{ color: 'var(--text-secondary)' }}>
                性别：{displayGender}
              </p>
              <div
                className="flex items-center gap-2 px-4 py-2 rounded-full text-sm"
                style={{ background: 'rgba(214,90,49,0.08)', color: '#D65A31', border: '1px solid rgba(214,90,49,0.12)' }}
              >
                <Wallet size={16} />
                <span>红包余额：¥{profile.redPacketBalance.toFixed(2)}</span>
              </div>
            </>
          )}
        </div>

        <UserMomentsSection />

        {/* Settings list */}
        <div className="space-y-2">
          {settings.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.label}
                className="w-full flex items-center gap-4 px-4 py-3.5 rounded-xl text-left transition-all hover:bg-black/[0.02]"
                style={{ background: 'rgba(255,255,255,0.65)', border: '1px solid rgba(0,0,0,0.04)' }}
              >
                <div className="w-10 h-10 rounded-lg flex items-center justify-center" style={{ background: 'rgba(214,90,49,0.08)' }}>
                  <Icon size={18} style={{ color: '#D65A31' }} />
                </div>
                <div className="flex-1">
                  <div className="text-sm font-medium" style={{ color: 'var(--text-primary)' }}>{item.label}</div>
                  <div className="text-xs" style={{ color: 'var(--text-muted)' }}>{item.desc}</div>
                </div>
                <ChevronRight size={16} style={{ color: 'var(--text-muted)' }} />
              </button>
            );
          })}
        </div>

        {/* Logout */}
        <button
          className="w-full mt-6 py-3 rounded-xl text-sm font-medium transition-opacity hover:opacity-90"
          style={{ background: 'rgba(239,68,68,0.06)', color: '#EF4444', border: '1px solid rgba(239,68,68,0.12)' }}
        >
          <span className="flex items-center justify-center gap-2"><LogOut size={16} /> 退出登录</span>
        </button>

        <div className="text-center mt-10">
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>微光 WeLight · 观察 · 理解 · 连接</p>
        </div>
      </div>
    </div>
  );
}
