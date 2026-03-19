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
import MePage from "./pages/MePage";
import type { GraphInfo } from "./api/types";

const ACCENT_COLOR = "#0d5e5e";

function OAuthCallbackPage() {
  const { loginWithJwt } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const otp = params.get("otp");
    if (!otp) {
      navigate("/", { replace: true });
      return;
    }
    // Exchange OTP for JWT — OTP is single-use and expires in 30s.
    // The JWT never appeared in the browser URL (OTP pattern).
    fetch("/auth/token", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ otp }),
    })
      .then((r) => r.json())
      .then((data: { access_token?: string }) => {
        if (data.access_token) {
          loginWithJwt(data.access_token);
          navigate("/overview", { replace: true });
        } else {
          navigate("/?error=auth_failed", { replace: true });
        }
      })
      .catch(() => navigate("/?error=auth_failed", { replace: true }));
  }, [loginWithJwt, navigate]);

  return (
    <div style={{ color: "#fff", padding: 48, textAlign: "center" }}>
      Accesso in corso...
    </div>
  );
}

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
    return (
      <Routes>
        <Route path="/auth/callback" element={<OAuthCallbackPage />} />
        <Route path="*" element={<LoginPage onLogin={login} />} />
      </Routes>
    );
  }

  const canWrite = graphInfo != null && ["writer", "admin", "master"].includes(graphInfo.role);
  const isMaster = authType === "master_key";
  const isJwtAuth = authType === "jwt";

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
        {/* JWT user profile route */}
        {isJwtAuth && <Route path="/me" element={<MePage />} />}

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
