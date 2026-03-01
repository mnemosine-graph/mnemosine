import { Drawer, Descriptions, Tag, Typography } from "antd";

interface Props {
  data: Record<string, unknown> | null;
  onClose: () => void;
}

export default function DetailDrawer({ data, onClose }: Props) {
  if (!data) return null;

  const isEdge = "source" in data && "target" in data;
  const title = data.label as string;
  const subtitle = isEdge ? "Relationship" : (data.entityClass as string);
  const properties = (data.properties as Record<string, unknown>) ?? {};

  return (
    <Drawer
      title={
        <div>
          <Typography.Text strong>{title}</Typography.Text>
          <br />
          <Tag color={isEdge ? "blue" : "green"}>{subtitle}</Tag>
        </div>
      }
      open={!!data}
      onClose={onClose}
      width={360}
    >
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
    </Drawer>
  );
}
