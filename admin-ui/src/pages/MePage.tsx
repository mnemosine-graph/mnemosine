import { useEffect, useState } from "react";
import {
  Avatar,
  Button,
  Card,
  Col,
  Divider,
  Form,
  Input,
  message,
  Popconfirm,
  Progress,
  Row,
  Space,
  Tag,
  Typography,
} from "antd";
import { UserOutlined } from "@ant-design/icons";
import { useAuth } from "../hooks/useAuth";
import type { LLMConfig, LLMConfigMasked, UserProfile } from "../api/types";

const { Title, Text } = Typography;

export default function MePage() {
  const { client, logout } = useAuth();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [llmConfig, setLlmConfig] = useState<LLMConfigMasked | null>(null);
  const [llmForm] = Form.useForm();
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!client) return;
    Promise.all([
      client.getMe(),
      client.getLlmConfig().catch(() => null),
    ])
      .then(([p, l]) => {
        setProfile(p);
        setLlmConfig(l);
        if (l) {
          llmForm.setFieldsValue({
            extraction_provider: l.extraction.provider,
            extraction_base_url: l.extraction.base_url,
            extraction_model: l.extraction.model,
            embedding_provider: l.embedding.provider,
            embedding_base_url: l.embedding.base_url,
            embedding_model: l.embedding.model,
          });
        }
      })
      .finally(() => setLoading(false));
  }, [client, llmForm]);

  const handleSaveLlm = async (values: Record<string, string>) => {
    if (!client) return;
    const config: LLMConfig = {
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
    };
    const saved = await client.putLlmConfig(config);
    setLlmConfig(saved);
    void message.success("LLM config salvata");
  };

  const handleDeleteAccount = async () => {
    if (!client) return;
    await client.deleteMe();
    void message.info("Account in fase di eliminazione");
    logout();
  };

  if (loading || !profile) return null;

  const { limits } = profile;

  return (
    <div style={{ padding: 24, maxWidth: 700, margin: "0 auto" }}>
      <Space direction="vertical" size="large" style={{ width: "100%" }}>
        {/* Profile */}
        <Card>
          <Space align="center" size="middle">
            <Avatar size={64} src={profile.avatar_url ?? undefined} icon={<UserOutlined />} />
            <div>
              <Title level={4} style={{ margin: 0 }}>
                {profile.display_name ?? profile.email}
              </Title>
              <Text type="secondary">{profile.email}</Text>
              <div>
                <Tag color="blue" style={{ marginTop: 4 }}>
                  {profile.tier.toUpperCase()}
                </Tag>
              </div>
            </div>
          </Space>
        </Card>

        {/* Limits */}
        <Card title="Utilizzo">
          <Row gutter={[16, 16]}>
            <Col span={24}>
              <Text>
                Graph ({limits.graphs_used} / {limits.max_graphs})
              </Text>
              <Progress
                percent={Math.round((limits.graphs_used / limits.max_graphs) * 100)}
                size="small"
              />
            </Col>
            <Col span={24}>
              <Text>
                API Key ({limits.api_keys_used} / {limits.max_api_keys})
              </Text>
              <Progress
                percent={Math.round((limits.api_keys_used / limits.max_api_keys) * 100)}
                size="small"
              />
            </Col>
            <Col span={24}>
              <Text>
                Ingestion job questo mese ({limits.ingestion_jobs_this_month} /{" "}
                {limits.max_ingestion_jobs_per_month})
              </Text>
              <Progress
                percent={Math.round(
                  (limits.ingestion_jobs_this_month / limits.max_ingestion_jobs_per_month) * 100,
                )}
                size="small"
              />
            </Col>
          </Row>
        </Card>

        {/* BYOK LLM Config */}
        <Card title="LLM Provider (BYOK)">
          <Text type="secondary" style={{ display: "block", marginBottom: 16 }}>
            Questa configurazione viene usata automaticamente quando crei un nuovo graph. Puoi
            sovrascriverla per singolo graph.
          </Text>
          <Form form={llmForm} layout="vertical" onFinish={handleSaveLlm}>
            <Divider>Extraction</Divider>
            <Row gutter={12}>
              <Col span={8}>
                <Form.Item name="extraction_provider" label="Provider">
                  <Input placeholder="openai" />
                </Form.Item>
              </Col>
              <Col span={16}>
                <Form.Item name="extraction_base_url" label="Base URL">
                  <Input placeholder="https://api.openai.com/v1" />
                </Form.Item>
              </Col>
            </Row>
            <Row gutter={12}>
              <Col span={12}>
                <Form.Item name="extraction_model" label="Model">
                  <Input placeholder="gpt-4o-mini" />
                </Form.Item>
              </Col>
              <Col span={12}>
                <Form.Item name="extraction_api_key" label="API Key">
                  <Input.Password
                    placeholder={llmConfig ? "Lascia vuoto per mantenere" : "sk-..."}
                  />
                </Form.Item>
              </Col>
            </Row>

            <Divider>Embedding</Divider>
            <Row gutter={12}>
              <Col span={8}>
                <Form.Item name="embedding_provider" label="Provider">
                  <Input placeholder="openai" />
                </Form.Item>
              </Col>
              <Col span={16}>
                <Form.Item name="embedding_base_url" label="Base URL">
                  <Input placeholder="https://api.openai.com/v1" />
                </Form.Item>
              </Col>
            </Row>
            <Row gutter={12}>
              <Col span={12}>
                <Form.Item name="embedding_model" label="Model">
                  <Input placeholder="text-embedding-3-small" />
                </Form.Item>
              </Col>
              <Col span={12}>
                <Form.Item name="embedding_api_key" label="API Key">
                  <Input.Password
                    placeholder={llmConfig ? "Lascia vuoto per mantenere" : "sk-..."}
                  />
                </Form.Item>
              </Col>
            </Row>

            <Button type="primary" htmlType="submit">
              Salva
            </Button>
          </Form>
        </Card>

        {/* Danger zone */}
        <Card title="Zona pericolosa" style={{ borderColor: "#991b1b" }}>
          <Popconfirm
            title="Eliminare l'account?"
            description="Tutti i graph e le API key saranno eliminati definitivamente."
            onConfirm={handleDeleteAccount}
            okText="Sì, elimina"
            cancelText="Annulla"
            okButtonProps={{ danger: true }}
          >
            <Button danger>Elimina account</Button>
          </Popconfirm>
        </Card>
      </Space>
    </div>
  );
}
