import { Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { OverviewPage } from './pages/OverviewPage';
import { ApiReferencePage } from './pages/ApiReferencePage';
import { KnowledgeLayout } from './pages/knowledge/KnowledgeLayout';
import { GlossaryPage } from './pages/knowledge/GlossaryPage';
import { AboutPage } from './pages/knowledge/AboutPage';
import { ToolsFrameworksPage } from './pages/knowledge/ToolsFrameworksPage';
import { CodeExplainerPage } from './pages/knowledge/CodeExplainerPage';
import { LearnPage } from './pages/LearnPage';
import { NotFoundPage } from './pages/NotFoundPage';

/** Route table. The left menu in AppShell links to these paths. */
export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<OverviewPage />} />
        <Route path="api" element={<ApiReferencePage />} />
        <Route path="knowledge" element={<KnowledgeLayout />}>
          <Route index element={<Navigate to="glossary" replace />} />
          <Route path="glossary" element={<GlossaryPage />} />
          <Route path="about" element={<AboutPage />} />
          <Route path="tools" element={<ToolsFrameworksPage />} />
          <Route path="code" element={<CodeExplainerPage />} />
        </Route>
        <Route path="learn" element={<LearnPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
