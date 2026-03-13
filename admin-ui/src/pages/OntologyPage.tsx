import { useState, useEffect, useCallback } from "react";
import { Button, Typography, Alert, Input, Space } from "antd";
import { EditOutlined, SaveOutlined, CloseOutlined, UploadOutlined } from "@ant-design/icons";
import { useAuth } from "../hooks/useAuth";

const { Title, Text } = Typography;

interface Props {
  graphId: string;
}

export default function OntologyPage({ graphId }: Props) {
  const { client } = useAuth();
  const [yamlContent, setYamlContent] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editValue, setEditValue] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchOntology = useCallback(async () => {
    if (!client) return;
    try {
      const data = await client.getOntology(graphId);
      setYamlContent(data.yaml_content);
      setUpdatedAt(data.updated_at);
      setNotFound(false);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("404")) {
        setNotFound(true);
        setYamlContent(null);
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  }, [client, graphId]);

  useEffect(() => {
    fetchOntology();
  }, [fetchOntology]);

  const handleEdit = () => {
    setEditing(true);
    setEditValue(yamlContent ?? "");
    setError(null);
  };

  const handleCancel = () => {
    setEditing(false);
    setEditValue("");
    setError(null);
  };

  const handleSave = async () => {
    if (!client) return;
    setSaving(true);
    setError(null);
    try {
      await client.uploadOntology(graphId, editValue);
      setEditing(false);
      fetchOntology();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ maxWidth: 900, margin: "0 auto", padding: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <div>
          <Title level={3} style={{ margin: 0 }}>Ontology</Title>
          {updatedAt && (
            <Text type="secondary" style={{ fontSize: 12 }}>
              Last updated: {new Date(updatedAt).toLocaleString()}
            </Text>
          )}
        </div>
        <Space>
          {!editing ? (
            <>
              <Button icon={<EditOutlined />} onClick={handleEdit}>
                Edit
              </Button>
              {notFound && (
                <Button type="primary" icon={<UploadOutlined />} onClick={handleEdit}>
                  Upload Ontology
                </Button>
              )}
            </>
          ) : (
            <>
              <Button icon={<CloseOutlined />} onClick={handleCancel}>
                Cancel
              </Button>
              <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={handleSave}>
                Save
              </Button>
            </>
          )}
        </Space>
      </div>

      {error && (
        <Alert type="error" showIcon closable onClose={() => setError(null)} message="Error" description={error} style={{ marginBottom: 16 }} />
      )}

      {loading ? (
        <div style={{ textAlign: "center", padding: 48, color: "#999" }}>Loading...</div>
      ) : editing ? (
        <Input.TextArea
          value={editValue}
          onChange={(e) => setEditValue(e.target.value)}
          autoSize={{ minRows: 15, maxRows: 40 }}
          style={{ fontFamily: "monospace", fontSize: 13 }}
        />
      ) : notFound ? (
        <Alert type="info" showIcon message="No ontology defined for this graph" description="Upload a YAML ontology to define entity classes and relation types." />
      ) : (
        <pre style={{ background: "#fafafa", padding: 16, borderRadius: 6, border: "1px solid #e8e8e8", whiteSpace: "pre-wrap", fontFamily: "monospace", fontSize: 13 }}>
          {yamlContent}
        </pre>
      )}
    </div>
  );
}
