import { ReactNode } from "react";
import { AvatarBadge } from "./AvatarBadge";
import { Contact } from "../data/mock";
import { getContactAvatar, getContactProfile } from "../data/profiles";

type ContactProfilePanelProps = {
  contact: Contact;
  onClose?: () => void;
  action?: ReactNode;
};

export function ContactProfilePanel({ contact, onClose, action }: ContactProfilePanelProps) {
  const profile = getContactProfile(contact);

  return (
    <aside className="panel profile-panel">
      <div className="profile-header">
        <div className="profile-hero">
          <AvatarBadge
            className="profile-avatar"
            avatarUrl={contact.avatarUrl}
            fallback={getContactAvatar(contact.id, contact.mood)}
            alt={`${contact.name} 头像`}
          />
          <div>
            <h2>{contact.name}</h2>
            <p className="profile-tagline">{contact.role}</p>
          </div>
        </div>
        {onClose ? (
          <button className="ghost-button profile-close" onClick={onClose}>
            收起
          </button>
        ) : null}
      </div>

      <section className="profile-card-block">
        <p className="eyebrow">基础信息</p>
        <div className="profile-info-list">
          <div className="profile-info-item">
            <span>状态</span>
            <strong>{contact.onlineStatus}</strong>
          </div>
          <div className="profile-info-item">
            <span>所在地</span>
            <strong>{profile.city}</strong>
          </div>
          <div className="profile-info-item">
            <span>常在线</span>
            <strong>{profile.activeHours}</strong>
          </div>
          <div className="profile-info-item">
            <span>气质</span>
            <strong>{profile.vibe}</strong>
          </div>
          <div className="profile-info-item">
            <span>信任度</span>
            <strong>{Math.round(contact.trust * 100)}%</strong>
          </div>
        </div>
      </section>

      <section className="profile-card-block">
        <p className="eyebrow">兴趣标签</p>
        <div className="profile-tag-list">
          {profile.interests.map((interest) => (
            <span key={interest} className="memory-fact-chip">
              {interest}
            </span>
          ))}
        </div>
      </section>

      <section className="profile-card-block">
        <p className="eyebrow">相处边界</p>
        <div className="profile-boundary-list">
          {profile.boundaries.map((boundary) => (
            <p key={boundary}>{boundary}</p>
          ))}
        </div>
      </section>

      <section className="profile-card-block accent">
        <p className="eyebrow">聊天建议</p>
        <strong>{profile.connectionTip}</strong>
      </section>

      {action ? <div className="profile-action-row">{action}</div> : null}
    </aside>
  );
}
