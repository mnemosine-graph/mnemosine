import { Layout, Select, Button, Segmented } from "antd";
import { LogoutOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import type { GraphSummary } from "../../api/types";

const { Header, Content } = Layout;

interface Props {
  children: React.ReactNode;
  selectedGraph: string | null;
  onGraphChange: (graphId: string) => void;
  canWrite: boolean;
}

export default function AppLayout({ children, selectedGraph, onGraphChange, canWrite }: Props) {
  const { client, logout } = useAuth();
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    client?.listGraphs().then(setGraphs).catch(console.error);
  }, [client]);

  const currentPage = location.pathname.startsWith("/ingestion") ? "ingestion" : "retrieval";

  const navOptions = canWrite
    ? [
        { label: <span data-testid="nav-tab-retrieval">Retrieval</span>, value: "retrieval" },
        { label: <span data-testid="nav-tab-ingestion">Ingestion</span>, value: "ingestion" },
      ]
    : [{ label: <span data-testid="nav-tab-retrieval">Retrieval</span>, value: "retrieval" }];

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
            options={navOptions}
            value={currentPage}
            onChange={(val) => navigate(`/${val}`)}
          />
        )}
        <div style={{ flex: 1 }} />
        <Button icon={<LogoutOutlined />} type="text" style={{ color: "#555" }} onClick={logout}>
          Logout
        </Button>
      </Header>
      <Content style={{ padding: 0 }}>{children}</Content>
    </Layout>
  );
}
