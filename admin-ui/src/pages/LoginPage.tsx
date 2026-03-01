import { useState } from "react";
import { Input, Button, Card, Typography } from "antd";
import { KeyOutlined } from "@ant-design/icons";

interface Props {
  onLogin: (key: string) => void;
}

export default function LoginPage({ onLogin }: Props) {
  const [key, setKey] = useState("");

  const handleSubmit = () => {
    if (key.trim()) onLogin(key.trim());
  };

  return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: "100vh" }}>
      <Card style={{ width: 400 }}>
        <Typography.Title level={3} style={{ textAlign: "center" }}>
          Mnemosine Admin
        </Typography.Title>
        <Input
          prefix={<KeyOutlined />}
          placeholder="API Key"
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
