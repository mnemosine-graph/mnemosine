import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Spin, Alert } from "antd";
import { useAuth } from "../hooks/useAuth";
import type { GraphSummary, GraphStats } from "../api/types";

interface Props {
  onGraphSelect: (graphId: string) => void;
  isMaster: boolean;
}

function formatJobDate(iso: string): string {
  return new Date(iso).toLocaleDateString("it-IT", { day: "2-digit", month: "2-digit" });
}

export default function GlobalOverviewPage({ onGraphSelect, isMaster }: Props) {
  const { client } = useAuth();
  const navigate = useNavigate();
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);
  const [statsMap, setStatsMap] = useState<Record<string, GraphStats | null>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!client) return;
    setLoading(true);
    setError(null);

    client
      .listGraphs()
      .then(async (data) => {
        setGraphs(data);
        const statsResults = await Promise.all(
          data.map((g) =>
            client.getGraphStats(g.id).catch(() => null)
          )
        );
        const map: Record<string, GraphStats | null> = {};
        data.forEach((g, i) => {
          map[g.id] = statsResults[i];
        });
        setStatsMap(map);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        setLoading(false);
      });
  }, [client]);

  if (loading) {
    return (
      <div style={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: 200 }}>
        <Spin size="large" />
      </div>
    );
  }

  if (error) {
    return (
      <Alert
        type="error"
        showIcon
        message="Errore nel caricamento dei graph"
        description={error}
        style={{ maxWidth: 600 }}
      />
    );
  }

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto", width: "100%", padding: "24px 0" }}>
      <div style={{ marginBottom: 24 }}>
        <div style={{ fontSize: 22, fontWeight: 700, color: "#0d5e5e", marginBottom: 4 }}>
          I tuoi graph
        </div>
        <div style={{ fontSize: 13, color: "#888" }}>
          Seleziona un graph per esplorarlo, o creane uno nuovo
        </div>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 16 }}>
        {graphs.map((graph) => {
          const stats = statsMap[graph.id] ?? null;
          const lastJob = stats && stats.recent_jobs.length > 0 ? stats.recent_jobs[0] : null;

          return (
            <div
              key={graph.id}
              onClick={() => {
                onGraphSelect(graph.id);
                navigate("/overview");
              }}
              style={{
                width: 220,
                background: "white",
                borderRadius: 8,
                border: "1px solid #e8e8e8",
                padding: 16,
                cursor: "pointer",
              }}
            >
              <div
                style={{
                  fontSize: 15,
                  fontWeight: 600,
                  color: "#0d5e5e",
                  marginBottom: 8,
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                }}
              >
                {graph.name}
              </div>
              <div style={{ fontSize: 12, color: "#555", marginBottom: 6 }}>
                {stats !== null
                  ? `${stats.entity_count} entità · ${stats.relation_count} relazioni`
                  : "— entità · — relazioni"}
              </div>
              <div style={{ fontSize: 11, color: "#888" }}>
                {lastJob
                  ? `Ultimo job: ${formatJobDate(lastJob.created_at)} ${lastJob.status === "completed" ? "✓" : "✗"}`
                  : "Nessun job"}
              </div>
            </div>
          );
        })}

        {isMaster && (
          <div
            onClick={() => navigate("/create-graph")}
            style={{
              width: 220,
              border: "1px dashed #ddd",
              borderRadius: 8,
              padding: 16,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "#0d5e5e",
              cursor: "pointer",
              fontSize: 14,
              fontWeight: 500,
            }}
          >
            + Crea nuovo graph
          </div>
        )}
      </div>
    </div>
  );
}
