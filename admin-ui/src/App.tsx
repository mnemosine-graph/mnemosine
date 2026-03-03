import { useState } from "react";
import { ConfigProvider } from "antd";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import LoginPage from "./pages/LoginPage";
import AppLayout from "./components/layout/AppLayout";
import GraphExplorer from "./pages/GraphExplorer";

const ACCENT_COLOR = "#0d5e5e";

function AppContent() {
  const { apiKey, login } = useAuth();
  const [selectedGraph, setSelectedGraph] = useState<string | null>(null);

  if (!apiKey) {
    return <LoginPage onLogin={login} />;
  }

  return (
    <AppLayout selectedGraph={selectedGraph} onGraphChange={setSelectedGraph}>
      {selectedGraph ? (
        <GraphExplorer graphId={selectedGraph} />
      ) : (
        <div style={{ padding: 24, textAlign: "center", color: "#999", marginTop: 100 }}>
          Select a graph to start exploring
        </div>
      )}
    </AppLayout>
  );
}

export default function App() {
  return (
    <ConfigProvider theme={{ token: { colorPrimary: ACCENT_COLOR } }}>
      <AuthProvider>
        <AppContent />
      </AuthProvider>
    </ConfigProvider>
  );
}
