import { NavLink, Outlet } from "react-router-dom";
import { getSelfProfile } from "../data/profiles";

const primaryNavigation = [
  { to: "/chat", label: "消息", icon: "◔" },
  { to: "/contacts", label: "通讯录", icon: "◎" },
  { to: "/moments", label: "朋友圈", icon: "◌" },
  { to: "/channel", label: "广场", icon: "▣" },
  { to: "/studio", label: "控制台", icon: "⌘" }
];

export function AppShell() {
  const selfProfile = getSelfProfile();

  return (
    <div className="app-frame">
      <div className="app-gradient" />
      <div className="app-shell-grid">
        <aside className="app-nav-rail">
          <div className="app-brand">
            <div className="brand-avatar">E</div>
          </div>

          <nav className="side-nav">
            {primaryNavigation.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => (isActive ? "side-link active" : "side-link")}
              >
                <span className="side-link-icon">{item.icon}</span>
                <span>{item.label}</span>
              </NavLink>
            ))}
          </nav>

          <div className="side-nav-divider" />

          <NavLink to="/me" className={({ isActive }) => (isActive ? "side-self-card active" : "side-self-card")}>
            <span className="side-self-icon">{selfProfile.avatar}</span>
            <span className="side-self-name">{selfProfile.name}</span>
          </NavLink>
        </aside>

        <div className="app-main">
          <main className="app-content">
            <Outlet />
          </main>
        </div>
      </div>

      <nav className="bottom-nav">
        {primaryNavigation.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => (isActive ? "bottom-link active" : "bottom-link")}
          >
            <span>{item.icon}</span>
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
