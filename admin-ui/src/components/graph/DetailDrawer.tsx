import { Descriptions, Tag, Typography } from "antd";

interface Props {
  data: Record<string, unknown> | null;
}

export default function DetailDrawer({ data }: Props) {
  const isEdge = data != null && "source" in data && "target" in data;
  const title = data?.label as string | undefined;
  const subtitle = isEdge ? "Relationship" : (data?.entityClass as string | undefined);
  const properties = (data?.properties as Record<string, unknown>) ?? {};

  return (
    <div
      data-testid="detail-panel"
      style={{
        width: 300,
        borderLeft: "1px solid #f0f0f0",
        padding: 16,
        overflow: "auto",
        background: "#fff",
      }}
    >
      {!data ? (
        <div style={{ color: "#999", textAlign: "center", marginTop: 40 }}>
          Hover over a node or edge to see details
        </div>
      ) : (
        <>
          <div style={{ marginBottom: 12 }}>
            <Typography.Text strong style={{ fontSize: 16 }}>{title}</Typography.Text>
            <br />
            <Tag color={isEdge ? "blue" : "green"}>{subtitle}</Tag>
          </div>
          {isEdge && (
            <Descriptions column={1} size="small" bordered style={{ marginBottom: 16 }}>
              <Descriptions.Item label="From">{data.source as string}</Descriptions.Item>
              <Descriptions.Item label="To">{data.target as string}</Descriptions.Item>
            </Descriptions>
          )}
          {Object.keys(properties).length > 0 && (
            <>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>Properties</Typography.Text>
              <Descriptions column={1} size="small" bordered style={{ marginTop: 8 }}>
                {Object.entries(properties).map(([key, val]) => (
                  <Descriptions.Item key={key} label={key}>
                    {typeof val === "object" ? JSON.stringify(val) : String(val)}
                  </Descriptions.Item>
                ))}
              </Descriptions>
            </>
          )}
          {!isEdge && (
            <Descriptions column={1} size="small" bordered style={{ marginTop: 16 }}>
              <Descriptions.Item label="ID">{data.id as string}</Descriptions.Item>
            </Descriptions>
          )}
        </>
      )}
    </div>
  );
}
