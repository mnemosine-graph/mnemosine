import { useState, useEffect, useCallback, useMemo } from "react";
import { Tabs, Table, Tag, Typography, message, Spin, Select, Button } from "antd";
import { DeleteOutlined } from "@ant-design/icons";
import Graph from "graphology";
import { useAuth } from "../hooks/useAuth";
import type { QueryRequest, GraphInfo, CypherQueryResponse } from "../api/types";
import TextQueryPanel from "../components/query/TextQueryPanel";
import CypherEditor from "../components/query/CypherEditor";
import SigmaViewer, { getQueryHistory, pushQueryHistory, clearQueryHistory } from "../components/graph/SigmaViewer";
import DetailDrawer from "../components/graph/DetailDrawer";
import { subgraphToGraph, cypherRowsToGraph, classColor } from "../components/graph/graph-utils";

interface Props {
  graphId: string;
  graphInfo: GraphInfo | null;
}

export default function GraphExplorer({ graphId, graphInfo }: Props) {
  const { client } = useAuth();
  const [graph, setGraph] = useState<Graph | null>(null);
  const [scalarRows, setScalarRows] = useState<Record<string, unknown>[]>([]);
  const [scalarColumns, setScalarColumns] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<Record<string, unknown> | null>(null);
  const [currentQuery, setCurrentQuery] = useState<string | null>(null);
  const [historyVersion, setHistoryVersion] = useState(0);

  const queryHistory = useMemo(() => getQueryHistory(), [currentQuery, historyVersion]);

  useEffect(() => {
    if (currentQuery) pushQueryHistory(currentQuery);
  }, [currentQuery]);

  const handleClearHistory = useCallback(() => {
    clearQueryHistory();
    setHistoryVersion((v) => v + 1);
  }, []);

  const handleTextQuery = useCallback(
    async (req: QueryRequest) => {
      if (!client) return;
      setLoading(true);
      setScalarRows([]);
      setCurrentQuery(req.query);
      try {
        const resp = await client.query(graphId, req);
        if (resp.subgraph && typeof resp.subgraph === "object") {
          const sub = resp.subgraph as { entities: []; relations: [] };
          setGraph(subgraphToGraph(sub));
        } else {
          setGraph(null);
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
      setCurrentQuery(cypher);
      try {
        const resp: CypherQueryResponse = await client.cypherQuery(graphId, {
          cypher,
          output_format: "json",
        });
        const { graph: g, scalarRows: sRows } = cypherRowsToGraph(resp.rows);
        if (g.order > 0) {
          setGraph(g);
          setScalarRows(sRows);
        } else {
          setGraph(null);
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

  const handleLegendClick = useCallback(
    (entityClass: string) => {
      handleCypherQuery(`MATCH (n:\`${entityClass}\`)-[r]-(m) RETURN n, r, m`);
    },
    [handleCypherQuery],
  );

  const handleExpandNode = useCallback(
    async (nodeId: string) => {
      if (!client || !graph) return;
      try {
        const cypher = `SELECT * FROM cypher('${graphId}', $$ MATCH (n)-[r]-(m) WHERE id(n) = ${nodeId} RETURN n, r, m $$) AS (n agtype, r agtype, m agtype)`;
        const resp: CypherQueryResponse = await client.cypherQuery(graphId, {
          cypher,
          output_format: "json",
        });
        const { graph: newGraph } = cypherRowsToGraph(resp.rows);
        newGraph.forEachNode((node, attrs) => {
          if (!graph.hasNode(node)) {
            graph.addNode(node, attrs);
          }
        });
        newGraph.forEachEdge((edge, attrs, source, target) => {
          if (!graph.hasEdge(edge) && graph.hasNode(source) && graph.hasNode(target)) {
            graph.addEdgeWithKey(edge, source, target, attrs);
          }
        });
        setGraph(graph.copy());
      } catch (err) {
        message.error(String(err));
      }
    },
    [client, graphId, graph],
  );

  const handleQuerySelect = useCallback(
    (query: string) => {
      const upper = query.trimStart().toUpperCase();
      if (upper.startsWith("MATCH") || upper.startsWith("RETURN") || upper.startsWith("CREATE") || upper.startsWith("OPTIONAL")) {
        handleCypherQuery(query);
      } else {
        handleTextQuery({
          query,
          strategy: "hybrid",
          options: { max_hops: 2, top_k: 10 },
          generate: false,
          output_format: "json",
        });
      }
    },
    [handleTextQuery, handleCypherQuery],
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
      children: <CypherEditor schema={graphInfo} onSubmit={handleCypherQuery} loading={loading} />,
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
      <div style={{ width: 320, padding: 16, borderRight: "1px solid #f0f0f0", overflow: "auto" }}>
        <Tabs items={queryTabs} size="small" />
        {graphInfo && graphInfo.entity_classes.length > 0 && (
          <div style={{ marginTop: 16, padding: "8px 12px", background: "#fafafa", borderRadius: 6 }}>
            <Typography.Text type="secondary" style={{ fontSize: 11, display: "block", marginBottom: 6 }}>
              Entity Classes
            </Typography.Text>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
              {graphInfo.entity_classes.map((cls) => (
                <Tag
                  key={cls}
                  color={classColor(cls)}
                  style={{ margin: 0, fontSize: 11, cursor: "pointer" }}
                  onClick={() => handleLegendClick(cls)}
                >
                  {cls}
                </Tag>
              ))}
            </div>
          </div>
        )}
      </div>

      <div style={{ flex: 1, position: "relative", display: "flex", flexDirection: "column" }}>
        {queryHistory.length > 0 && (
          <div style={{ padding: "8px 12px", borderBottom: "1px solid #f0f0f0", display: "flex", gap: 8, alignItems: "center" }}>
            <Select
              placeholder="Query history"
              value={currentQuery ?? undefined}
              onChange={(val) => handleQuerySelect(val)}
              options={queryHistory.map((q) => ({
                label: q.length > 60 ? q.slice(0, 60) + "..." : q,
                value: q,
              }))}
              style={{ flex: 1, maxWidth: 500 }}
              size="small"
              allowClear
            />
            <Button
              size="small"
              icon={<DeleteOutlined />}
              onClick={handleClearHistory}
              title="Clear query history"
            />
          </div>
        )}
        <div style={{ flex: 1, position: "relative" }}>
          <Spin spinning={loading} style={{ position: "absolute", top: "50%", left: "50%", zIndex: 10 }}>
            <div />
          </Spin>
          {graph && graph.order > 0 ? (
            <SigmaViewer
              graph={graph}
              onSelect={setSelected}
              onExpandNode={handleExpandNode}
            />
          ) : (
            !loading && (
              <div style={{ display: "flex", justifyContent: "center", alignItems: "center", height: "100%", color: "#999" }}>
                Run a query to see the graph
              </div>
            )
          )}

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
      </div>

      <DetailDrawer data={selected} />
    </div>
  );
}
