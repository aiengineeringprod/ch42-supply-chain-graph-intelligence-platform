import { Route, Routes, useLocation } from 'react-router-dom';
import { Layout } from './components/Layout';
import { SessionProvider } from './api/session';
import { DashboardPage } from './pages/DashboardPage';
import { GraphExplorerPage } from './pages/GraphExplorerPage';
import { RiskWorkflowPage } from './pages/RiskWorkflowPage';
import { ImpactScenariosPage } from './pages/ImpactScenariosPage';
import { ApprovalsPage } from './pages/ApprovalsPage';
import { MitigationsPage } from './pages/MitigationsPage';
import { AuditPage } from './pages/AuditPage';
import { IngestionSearchPage } from './pages/IngestionSearchPage';
import { GlossaryPage } from './pages/kb/GlossaryPage';
import { AboutPage } from './pages/kb/AboutPage';
import { ToolsPage } from './pages/kb/ToolsPage';
import { ExplainCodePage } from './pages/kb/ExplainCodePage';
import { ApiReferencePage } from './pages/kb/ApiReferencePage';
import { CheckUnderstandingPage } from './pages/kb/CheckUnderstandingPage';

/** Routes are rendered inside a keyed wrapper so each navigation replays the CSS fade and slide. */
function AppRoutes() {
  const location = useLocation();
  return (
    <div key={location.pathname} className="page-transition">
      <Routes location={location}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/graph" element={<GraphExplorerPage />} />
        <Route path="/risk" element={<RiskWorkflowPage />} />
        <Route path="/impact" element={<ImpactScenariosPage />} />
        <Route path="/approvals" element={<ApprovalsPage />} />
        <Route path="/mitigations" element={<MitigationsPage />} />
        <Route path="/audit" element={<AuditPage />} />
        <Route path="/ingestion" element={<IngestionSearchPage />} />
        <Route path="/kb/glossary" element={<GlossaryPage />} />
        <Route path="/kb/about" element={<AboutPage />} />
        <Route path="/kb/tools" element={<ToolsPage />} />
        <Route path="/kb/code" element={<ExplainCodePage />} />
        <Route path="/kb/api" element={<ApiReferencePage />} />
        <Route path="/kb/check" element={<CheckUnderstandingPage />} />
        <Route path="*" element={<p role="alert">Page not found.</p>} />
      </Routes>
    </div>
  );
}

export function App() {
  return (
    <SessionProvider>
      <Layout>
        <AppRoutes />
      </Layout>
    </SessionProvider>
  );
}
