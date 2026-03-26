import { useState } from "react";
import { Button, Card, Divider, Input, Space, Typography } from "antd";
import { GithubOutlined, GoogleOutlined } from "@ant-design/icons";
import type { AuthType } from "../api/client";

const { Title, Text } = Typography;

interface Props {
  onLogin: (key: string, authType: AuthType) => void;
}

export default function LoginPage({ onLogin }: Props) {
  const [legacyKey, setLegacyKey] = useState("");
  const [legacyType, setLegacyType] = useState<AuthType>("master_key");

  const handleOAuth = async (provider: "google" | "github") => {
    // fastapi-users returns {"authorization_url": "..."} — fetch it then redirect.
    // The backend completes OAuth at /auth/{provider}/callback, mints a JWT,
    // wraps it in a short-lived Redis OTP, and redirects to /admin/auth/callback?otp=...
    // The SPA then exchanges the OTP for a JWT via POST /auth/token.
    try {
      const resp = await fetch(`/auth/${provider}/authorize`);
      const { authorization_url } = await resp.json() as { authorization_url: string };
      window.location.href = authorization_url;
    } catch {
      // ignore — user stays on login page
    }
  };

  return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: "100vh", background: "#0a0a0f" }}>
      <Card style={{ width: 400, background: "#111827", border: "1px solid #1f2937" }}>
        <Space direction="vertical" size="large" style={{ width: "100%" }}>
          <Title level={3} style={{ color: "#fff", textAlign: "center", margin: 0 }}>
            Mnemosine
          </Title>

          <Space direction="vertical" size="middle" style={{ width: "100%" }}>
            <Button
              size="large"
              icon={<GoogleOutlined />}
              block
              onClick={() => handleOAuth("google")}
              style={{ background: "#1f2937", color: "#fff", border: "1px solid #374151" }}
            >
              Continua con Google
            </Button>
            <Button
              size="large"
              icon={<GithubOutlined />}
              block
              onClick={() => handleOAuth("github")}
              style={{ background: "#1f2937", color: "#fff", border: "1px solid #374151" }}
            >
              Continua con GitHub
            </Button>
          </Space>

          <Divider style={{ color: "#4b5563", borderColor: "#1f2937" }}>
            <Text style={{ color: "#6b7280", fontSize: 12 }}>oppure accedi con chiave</Text>
          </Divider>

          <Space.Compact style={{ width: "100%" }}>
            <Button
              style={{ width: 110, background: legacyType === "master_key" ? "#0d5e5e" : "#1f2937", color: "#fff", border: "1px solid #374151" }}
              onClick={() => setLegacyType("master_key")}
            >
              Master Key
            </Button>
            <Button
              style={{ width: 110, background: legacyType === "api_key" ? "#0d5e5e" : "#1f2937", color: "#fff", border: "1px solid #374151" }}
              onClick={() => setLegacyType("api_key")}
            >
              API Key
            </Button>
          </Space.Compact>
          <Space.Compact style={{ width: "100%" }}>
            <Input.Password
              placeholder={legacyType === "master_key" ? "Master key..." : "API key..."}
              value={legacyKey}
              onChange={(e) => setLegacyKey(e.target.value)}
              onPressEnter={() => legacyKey && onLogin(legacyKey, legacyType)}
              style={{ background: "#1f2937", color: "#fff", border: "1px solid #374151" }}
            />
            <Button
              type="primary"
              onClick={() => legacyKey && onLogin(legacyKey, legacyType)}
              disabled={!legacyKey}
            >
              Accedi
            </Button>
          </Space.Compact>
        </Space>
      </Card>
    </div>
  );
}
