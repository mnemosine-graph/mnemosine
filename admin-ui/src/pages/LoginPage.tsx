import { useState } from "react";
import { Input, Button, Card, Typography, Segmented } from "antd";
import { KeyOutlined } from "@ant-design/icons";
import type { AuthType } from "../api/client";

interface Props {
  onLogin: (key: string, authType: AuthType) => void;
}

export default function LoginPage({ onLogin }: Props) {
  const [authType, setAuthType] = useState<AuthType>("api_key");
  const [key, setKey] = useState("");

  const handleSubmit = () => {
    if (key.trim()) onLogin(key.trim(), authType);
  };

  const placeholder = authType === "api_key" ? "API Key" : "Master Key";

  return (
    <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", alignItems: "center", minHeight: "100vh" }}>
      <img src="/admin/logo.png" alt="Mnemosine" style={{ height: 120, marginBottom: 32 }} />
      <Card style={{ width: 400 }}>
        <Typography.Title level={3} style={{ textAlign: "center" }}>
          Mnemosine Admin
        </Typography.Title>
        <Segmented
          block
          options={[
            { label: "API Key", value: "api_key" },
            { label: "Master Key", value: "master_key" },
          ]}
          value={authType}
          onChange={(val) => {
            setAuthType(val as AuthType);
            setKey("");
          }}
          style={{ marginBottom: 16 }}
        />
        <Input
          prefix={<KeyOutlined />}
          placeholder={placeholder}
          value={key}
          onChange={(e) => setKey(e.target.value)}
          onPressEnter={handleSubmit}
          style={{ marginBottom: 16 }}
        />
        <Button type="primary" block disabled={!key.trim()} onClick={handleSubmit}>
          Login
        </Button>
      </Card>
    </div>
  );
}
