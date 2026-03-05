import { useState, useEffect, useCallback, useRef } from "react";
import { Button, Table, Tag, Alert, Typography } from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import { useAuth } from "../hooks/useAuth";
import UploadModal from "../components/ingestion/UploadModal";
import type { IngestionJob } from "../api/types";

const { Title } = Typography;

const POLL_INTERVAL = 5000;

const STATUS_TAG: Record<IngestionJob["status"], { color: string; label: string }> = {
  pending: { color: "default", label: "Pending" },
  running: { color: "processing", label: "Running" },
  completed: { color: "success", label: "Completed" },
  failed: { color: "error", label: "Failed" },
};

function formatDate(iso: string | null): string {
  if (!iso) return "-";
  return new Date(iso).toLocaleString();
}

interface Props {
  graphId: string;
}

export default function IngestionPage({ graphId }: Props) {
  const { client } = useAuth();
  const [jobs, setJobs] = useState<IngestionJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [pollError, setPollError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [retryFileName, setRetryFileName] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchJobs = useCallback(async () => {
    if (!client) return;
    try {
      const data = await client.listJobs(graphId);
      setJobs(data);
      setPollError(null);
    } catch (err) {
      setPollError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [client, graphId]);

  useEffect(() => {
    fetchJobs();
    intervalRef.current = setInterval(fetchJobs, POLL_INTERVAL);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [fetchJobs]);

  const columns: ColumnsType<IngestionJob> = [
    {
      title: "File",
      dataIndex: "file_name",
      key: "file_name",
      render: (v: string | null) => <span data-testid="ingestion-job-filename">{v ?? "-"}</span>,
    },
    {
      title: "Status",
      dataIndex: "status",
      key: "status",
      render: (status: IngestionJob["status"]) => {
        const { color, label } = STATUS_TAG[status];
        return <Tag color={color} data-testid="ingestion-job-status">{label}</Tag>;
      },
    },
    {
      title: "Created",
      dataIndex: "created_at",
      key: "created_at",
      render: (v: string | null) => <span data-testid="ingestion-job-timestamp">{formatDate(v)}</span>,
    },
    {
      title: "Completed",
      dataIndex: "completed_at",
      key: "completed_at",
      render: (v: string | null) => <span data-testid="ingestion-job-timestamp">{formatDate(v)}</span>,
    },
    {
      title: "Result",
      key: "result",
      render: (_: unknown, record: IngestionJob) => {
        if (!record.result) return "-";
        const e = record.result.entities_created ?? 0;
        const r = record.result.relations_created ?? 0;
        return (
          <>
            <span data-testid="ingestion-job-entity-count">{e}</span>{" entities, "}
            <span data-testid="ingestion-job-relation-count">{r}</span>{" relations"}
          </>
        );
      },
    },
    {
      title: "Actions",
      key: "actions",
      render: (_: unknown, record: IngestionJob) => {
        if (record.status !== "failed") return null;
        return (
          <Button
            size="small"
            icon={<ReloadOutlined />}
            data-testid="ingestion-job-retry-button"
            onClick={() => { setRetryFileName(record.file_name); setModalOpen(true); }}
          >
            Retry
          </Button>
        );
      },
    },
  ];

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto", width: "100%" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>Ingestion Jobs</Title>
        <Button type="primary" icon={<PlusOutlined />} data-testid="ingestion-add-file-button" onClick={() => { setRetryFileName(null); setModalOpen(true); }}>
          Add file
        </Button>
      </div>

      {pollError && (
        <Alert
          type="error"
          showIcon
          closable
          message="Failed to load jobs"
          description={pollError}
          style={{ marginBottom: 16 }}
          data-testid="ingestion-polling-error"
        />
      )}

      <Table<IngestionJob>
        columns={columns}
        dataSource={jobs}
        rowKey="id"
        loading={loading}
        pagination={{ pageSize: 20 }}
        data-testid="ingestion-jobs-table"
      />

      <UploadModal
        open={modalOpen}
        graphId={graphId}
        onClose={() => { setModalOpen(false); setRetryFileName(null); }}
        onSuccess={fetchJobs}
        retryFileName={retryFileName}
      />
    </div>
  );
}
