import { useState } from "react";
import { Input, Select, InputNumber, Button, Space, Typography } from "antd";
import { SearchOutlined } from "@ant-design/icons";
import type { QueryRequest } from "../../api/types";

const STRATEGIES = [
  { label: "Hybrid (default)", value: "hybrid" },
  { label: "K-Hop", value: "khop" },
  { label: "PCST", value: "pcst" },
];

interface Props {
  onSubmit: (req: QueryRequest) => void;
  loading: boolean;
}

export default function TextQueryPanel({ onSubmit, loading }: Props) {
  const [query, setQuery] = useState("");
  const [strategy, setStrategy] = useState<"khop" | "hybrid" | "pcst">("hybrid");
  const [maxHops, setMaxHops] = useState(2);
  const [topK, setTopK] = useState(10);

  const handleSubmit = () => {
    if (!query.trim()) return;
    onSubmit({
      query: query.trim(),
      strategy,
      options: { max_hops: maxHops, top_k: topK },
      generate: false,
      output_format: "json",
    });
  };

  return (
    <Space direction="vertical" style={{ width: "100%" }} size="middle">
      <Input.TextArea
        placeholder="Enter your query..."
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        rows={3}
        onPressEnter={(e) => {
          if (!e.shiftKey) {
            e.preventDefault();
            handleSubmit();
          }
        }}
      />
      <div>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>Strategy</Typography.Text>
        <Select
          value={strategy}
          onChange={setStrategy}
          options={STRATEGIES}
          style={{ width: "100%" }}
          size="small"
        />
      </div>
      <Space>
        <div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>Max hops</Typography.Text>
          <InputNumber min={1} max={5} value={maxHops} onChange={(v) => setMaxHops(v ?? 2)} size="small" />
        </div>
        <div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>Top K</Typography.Text>
          <InputNumber min={1} max={50} value={topK} onChange={(v) => setTopK(v ?? 10)} size="small" />
        </div>
      </Space>
      <Button
        type="primary"
        icon={<SearchOutlined />}
        block
        onClick={handleSubmit}
        loading={loading}
        disabled={loading || !query.trim()}
      >
        {loading ? "Running..." : "Run Query"}
      </Button>
    </Space>
  );
}
