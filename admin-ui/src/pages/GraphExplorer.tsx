import { Typography } from "antd";

interface Props {
  graphId: string;
}

export default function GraphExplorer({ graphId }: Props) {
  return (
    <div style={{ padding: 24 }}>
      <Typography.Text>Graph Explorer for {graphId}</Typography.Text>
    </div>
  );
}
