import { useState, useEffect } from "react";
import { Spin, Alert } from "antd";
import { useAuth } from "../hooks/useAuth";
import type { GraphStats, RecentJob } from "../api/types";

interface Props {
  graphId: string;
}

function formatJobDate(iso: string): string {
  return new Date(iso).toLocaleDateString("it-IT", { day: "2-digit", month: "2-digit" });
}

function StatusBadge({ status }: { status: RecentJob["status"] }) {
  let background: string;
  let color: string;
  let symbol: string;

  if (status === "completed") {
    background = "#f6ffed";
    color = "#52c41a";
    symbol = "✓";
  } else if (status === "failed") {
    background = "#fff1f0";
    color = "#ff4d4f";
    symbol = "✗";
  } else {
    background = "#f5f5f5";
    color = "#888";
    symbol = "⋯";
  }

  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 8px",
        borderRadius: 4,
        fontSize: 11,
        fontWeight: 600,
        background,
        color,
      }}
    >
      {symbol}
    </span>
  );
}

export default function DashboardPage({ graphId }: Props) {
  const { client } = useAuth();
  const [stats, setStats] = useState<GraphStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!client) return;
    setLoading(true);
    setError(null);
    client
      .getGraphStats(graphId)
      .then((data) => {
        setStats(data);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        setLoading(false);
      });
  }, [client, graphId]);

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
        message="Errore nel caricamento delle statistiche"
        description={error}
        style={{ maxWidth: 600 }}
      />
    );
  }

  if (!stats) return null;

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto", width: "100%" }}>
      {/* Stat cards row */}
      <div style={{ display: "flex", gap: 16, marginBottom: 24 }}>
        <div style={{ flex: 1, background: "white", borderRadius: 8, padding: 16, border: "1px solid #e8e8e8", textAlign: "center" }}>
          <div style={{ fontSize: 11, color: "#888", textTransform: "uppercase", letterSpacing: "0.5px", marginBottom: 6 }}>Entità totali</div>
          <div style={{ fontSize: 32, fontWeight: 700, color: "#0d5e5e" }}>{stats.entity_count}</div>
        </div>
        <div style={{ flex: 1, background: "white", borderRadius: 8, padding: 16, border: "1px solid #e8e8e8", textAlign: "center" }}>
          <div style={{ fontSize: 11, color: "#888", textTransform: "uppercase", letterSpacing: "0.5px", marginBottom: 6 }}>Relazioni totali</div>
          <div style={{ fontSize: 32, fontWeight: 700, color: "#0d5e5e" }}>{stats.relation_count}</div>
        </div>
        <div style={{ flex: 1, background: "white", borderRadius: 8, padding: 16, border: "1px solid #e8e8e8", textAlign: "center" }}>
          <div style={{ fontSize: 11, color: "#888", textTransform: "uppercase", letterSpacing: "0.5px", marginBottom: 6 }}>Job completati</div>
          <div style={{ fontSize: 32, fontWeight: 700, color: "#0d5e5e" }}>{stats.job_count}</div>
        </div>
      </div>

      {/* Lower section: two columns */}
      <div style={{ display: "flex", gap: 24 }}>
        {/* Left: entity classes */}
        <div style={{ flex: 1, background: "white", borderRadius: 8, padding: 16, border: "1px solid #e8e8e8" }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#333", marginBottom: 12, textTransform: "uppercase", letterSpacing: "0.5px" }}>Entità per classe</div>
          {stats.entity_count === 0 || stats.entity_classes.length === 0 ? (
            <div style={{ color: "#888", fontSize: 13 }}>Nessuna entità ancora ingerita</div>
          ) : (
            stats.entity_classes.map((ec) => (
              <div
                key={ec.class_name}
                style={{ display: "flex", alignItems: "center", gap: 10, padding: "6px 0", borderBottom: "1px solid #f5f5f5" }}
              >
                <span style={{ width: 80, color: "#555", fontSize: 12 }}>{ec.class_name}</span>
                <div style={{ flex: 1, background: "#f0f0f0", borderRadius: 3, height: 10 }}>
                  <div
                    style={{
                      background: "#0d5e5e",
                      width: `${(ec.count / stats.entity_count) * 100}%`,
                      height: 10,
                      borderRadius: 3,
                    }}
                  />
                </div>
                <span style={{ width: 28, textAlign: "right", fontWeight: 600, color: "#0d5e5e", fontSize: 12 }}>{ec.count}</span>
              </div>
            ))
          )}
        </div>

        {/* Right: recent jobs */}
        <div style={{ flex: 1, background: "white", borderRadius: 8, padding: 16, border: "1px solid #e8e8e8" }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "#333", marginBottom: 12, textTransform: "uppercase", letterSpacing: "0.5px" }}>Job recenti</div>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
            <thead>
              <tr style={{ color: "#888", borderBottom: "1px solid #f0f0f0" }}>
                <th style={{ textAlign: "left", padding: "4px 8px 8px 0", fontWeight: 500 }}>File</th>
                <th style={{ textAlign: "center", padding: "4px 8px 8px", fontWeight: 500 }}>Status</th>
                <th style={{ textAlign: "right", padding: "4px 8px 8px", fontWeight: 500 }}>Entità</th>
                <th style={{ textAlign: "right", padding: "4px 8px 8px", fontWeight: 500 }}>Rel.</th>
                <th style={{ textAlign: "right", padding: "4px 0 8px 8px", fontWeight: 500 }}>Data</th>
              </tr>
            </thead>
            <tbody>
              {stats.recent_jobs.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ color: "#888", padding: "8px 0" }}>Nessun job recente</td>
                </tr>
              ) : (
                stats.recent_jobs.map((job) => (
                  <tr key={job.id} style={{ borderBottom: "1px solid #f5f5f5" }}>
                    <td style={{ padding: "6px 8px 6px 0", color: "#555", maxWidth: 120, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {job.file_name ?? "—"}
                    </td>
                    <td style={{ padding: "6px 8px", textAlign: "center" }}>
                      <StatusBadge status={job.status} />
                    </td>
                    <td style={{ padding: "6px 8px", textAlign: "right", color: "#555" }}>
                      {job.entities_created !== null ? job.entities_created : "—"}
                    </td>
                    <td style={{ padding: "6px 8px", textAlign: "right", color: "#555" }}>
                      {job.relations_created !== null ? job.relations_created : "—"}
                    </td>
                    <td style={{ padding: "6px 0 6px 8px", textAlign: "right", color: "#888" }}>
                      {formatJobDate(job.created_at)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
