import { startTransition, useState, useEffect } from 'react';
import ConversationList from '../components/ConversationList';
import ChatWindow from '../components/ChatWindow';
import IntimacyProfile from '../components/IntimacyProfile';
import NpcMomentsPage from './NpcMomentsPage';
import { useContacts, type UiContact } from '../hooks/useContacts';
import { useAppContext } from '../lib/appContext';

export default function ChatPage() {
  const { contacts, updateContactActivity, markRead } = useContacts();
  const { activeContact, setActiveContact, activeTab, pushToast, viewingNpcMoments, closeNpcMoments } = useAppContext();
  const [localContact, setLocalContact] = useState<UiContact | null>(null);
  const [isProfileOpen, setIsProfileOpen] = useState(false);

  const resolvedActiveContact = activeContact ? contacts.find((contact) => contact.id === activeContact.id) ?? activeContact : null;
  const resolvedLocalContact = localContact ? contacts.find((contact) => contact.id === localContact.id) ?? localContact : null;
  const currentContact = resolvedActiveContact || resolvedLocalContact || contacts[0] || null;

  useEffect(() => {
    if (contacts.length > 0 && !localContact && !activeContact) {
      const nextContact = contacts[0];
      const timerId = window.setTimeout(() => {
        setLocalContact(nextContact);
        setActiveContact(nextContact);
      }, 0);
      return () => window.clearTimeout(timerId);
    }
  }, [contacts, activeContact, localContact, setActiveContact]);

  const handleSelectContact = (contact: UiContact) => {
    setLocalContact(contact);
    setActiveContact(contact);
    setIsProfileOpen(false);
    startTransition(() => {
      markRead(contact.id);
    });
  };

  const handleMessageReceived = (text: string, contactId: string) => {
    const isViewingNow = currentContact?.id === contactId && activeTab === 'chat' && !viewingNpcMoments;
    if (!isViewingNow) {
      updateContactActivity(contactId, text, 1);
      const contact = contacts.find((c) => c.id === contactId);
      if (contact) {
        pushToast({
          title: contact.name,
          message: text.length > 30 ? text.slice(0, 30) + '...' : text,
          avatar: contact.avatar,
        });
      }
    }
  };

  // 当正在查看 NPC 朋友圈时，全屏展示 NpcMomentsPage
  if (viewingNpcMoments && currentContact && currentContact.id === viewingNpcMoments) {
    return (
      <NpcMomentsPage
        npcId={viewingNpcMoments}
        npcName={currentContact.name}
        npcAvatar={currentContact.avatar}
        onBack={closeNpcMoments}
      />
    );
  }

  return (
    <div className="flex h-full relative">
      <ConversationList
        activeContactId={currentContact?.id || ''}
        onSelectContact={handleSelectContact}
      />
      {currentContact && (
        <ChatWindow
          key={currentContact.id}
          contact={currentContact}
          markSessionRead={activeTab === 'chat'}
          onAvatarClick={() => setIsProfileOpen(true)}
          onMessageSent={(text) => updateContactActivity(currentContact.id, text, 0)}
          onMessageReceived={handleMessageReceived}
        />
      )}
      {currentContact && (
        <IntimacyProfile
          isOpen={isProfileOpen}
          onClose={() => setIsProfileOpen(false)}
          contact={currentContact}
        />
      )}
    </div>
  );
}
