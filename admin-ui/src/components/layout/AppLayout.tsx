import { Layout, Select, Button, Segmented, Avatar, Dropdown } from "antd";
import { LogoutOutlined, UserOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import type { AuthType } from "../../api/client";
import type { GraphSummary } from "../../api/types";

const { Header, Content } = Layout;

interface Props {
  children: React.ReactNode;
  selectedGraph: string | null;
  onGraphChange: (graphId: string) => void;
  canWrite: boolean;
  authType: AuthType;
}

export default function AppLayout({ children, selectedGraph, onGraphChange, canWrite, authType }: Props) {
  const { client, logout, isJwtAuth } = useAuth();
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    client?.listGraphs().then(setGraphs).catch(console.error);
  }, [client]);

  const isMaster = authType === "master_key";

  // Determine current page from pathname
  const pathname = location.pathname;
  let currentPage = "overview";
  if (pathname.startsWith("/retrieval")) currentPage = "retrieval";
  else if (pathname.startsWith("/ingestion")) currentPage = "ingestion";
  else if (pathname.startsWith("/ontology")) currentPage = "ontology";
  else if (pathname.startsWith("/api-keys")) currentPage = "api-keys";
  else if (pathname.startsWith("/role-bindings")) currentPage = "role-bindings";
  else if (pathname.startsWith("/create-graph")) currentPage = "create-graph";

  // Graph-scoped nav options
  const graphNavOptions: { label: React.ReactNode; value: string }[] = [
    { label: <span data-testid="nav-tab-overview">Overview</span>, value: "overview" },
    { label: <span data-testid="nav-tab-retrieval">Retrieval</span>, value: "retrieval" },
  ];
  if (canWrite) {
    graphNavOptions.push({ label: <span data-testid="nav-tab-ingestion">Ingestion</span>, value: "ingestion" });
  }
  if (isMaster && selectedGraph) {
    graphNavOptions.push({ label: <span data-testid="nav-tab-ontology">Ontology</span>, value: "ontology" });
  }

  // Admin nav options (master_key only)
  const adminNavOptions = isMaster
    ? [
        { label: <span data-testid="nav-tab-create-graph">Create Graph</span>, value: "create-graph" },
        { label: <span data-testid="nav-tab-api-keys">API Keys</span>, value: "api-keys" },
        { label: <span data-testid="nav-tab-role-bindings">Role Bindings</span>, value: "role-bindings" },
      ]
    : [];

  const isAdminPage = ["api-keys", "role-bindings", "create-graph"].includes(currentPage);
  const isGraphPage = !isAdminPage;

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header style={{ display: "flex", alignItems: "center", gap: 16, padding: "0 24px", background: "#f0f0f0", borderBottom: "1px solid #e0e0e0" }}>
        <img src="/admin/logo-only.png" alt="Mnemosine" style={{ height: 32 }} />
        <Select
          placeholder="Select graph"
          value={selectedGraph ?? undefined}
          onChange={onGraphChange}
          style={{ width: 300 }}
          data-testid="ingestion-graph-selector"
          options={graphs.map((g) => ({ label: <span data-testid={`ingestion-graph-option-${g.id}`}>{g.name}</span>, value: g.id }))}
        />
        {selectedGraph && (
          <Segmented
            options={graphNavOptions}
            value={isGraphPage ? currentPage : undefined}
            onChange={(val) => navigate(`/${val}`)}
          />
        )}
        <div style={{ flex: 1 }} />
        {adminNavOptions.length > 0 && (
          <Segmented
            options={adminNavOptions}
            value={isAdminPage ? currentPage : undefined}
            onChange={(val) => navigate(`/${val}`)}
          />
        )}
        {isJwtAuth ? (
          <Dropdown
            menu={{
              items: [
                { key: "me", label: "Account", onClick: () => navigate("/me") },
                { key: "logout", label: "Logout", danger: true, onClick: logout },
              ],
            }}
          >
            <Avatar icon={<UserOutlined />} style={{ cursor: "pointer" }} />
          </Dropdown>
        ) : (
          <Button icon={<LogoutOutlined />} type="text" style={{ color: "#555" }} onClick={logout}>
            Logout
          </Button>
        )}
      </Header>
      <Content style={{ padding: 0 }}>{children}</Content>
    </Layout>
  );
}
