import { useState } from "react";
import { Modal, Upload, Button, Alert, Space } from "antd";
import { InboxOutlined } from "@ant-design/icons";
import type { UploadFile } from "antd";
import { useAuth } from "../../hooks/useAuth";

const ALLOWED_EXTENSIONS = [".txt", ".md"];

interface Props {
  open: boolean;
  graphId: string;
  onClose: () => void;
  onSuccess: () => void;
  retryFileName?: string | null;
}

export default function UploadModal({ open, graphId, onClose, onSuccess, retryFileName }: Props) {
  const { client } = useAuth();
  const [fileList, setFileList] = useState<UploadFile[]>([]);
  const [uploading, setUploading] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);

  const handleClose = () => {
    setFileList([]);
    setErrors([]);
    onClose();
  };

  const beforeUpload = (file: File) => {
    const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      setErrors((prev) => [...prev, `"${file.name}" rejected: only .txt and .md files are allowed`]);
      return Upload.LIST_IGNORE;
    }
    if (file.size === 0) {
      setErrors((prev) => [...prev, `"${file.name}" rejected: file is empty`]);
      return Upload.LIST_IGNORE;
    }
    return false; // prevent auto-upload
  };

  const handleSubmit = async () => {
    if (!client || fileList.length === 0) return;
    setUploading(true);
    setErrors([]);

    let successCount = 0;
    const uploadErrors: string[] = [];

    for (const uploadFile of fileList) {
      const file = uploadFile.originFileObj;
      if (!file) continue;
      try {
        await client.ingest(graphId, file);
        successCount++;
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        uploadErrors.push(`"${file.name}": ${msg}`);
      }
    }

    setUploading(false);

    if (uploadErrors.length > 0) {
      setErrors(uploadErrors);
    }

    if (successCount > 0) {
      onSuccess();
      if (uploadErrors.length === 0) {
        handleClose();
      }
    }
  };

  return (
    <Modal
      title="Upload files for ingestion"
      open={open}
      onCancel={handleClose}
      data-testid="ingestion-upload-modal"
      footer={[
        <Button key="cancel" onClick={handleClose}>
          Cancel
        </Button>,
        <Button
          key="submit"
          type="primary"
          loading={uploading}
          disabled={fileList.length === 0}
          onClick={handleSubmit}
          data-testid="ingestion-upload-submit"
        >
          Upload
        </Button>,
      ]}
    >
      <Space direction="vertical" style={{ width: "100%" }} size="middle">
        {retryFileName && (
          <Alert
            type="info"
            showIcon
            message={`Re-upload "${retryFileName}" to retry the failed ingestion job.`}
          />
        )}
        {errors.length > 0 && (
          <Alert
            type="error"
            closable
            onClose={() => setErrors([])}
            message="Upload errors"
            data-testid="ingestion-upload-error"
            description={
              <ul style={{ margin: 0, paddingLeft: 20 }}>
                {errors.map((e, i) => (
                  <li key={i}>{e}</li>
                ))}
              </ul>
            }
          />
        )}
        <Upload.Dragger
          multiple
          fileList={fileList}
          beforeUpload={beforeUpload}
          onChange={({ fileList: newList }) => setFileList(newList)}
          onRemove={(file) => {
            setFileList((prev) => prev.filter((f) => f.uid !== file.uid));
          }}
          data-testid="ingestion-upload-dropzone"
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined />
          </p>
          <p className="ant-upload-text">Click or drag files to this area</p>
          <p className="ant-upload-hint">Only .txt and .md files are supported</p>
        </Upload.Dragger>
      </Space>
    </Modal>
  );
}
