import { useState, useEffect, useCallback } from "react";
import { Tabs, Table, message, Spin } from "antd";
import type { ElementDefinition } from "cytoscape";
import { useAuth } from "../hooks/useAuth";
import type { QueryRequest, GraphSchema, CypherQueryResponse } from "../api/types";
import TextQueryPanel from "../components/query/TextQueryPanel";
import CypherEditor from "../components/query/CypherEditor";
import CytoscapeViewer from "../components/graph/CytoscapeViewer";
import DetailDrawer from "../components/graph/DetailDrawer";
import { subgraphToElements, cypherRowsToElements } from "../components/graph/graph-utils";

interface Props {
  graphId: string;
}

export default function GraphExplorer({ graphId }: Props) {
  const { client } = useAuth();
  const [elements, setElements] = useState<ElementDefinition[]>([]);
  const [scalarRows, setScalarRows] = useState<Record<string, unknown>[]>([]);
  const [scalarColumns, setScalarColumns] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [layout, setLayout] = useState("cose");
  const [selected, setSelected] = useState<Record<string, unknown> | null>(null);
  const [schema, setSchema] = useState<GraphSchema | null>(null);

  useEffect(() => {
    client?.getSchema(graphId).then(setSchema).catch(() => {});
  }, [client, graphId]);

  const handleTextQuery = useCallback(
    async (req: QueryRequest) => {
      if (!client) return;
      setLoading(true);
      setScalarRows([]);
      try {
        const resp = await client.query(graphId, req);
        if (resp.subgraph && typeof resp.subgraph === "object") {
          const sub = resp.subgraph as { entities: []; relations: [] };
          setElements(subgraphToElements(sub));
        } else {
          setElements([]);
        }
      } catch (err) {
        message.error(String(err));
      } finally {
        setLoading(false);
      }
    },
    [client, graphId],
  );

  const handleCypherQuery = useCallback(
    async (cypher: string) => {
      if (!client) return;
      setLoading(true);
      try {
        const resp: CypherQueryResponse = await client.cypherQuery(graphId, {
          cypher,
          output_format: "json",
        });
        const { nodes, edges, scalarRows: sRows } = cypherRowsToElements(resp.rows);
        if (nodes.length > 0 || edges.length > 0) {
          setElements([...nodes, ...edges]);
          setScalarRows(sRows);
        } else {
          setElements([]);
          setScalarRows(resp.rows);
        }
        setScalarColumns(resp.columns);
      } catch (err) {
        message.error(String(err));
      } finally {
        setLoading(false);
      }
    },
    [client, graphId],
  );

  const queryTabs = [
    {
      key: "text",
      label: "Text Query",
      children: <TextQueryPanel onSubmit={handleTextQuery} loading={loading} />,
    },
    {
      key: "cypher",
      label: "Cypher",
      children: <CypherEditor schema={schema} onSubmit={handleCypherQuery} loading={loading} />,
    },
  ];

  const tableColumns = scalarColumns.map((col) => ({
    title: col,
    dataIndex: col,
    key: col,
    render: (val: unknown) => (typeof val === "object" ? JSON.stringify(val) : String(val ?? "")),
  }));

  return (
    <div style={{ display: "flex", height: "calc(100vh - 64px)" }}>
      {/* Left panel */}
      <div style={{ width: 320, padding: 16, borderRight: "1px solid #f0f0f0", overflow: "auto" }}>
        <Tabs items={queryTabs} size="small" />
      </div>

      {/* Main canvas */}
      <div style={{ flex: 1, position: "relative" }}>
        <Spin spinning={loading} style={{ position: "absolute", top: "50%", left: "50%", zIndex: 10 }}>
          <div />
        </Spin>
        {elements.length > 0 ? (
          <CytoscapeViewer
            elements={elements}
            layout={layout}
            onLayoutChange={setLayout}
            onSelect={setSelected}
          />
        ) : (
          !loading && (
            <div style={{ display: "flex", justifyContent: "center", alignItems: "center", height: "100%", color: "#999" }}>
              Run a query to see the graph
            </div>
          )
        )}

        {/* Scalar results table */}
        {scalarRows.length > 0 && (
          <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, maxHeight: "40%", overflow: "auto", background: "#fff", borderTop: "1px solid #f0f0f0" }}>
            <Table
              dataSource={scalarRows.map((r, i) => ({ ...r, key: i }))}
              columns={tableColumns}
              size="small"
              pagination={{ pageSize: 20 }}
            />
          </div>
        )}
      </div>

      {/* Detail drawer */}
      <DetailDrawer data={selected} onClose={() => setSelected(null)} />
    </div>
  );
}
