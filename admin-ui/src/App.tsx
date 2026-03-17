import { useState, useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate, useNavigate } from "react-router-dom";
import { ConfigProvider } from "antd";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import LoginPage from "./pages/LoginPage";
import AppLayout from "./components/layout/AppLayout";
import GraphExplorer from "./pages/GraphExplorer";
import IngestionPage from "./pages/IngestionPage";
import OntologyPage from "./pages/OntologyPage";
import ApiKeysPage from "./pages/ApiKeysPage";
import RoleBindingsPage from "./pages/RoleBindingsPage";
import CreateGraphPage from "./pages/CreateGraphPage";
import DashboardPage from "./pages/DashboardPage";
import GlobalOverviewPage from "./pages/GlobalOverviewPage";
import type { GraphInfo } from "./api/types";

const ACCENT_COLOR = "#0d5e5e";

function AppContent() {
  const { apiKey, authType, client, login } = useAuth();
  const [selectedGraph, setSelectedGraph] = useState<string | null>(null);
  const [graphInfo, setGraphInfo] = useState<GraphInfo | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (!client || !selectedGraph) {
      setGraphInfo(null);
      return;
    }
    client.getGraphInfo(selectedGraph).then(setGraphInfo).catch(() => setGraphInfo(null));
  }, [client, selectedGraph]);

  if (!apiKey) {
    return <LoginPage onLogin={login} />;
  }

  const canWrite = graphInfo != null && ["writer", "admin", "master"].includes(graphInfo.role);
  const isMaster = authType === "master_key";

  const handleGraphSelect = (graphId: string) => {
    setSelectedGraph(graphId);
    navigate("/overview");
  };

  const selectGraphPrompt = (
    <div style={{ padding: 24, textAlign: "center", color: "#999", marginTop: 100 }}>
      Select a graph to start exploring
    </div>
  );

  return (
    <AppLayout
      selectedGraph={selectedGraph}
      onGraphChange={setSelectedGraph}
      canWrite={canWrite}
      authType={authType}
    >
      <Routes>
        {/* Admin routes — no graph required */}
        {isMaster && (
          <>
            <Route path="/api-keys" element={<ApiKeysPage />} />
            <Route path="/role-bindings" element={<RoleBindingsPage />} />
            <Route path="/create-graph" element={<CreateGraphPage />} />
          </>
        )}

        {/* Graph-scoped routes */}
        <Route
          path="/overview"
          element={
            selectedGraph
              ? <DashboardPage graphId={selectedGraph} />
              : <GlobalOverviewPage onGraphSelect={handleGraphSelect} isMaster={isMaster} />
          }
        />
        <Route
          path="/retrieval"
          element={selectedGraph ? <GraphExplorer graphId={selectedGraph} graphInfo={graphInfo} /> : selectGraphPrompt}
        />
        {canWrite && (
          <Route
            path="/ingestion"
            element={selectedGraph ? <IngestionPage graphId={selectedGraph} /> : selectGraphPrompt}
          />
        )}
        {isMaster && (
          <Route
            path="/ontology"
            element={selectedGraph ? <OntologyPage graphId={selectedGraph} /> : selectGraphPrompt}
          />
        )}

        <Route path="*" element={<Navigate to="/overview" replace />} />
      </Routes>
    </AppLayout>
  );
}

export default function App() {
  return (
    <BrowserRouter basename="/admin">
      <ConfigProvider theme={{ token: { colorPrimary: ACCENT_COLOR } }}>
        <AuthProvider>
          <AppContent />
        </AuthProvider>
      </ConfigProvider>
    </BrowserRouter>
  );
}
