import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "react-router-dom";
import { AvatarBadge } from "./AvatarBadge";
import { getFallbackContacts } from "../data/mock";
import { getContactAvatar } from "../data/profiles";
import { fetchContacts } from "../lib/chatApi";

export function ChatList() {
  const location = useLocation();
  const { data: resolvedContacts = getFallbackContacts() } = useQuery({
    queryKey: ["contacts"],
    queryFn: fetchContacts
  });

  return (
    <section className="panel">
      <div className="chatlist-toolbar">
        <label className="chatlist-search">
          <span className="chatlist-search-icon">⌕</span>
          <input type="text" placeholder="搜索" />
        </label>
        <button className="chatlist-add" type="button">
          +
        </button>
      </div>

      <div className="contact-list">
        {resolvedContacts.map((contact) => {
          const isActive = location.pathname.includes(`/chat/${contact.id}`);

          return (
            <Link
              key={contact.id}
              to={`/chat/${contact.id}`}
              className={isActive ? "contact-card active" : "contact-card"}
            >
              <AvatarBadge
                className="avatar-badge"
                avatarUrl={contact.avatarUrl}
                fallback={getContactAvatar(contact.id, contact.mood)}
                alt={`${contact.name} 头像`}
              />
              <div className="contact-main">
                <div className="contact-row">
                  <strong>{contact.name}</strong>
                  <span>{contact.onlineStatus}</span>
                </div>
                <p className="contact-role">
                  {contact.role} · {contact.relationshipStage}
                </p>
                <p className="contact-message">{contact.lastMessage}</p>
              </div>
              <div className="contact-side">
                <span className="contact-time">{formatContactTime(contact.id)}</span>
                {contact.unread > 0 ? <span className="unread-dot">{contact.unread}</span> : null}
              </div>
            </Link>
          );
        })}
      </div>
    </section>
  );
}

function formatContactTime(contactId: string): string {
  if (contactId === "chenpi") return "06:50";
  if (contactId === "linyue") return "昨天";
  if (contactId === "zhouyuan") return "昨天";
  if (contactId === "tangning") return "4/26";
  if (contactId === "suhe") return "4/24";
  return "刚刚";
}
