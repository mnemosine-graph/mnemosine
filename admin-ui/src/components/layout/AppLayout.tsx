import { Layout, Select, Button, Typography } from "antd";
import { LogoutOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useAuth } from "../../hooks/useAuth";
import type { GraphSummary } from "../../api/types";

const { Header, Content } = Layout;

interface Props {
  children: React.ReactNode;
  selectedGraph: string | null;
  onGraphChange: (graphId: string) => void;
}

export default function AppLayout({ children, selectedGraph, onGraphChange }: Props) {
  const { client, logout } = useAuth();
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);

  useEffect(() => {
    client?.listGraphs().then(setGraphs).catch(console.error);
  }, [client]);

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header style={{ display: "flex", alignItems: "center", gap: 16, padding: "0 24px" }}>
        <Typography.Text strong style={{ color: "#fff", fontSize: 16 }}>
          Mnemosine
        </Typography.Text>
        <Select
          placeholder="Select graph"
          value={selectedGraph ?? undefined}
          onChange={onGraphChange}
          style={{ width: 300 }}
          options={graphs.map((g) => ({ label: g.name, value: g.id }))}
        />
        <div style={{ flex: 1 }} />
        <Button icon={<LogoutOutlined />} type="text" style={{ color: "#fff" }} onClick={logout}>
          Logout
        </Button>
      </Header>
      <Content style={{ padding: 0 }}>{children}</Content>
    </Layout>
  );
}
