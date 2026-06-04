import { useState } from 'react';
import { Card, Button, Space, Typography, Divider, message, Spin } from 'antd';
import {
  FileImageOutlined,
  FilePdfOutlined,
  FileExcelOutlined,
  DownloadOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import apiClient from '../api/client';

const { Title, Text } = Typography;

interface ProjectExportProps {
  projectId: string;
  onPrev: () => void;
}

type ExportType = 'svg' | 'pdf' | 'checklist';

const EXPORT_OPTIONS: Array<{
  type: ExportType;
  icon: React.ReactNode;
  title: string;
  description: string;
  color: string;
  ext: string;
  mime: string;
}> = [
  {
    type: 'svg',
    icon: <FileImageOutlined style={{ fontSize: 28, color: '#1890ff' }} />,
    title: '匯出 SVG 平面圖',
    description: '向量圖檔，含場地尺寸、IP 分區、道具位置標示，適合大圖輸出與後續編輯',
    color: '#1890ff',
    ext: '.svg',
    mime: 'image/svg+xml',
  },
  {
    type: 'pdf',
    icon: <FilePdfOutlined style={{ fontSize: 28, color: '#ff4d4f' }} />,
    title: '匯出 PDF 佈局圖',
    description: 'A3 橫式排版，含平面圖、消防檢核提醒、電力需求彙整，可直接列印送審',
    color: '#ff4d4f',
    ext: '.pdf',
    mime: 'application/pdf',
  },
  {
    type: 'checklist',
    icon: <FileExcelOutlined style={{ fontSize: 28, color: '#52c41a' }} />,
    title: '匯出道具檢貨清單',
    description: 'Excel 檔案含三個工作表：道具清單（含位置）、電力需求表、消防檢核表',
    color: '#52c41a',
    ext: '.xlsx',
    mime: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  },
];

function ProjectExport({ projectId, onPrev }: ProjectExportProps) {
  const [downloading, setDownloading] = useState<ExportType | null>(null);

  const handleExport = async (option: typeof EXPORT_OPTIONS[0]) => {
    setDownloading(option.type);
    try {
      const response = await apiClient.get(
        `/projects/${projectId}/export/${option.type}`,
        { responseType: 'blob', timeout: 30000 }
      );

      const disposition = response.headers['content-disposition'];
      let filename = `export${option.ext}`;
      if (disposition) {
        const match = disposition.match(/filename\*?=(?:UTF-8'')?([^;\n]+)/i);
        if (match) {
          filename = decodeURIComponent(match[1].replace(/"/g, ''));
        }
      }

      const blob = new Blob([response.data], { type: option.mime });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);

      message.success(`${option.title} 完成`);
    } catch {
      message.error(`${option.title} 失敗，請確認已執行自動排版`);
    } finally {
      setDownloading(null);
    }
  };

  return (
    <Card>
      <Title level={4}>
        <DownloadOutlined /> 輸出功能
      </Title>
      <Text type="secondary">
        選擇輸出格式，將佈局匯出為可列印或分享的檔案。請確保已在上一步完成排版。
      </Text>

      <Divider />

      <Space direction="vertical" size="middle" style={{ width: '100%' }}>
        {EXPORT_OPTIONS.map((option) => (
          <Card
            key={option.type}
            type="inner"
            hoverable
            style={{
              borderColor: downloading === option.type ? option.color : undefined,
              cursor: downloading ? 'not-allowed' : 'pointer',
            }}
            onClick={() => !downloading && handleExport(option)}
          >
            <Spin spinning={downloading === option.type}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                {option.icon}
                <div style={{ flex: 1 }}>
                  <Title level={5} style={{ margin: 0 }}>{option.title}</Title>
                  <Text type="secondary">{option.description}</Text>
                </div>
                <Button
                  type="primary"
                  ghost
                  icon={<DownloadOutlined />}
                  loading={downloading === option.type}
                  disabled={downloading !== null && downloading !== option.type}
                  onClick={(e) => {
                    e.stopPropagation();
                    handleExport(option);
                  }}
                  style={{ borderColor: option.color, color: option.color }}
                >
                  下載
                </Button>
              </div>
            </Spin>
          </Card>
        ))}
      </Space>

      <Divider />

      <Card type="inner" size="small" style={{ background: '#fffbe6', borderColor: '#ffe58f' }}>
        <Space>
          <ThunderboltOutlined style={{ color: '#faad14' }} />
          <Text>
            <strong>提示：</strong>如果下載失敗，請回到「生成與調整」步驟，先點擊「自動排版」產生佈局後再輸出。
          </Text>
        </Space>
      </Card>

      <div style={{ marginTop: 16 }}>
        <Button onClick={onPrev}>上一步</Button>
      </div>
    </Card>
  );
}

export default ProjectExport;
