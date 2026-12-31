import { NavLink, Outlet } from 'react-router-dom';
import { PageHeader } from '../../components/ui';

/** Shared frame for the Knowledge Base pages: one title and a tab strip with the four sections. */
export const KNOWLEDGE_TABS = [
  { to: '/knowledge/glossary', label: 'Term glossary' },
  { to: '/knowledge/about', label: 'About this Project' },
  { to: '/knowledge/tools', label: 'Tools & Frameworks' },
  { to: '/knowledge/code', label: 'Code explainer' },
];

export function KnowledgeLayout() {
  return (
    <>
      <PageHeader
        eyebrow="Knowledge Base"
        title="Learn this project"
        subtitle="Terms, scope, tools and the code, each checked against the repository. Choose a tab to move between them."
      />
      <nav className="tabbar" aria-label="Knowledge Base sections">
        {KNOWLEDGE_TABS.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            className={({ isActive }) => `tab ${isActive ? 'tab-active' : ''}`}
          >
            {t.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </>
  );
}
