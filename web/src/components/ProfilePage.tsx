import { Link } from "react-router-dom";
import { getSelfProfile } from "../data/profiles";

export function ProfilePage() {
  const profile = getSelfProfile();

  return (
    <section className="panel self-profile-page">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">My Profile</p>
          <h2>个人资料</h2>
          <p className="panel-subcopy">这里放你的身份卡、当前状态和这场关系实验里的个人画像。</p>
        </div>
        <div className="header-chip">主理人页</div>
      </div>

      <div className="self-profile-card">
        <div className="self-profile-hero">
          <div className="profile-avatar self">{profile.avatar}</div>
          <div>
            <h3>{profile.name}</h3>
            <p className="profile-tagline">{profile.title}</p>
            <p className="profile-summary">{profile.status}</p>
          </div>
        </div>
        <p className="profile-summary">{profile.bio}</p>
        <div className="profile-info-list">
          <div className="profile-info-item">
            <span>位置</span>
            <strong>{profile.location}</strong>
          </div>
          <div className="profile-info-item">
            <span>目标</span>
            <strong>优化表达与连接</strong>
          </div>
        </div>
        <div className="profile-tag-list">
          {profile.interests.map((interest) => (
            <span key={interest} className="memory-fact-chip">
              {interest}
            </span>
          ))}
        </div>
        <div className="profile-action-row">
          <Link to="/studio" className="send-button profile-message-button">
            打开 NPC 控制台
          </Link>
        </div>
      </div>
    </section>
  );
}
