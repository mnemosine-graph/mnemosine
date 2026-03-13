import { useState, useEffect, useCallback } from "react";
import { Button, Table, Typography, Alert, Modal, Input, Popconfirm, message } from "antd";
import { PlusOutlined, DeleteOutlined } from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import { useAuth } from "../hooks/useAuth";
import type { ApiKey } from "../api/types";

const { Title, Text } = Typography;

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString();
}

export default function ApiKeysPage() {
  const { client } = useAuth();
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [creating, setCreating] = useState(false);
  const [createdKey, setCreatedKey] = useState<string | null>(null);

  const fetchKeys = useCallback(async () => {
    if (!client) return;
    try {
      const data = await client.listApiKeys();
      setKeys(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    fetchKeys();
  }, [fetchKeys]);

  const handleCreate = async () => {
    if (!client || !newName.trim()) return;
    setCreating(true);
    try {
      const result = await client.createApiKey(newName.trim());
      setCreatedKey(result.key);
      setModalOpen(false);
      setNewName("");
      fetchKeys();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async (key: string) => {
    if (!client) return;
    try {
      await client.revokeApiKey(key);
      message.success("API key revoked");
      fetchKeys();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    }
  };

  const columns: ColumnsType<ApiKey> = [
    { title: "Name", dataIndex: "name", key: "name" },
    {
      title: "Key",
      dataIndex: "key",
      key: "key",
      render: (val: string) => <Text code copyable>{val}</Text>,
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
      render: (_: unknown, record: ApiKey) => (
        <Popconfirm
          title="Revoke this API key?"
          description="This action cannot be undone. All role bindings using this key will stop working."
          onConfirm={() => handleRevoke(record.key)}
          okText="Yes"
          cancelText="No"
        >
          <Button size="small" danger icon={<DeleteOutlined />}>
            Revoke
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1000, margin: "0 auto", padding: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>API Keys</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
          Create API Key
        </Button>
      </div>

      {error && (
        <Alert type="error" showIcon closable message="Failed to load API keys" description={error} style={{ marginBottom: 16 }} />
      )}

      {createdKey && (
        <Alert
          type="success"
          showIcon
          closable
          onClose={() => setCreatedKey(null)}
          message="API key created"
          description={
            <div>
              <Text>Save this key — it will not be shown again in this format:</Text>
              <div style={{ marginTop: 8 }}>
                <Text code copyable>{createdKey}</Text>
              </div>
            </div>
          }
          style={{ marginBottom: 16 }}
        />
      )}

      <Table<ApiKey>
        columns={columns}
        dataSource={keys}
        rowKey="key"
        loading={loading}
        pagination={{ pageSize: 20 }}
      />

      <Modal
        title="Create API Key"
        open={modalOpen}
        onOk={handleCreate}
        onCancel={() => { setModalOpen(false); setNewName(""); }}
        confirmLoading={creating}
        okButtonProps={{ disabled: !newName.trim() }}
      >
        <Input
          placeholder="Key name (e.g. Production, Staging)"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onPressEnter={handleCreate}
        />
      </Modal>
    </div>
  );
}
