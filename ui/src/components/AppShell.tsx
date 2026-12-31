import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { Icon, type IconName } from './icons';

interface NavItem {
  to: string;
  label: string;
  icon: IconName;
  end?: boolean;
}

export interface NavGroup {
  id: string;
  label: string;
  items: NavItem[];
}

/** Left menu. Order matters: it is the order users see on screen. Check My Understanding sits at the bottom. */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: 'overview',
    label: 'Platform',
    items: [{ to: '/', label: 'Overview', icon: 'dashboard', end: true }],
  },
  {
    id: 'developer',
    label: 'Developer',
    items: [{ to: '/api', label: 'API reference', icon: 'api' }],
  },
  {
    id: 'knowledge',
    label: 'Knowledge Base',
    items: [
      { to: '/knowledge/glossary', label: 'Term glossary', icon: 'glossary' },
      { to: '/knowledge/about', label: 'About this Project', icon: 'about' },
      { to: '/knowledge/tools', label: 'Tools & Frameworks', icon: 'tools' },
      { to: '/knowledge/code', label: 'Code explainer', icon: 'code' },
    ],
  },
];

/** The footer item, always last in the left menu. */
export const LEARN_ITEM: NavItem = { to: '/learn', label: 'Check My Understanding', icon: 'learn' };

export function AppShell() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [navOpen, setNavOpen] = useState(false);

  return (
    <div className={`shell ${navOpen ? 'nav-open' : ''}`}>
      <aside className="sidebar" id="primary-nav" aria-label="Primary">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <Icon name="agents" size={20} />
          </span>
          <div>
            <strong>Platform Console</strong>
            <span className="brand-sub">Agentic AI control plane (ch26)</span>
          </div>
        </div>
        <nav aria-label="Main navigation" className="nav">
          {NAV_GROUPS.map((group) => (
            <div className="nav-group" key={group.id}>
              <p className="nav-label" id={`nav-${group.id}`}>{group.label}</p>
              <ul aria-labelledby={`nav-${group.id}`}>
                {group.items.map((item) => (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.end}
                      className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
                      onClick={() => setNavOpen(false)}
                    >
                      <Icon name={item.icon} />
                      <span>{item.label}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
        <div className="nav-footer">
          <hr className="nav-divider" />
          <NavLink
            to={LEARN_ITEM.to}
            className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
            onClick={() => setNavOpen(false)}
          >
            <Icon name={LEARN_ITEM.icon} />
            <span>{LEARN_ITEM.label}</span>
          </NavLink>
        </div>
      </aside>

      <div className="main-col">
        <header className="topbar">
          <button
            type="button"
            className="btn btn-ghost btn-icon nav-toggle"
            aria-expanded={navOpen}
            aria-controls="primary-nav"
            onClick={() => setNavOpen((v) => !v)}
            aria-label="Toggle navigation"
          >
            <Icon name="menu" />
          </button>
          <div className="topbar-meta">
            <span className="chip" title="Tenant">
              <span className="chip-label">Tenant</span> {user ? user.tenant_id.slice(0, 8) : '-'}
            </span>
            <span className="chip chip-muted" title="Current route">{location.pathname}</span>
          </div>
          <div className="topbar-user">
            {user ? (
              <>
                <span className="avatar" aria-hidden="true">{user.username.slice(0, 1).toUpperCase()}</span>
                <div className="who">
                  <strong>{user.username}</strong>
                  <span className="role">{user.roles.join(', ') || 'no role'}</span>
                </div>
                <button type="button" className="btn btn-ghost btn-sm" onClick={logout}>
                  <Icon name="logout" size={16} /> Sign out
                </button>
              </>
            ) : (
              <span className="small muted">Not signed in</span>
            )}
          </div>
        </header>
        <main id="main" className="content" key={location.pathname.split('/')[1] ?? 'root'} tabIndex={-1}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
