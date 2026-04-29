import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AvatarBadge } from "./AvatarBadge";
import { ContactProfilePanel } from "./ContactProfilePanel";
import { getFallbackContacts } from "../data/mock";
import { getContactAvatar, getContactProfile } from "../data/profiles";
import { fetchContacts } from "../lib/chatApi";

export function ContactsPage() {
  const { data: contacts = getFallbackContacts() } = useQuery({
    queryKey: ["contacts"],
    queryFn: fetchContacts
  });
  const [selectedContactId, setSelectedContactId] = useState<string | null>(null);
  const selectedContact = useMemo(() => {
    if (contacts.length === 0) return null;
    return contacts.find((contact) => contact.id === selectedContactId) ?? contacts[0];
  }, [contacts, selectedContactId]);

  return (
    <div className="contacts-layout">
      <section className="panel contacts-list-panel">
        <div className="panel-heading">
          <h2>我的好友</h2>
        </div>

        <div className="contact-directory-list">
          {contacts.map((contact) => {
            const profile = getContactProfile(contact);
            const isActive = selectedContact?.id === contact.id;

            return (
              <button
                key={contact.id}
                type="button"
                className={isActive ? "contact-directory-item active" : "contact-directory-item"}
                onClick={() => setSelectedContactId(contact.id)}
              >
                <AvatarBadge
                  className="avatar-badge directory-avatar"
                  avatarUrl={contact.avatarUrl}
                  fallback={getContactAvatar(contact.id, contact.mood)}
                  alt={`${contact.name} 头像`}
                />
                <div className="directory-main">
                  <div className="directory-row">
                    <strong>{contact.name}</strong>
                    <span>{contact.onlineStatus}</span>
                  </div>
                  <p className="directory-role">
                    {contact.role} · {contact.relationshipStage}
                  </p>
                  <p className="directory-about">{profile.tagline}</p>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {selectedContact ? (
        <ContactProfilePanel
          contact={selectedContact}
          action={
            <Link to={`/chat/${selectedContact.id}`} className="send-button profile-message-button">
              发消息
            </Link>
          }
        />
      ) : null}
    </div>
  );
}
