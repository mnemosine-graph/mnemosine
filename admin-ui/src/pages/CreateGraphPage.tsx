import { useState } from "react";
import { Card, Form, Input, Button, Typography, Alert, Divider } from "antd";
import { PlusOutlined } from "@ant-design/icons";
import { useAuth } from "../hooks/useAuth";
import type { CreateGraphRequest } from "../api/types";

interface FormValues {
  name: string;
  extraction_provider: string;
  extraction_base_url: string;
  extraction_model: string;
  extraction_api_key: string;
  embedding_provider: string;
  embedding_base_url: string;
  embedding_model: string;
  embedding_api_key: string;
}

export default function CreateGraphPage() {
  const { client } = useAuth();
  const [form] = Form.useForm<FormValues>();
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const handleSubmit = async (values: FormValues) => {
    if (!client) return;
    setLoading(true);
    setResult(null);
    const body: CreateGraphRequest = {
      name: values.name,
      llm_config: {
        extraction: {
          provider: values.extraction_provider,
          base_url: values.extraction_base_url,
          model: values.extraction_model,
          api_key: values.extraction_api_key,
        },
        embedding: {
          provider: values.embedding_provider,
          base_url: values.embedding_base_url,
          model: values.embedding_model,
          api_key: values.embedding_api_key,
        },
      },
    };
    try {
      const resp = await client.createGraph(body);
      setResult({ type: "success", message: `Graph created successfully (ID: ${resp.graph_id})` });
      form.resetFields();
    } catch (err) {
      setResult({ type: "error", message: String(err) });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ maxWidth: 640, margin: "40px auto", padding: "0 24px" }}>
      <Typography.Title level={3}>Create New Graph</Typography.Title>
      {result && (
        <Alert
          type={result.type}
          message={result.type === "success" ? "Graph created" : "Error"}
          description={result.message}
          showIcon
          closable
          onClose={() => setResult(null)}
          style={{ marginBottom: 24 }}
        />
      )}
      <Card>
        <Form form={form} layout="vertical" onFinish={handleSubmit}>
          <Form.Item label="Graph Name" name="name" rules={[{ required: true, message: "Graph name is required" }]}>
            <Input placeholder="e.g. medical-kg" />
          </Form.Item>

          <Divider orientation="left">Extraction LLM</Divider>
          <Form.Item label="Extraction Provider" name="extraction_provider" rules={[{ required: true }]}>
            <Input placeholder="openai" />
          </Form.Item>
          <Form.Item label="Extraction Base URL" name="extraction_base_url" rules={[{ required: true }]}>
            <Input placeholder="https://api.openai.com/v1" />
          </Form.Item>
          <Form.Item label="Extraction Model" name="extraction_model" rules={[{ required: true }]}>
            <Input placeholder="gpt-4o-mini" />
          </Form.Item>
          <Form.Item label="Extraction API Key" name="extraction_api_key" rules={[{ required: true }]}>
            <Input.Password placeholder="sk-..." />
          </Form.Item>

          <Divider orientation="left">Embedding LLM</Divider>
          <Form.Item label="Embedding Provider" name="embedding_provider" rules={[{ required: true }]}>
            <Input placeholder="openai" />
          </Form.Item>
          <Form.Item label="Embedding Base URL" name="embedding_base_url" rules={[{ required: true }]}>
            <Input placeholder="https://api.openai.com/v1" />
          </Form.Item>
          <Form.Item label="Embedding Model" name="embedding_model" rules={[{ required: true }]}>
            <Input placeholder="text-embedding-3-small" />
          </Form.Item>
          <Form.Item label="Embedding API Key" name="embedding_api_key" rules={[{ required: true }]}>
            <Input.Password placeholder="sk-..." />
          </Form.Item>

          <Form.Item>
            <Button type="primary" htmlType="submit" icon={<PlusOutlined />} loading={loading} block>
              Create Graph
            </Button>
          </Form.Item>
        </Form>
      </Card>
    </div>
  );
}
