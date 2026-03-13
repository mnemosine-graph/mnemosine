import { useState, useEffect, useCallback } from "react";
import { Button, Table, Typography, Alert, Modal, Select, Tag, Popconfirm, message } from "antd";
import { PlusOutlined, DeleteOutlined } from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import { useAuth } from "../hooks/useAuth";
import type { RoleBinding, ApiKey, GraphSummary } from "../api/types";

const { Title } = Typography;

const ROLE_COLORS: Record<string, string> = {
  reader: "blue",
  writer: "green",
  admin: "red",
};

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString();
}

export default function RoleBindingsPage() {
  const { client } = useAuth();
  const [bindings, setBindings] = useState<RoleBinding[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKey[]>([]);
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [formApiKey, setFormApiKey] = useState<string | null>(null);
  const [formGraphId, setFormGraphId] = useState<string | null>(null);
  const [formRole, setFormRole] = useState<"reader" | "writer" | "admin">("reader");

  const fetchAll = useCallback(async () => {
    if (!client) return;
    try {
      const [bindingsData, keysData, graphsData] = await Promise.all([
        client.listRoleBindings(),
        client.listApiKeys(),
        client.listGraphs(),
      ]);
      setBindings(bindingsData);
      setApiKeys(keysData);
      setGraphs(graphsData);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  const handleCreate = async () => {
    if (!client || !formApiKey || !formGraphId) return;
    setCreating(true);
    try {
      await client.createRoleBinding({ api_key: formApiKey, graph_id: formGraphId, role: formRole });
      message.success("Role binding created");
      setModalOpen(false);
      resetForm();
      fetchAll();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (bindingId: string) => {
    if (!client) return;
    try {
      await client.deleteRoleBinding(bindingId);
      message.success("Role binding deleted");
      fetchAll();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    }
  };

  const resetForm = () => {
    setFormApiKey(null);
    setFormGraphId(null);
    setFormRole("reader");
  };

  // Build lookup maps for display
  const keyNameMap = Object.fromEntries(apiKeys.map((k) => [k.key, k.name]));
  const graphNameMap = Object.fromEntries(graphs.map((g) => [g.id, g.name]));

  const columns: ColumnsType<RoleBinding> = [
    {
      title: "API Key",
      dataIndex: "api_key",
      key: "api_key",
      render: (val: string) => keyNameMap[val] ? `${keyNameMap[val]} (${val.slice(0, 8)}...)` : val,
    },
    {
      title: "Graph",
      dataIndex: "graph_id",
      key: "graph_id",
      render: (val: string) => graphNameMap[val] ?? val,
    },
    {
      title: "Role",
      dataIndex: "role",
      key: "role",
      render: (val: string) => <Tag color={ROLE_COLORS[val] ?? "default"}>{val}</Tag>,
    },
    {
      title: "Created",
      dataIndex: "created_at",
      key: "created_at",
      render: (val: string) => formatDate(val),
    },
    {
      title: "Actions",
      key: "actions",
      render: (_: unknown, record: RoleBinding) => (
        <Popconfirm
          title="Delete this role binding?"
          onConfirm={() => handleDelete(record.id)}
          okText="Yes"
          cancelText="No"
        >
          <Button size="small" danger icon={<DeleteOutlined />}>
            Delete
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto", padding: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>Role Bindings</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
          Create Role Binding
        </Button>
      </div>

      {error && (
        <Alert type="error" showIcon closable message="Failed to load role bindings" description={error} style={{ marginBottom: 16 }} />
      )}

      <Table<RoleBinding>
        columns={columns}
        dataSource={bindings}
        rowKey="id"
        loading={loading}
        pagination={{ pageSize: 20 }}
      />

      <Modal
        title="Create Role Binding"
        open={modalOpen}
        onOk={handleCreate}
        onCancel={() => { setModalOpen(false); resetForm(); }}
        confirmLoading={creating}
        okButtonProps={{ disabled: !formApiKey || !formGraphId }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div>
            <label>API Key</label>
            <Select
              placeholder="Select API key"
              value={formApiKey}
              onChange={setFormApiKey}
              style={{ width: "100%" }}
              options={apiKeys.map((k) => ({ label: `${k.name} (${k.key.slice(0, 8)}...)`, value: k.key }))}
            />
          </div>
          <div>
            <label>Graph</label>
            <Select
              placeholder="Select graph"
              value={formGraphId}
              onChange={setFormGraphId}
              style={{ width: "100%" }}
              options={graphs.map((g) => ({ label: g.name, value: g.id }))}
            />
          </div>
          <div>
            <label>Role</label>
            <Select
              value={formRole}
              onChange={setFormRole}
              style={{ width: "100%" }}
              options={[
                { label: "Reader", value: "reader" },
                { label: "Writer", value: "writer" },
                { label: "Admin", value: "admin" },
              ]}
            />
          </div>
        </div>
      </Modal>
    </div>
  );
}
