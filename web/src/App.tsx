import { Navigate, Route, Routes, useParams, useSearchParams } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { ChatList } from "./components/ChatList";
import { ChannelFeed } from "./components/ChannelFeed";
import { ContactProfilePanel } from "./components/ContactProfilePanel";
import { ContactsPage } from "./components/ContactsPage";
import { NpcStudioPage } from "./components/NpcStudioPage";
import { ConversationPanel } from "./components/ConversationPanel";
import { MomentsFeed } from "./components/MomentsFeed";
import { ProfilePage } from "./components/ProfilePage";
import { getContactById } from "./lib/chatApi";

function ChatPage() {
  const { npcId } = useParams();
  const resolvedNpcId = npcId ?? "chenpi";
  const activeContact = getContactById(resolvedNpcId);
  const [searchParams, setSearchParams] = useSearchParams();
  const isProfileOpen = searchParams.get("profile") === "1";

  return (
    <div className="page-grid chat-layout">
      <ChatList />
      <div className="chat-stage">
        <ConversationPanel
          isProfileOpen={isProfileOpen}
          onOpenProfile={() => setSearchParams({ profile: "1" })}
        />
        {isProfileOpen ? (
          <div className="profile-drawer-backdrop" onClick={() => setSearchParams({})}>
            <div className="profile-drawer-shell" onClick={(event) => event.stopPropagation()}>
              <ContactProfilePanel contact={activeContact} onClose={() => setSearchParams({})} />
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}

function ChannelPage() {
  return <ChannelFeed />;
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<Navigate to="/chat" replace />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/chat/:npcId" element={<ChatPage />} />
        <Route path="/contacts" element={<ContactsPage />} />
        <Route path="/moments" element={<MomentsFeed scope="friends" />} />
        <Route path="/channel" element={<ChannelPage />} />
        <Route path="/studio" element={<NpcStudioPage />} />
        <Route path="/me" element={<ProfilePage />} />
      </Route>
    </Routes>
  );
}
