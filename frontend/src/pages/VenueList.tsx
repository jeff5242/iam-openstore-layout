import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Table,
  Typography,
  message,
} from 'antd';
import {
  PlusOutlined,
  EditOutlined,
  DeleteOutlined,
  ArrowLeftOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import apiClient from '../api/client';

const { Title } = Typography;
const { Search } = Input;

interface Entrance {
  id: string;
  wall: string;
  offset_cm: number;
  width_cm: number;
}

interface Obstacle {
  id: string;
  x_cm: number;
  y_cm: number;
  width_cm: number;
  depth_cm: number;
}

interface Circuit {
  id: string;
  wall: string;
  offset_cm: number;
  voltage: number;
  ampere: number;
}

interface Venue {
  id: string;
  name: string;
  dimensions_json: { width_cm: number; depth_cm: number; ceiling_cm?: number };
  entrances_json?: Entrance[];
  obstacles_json?: Obstacle[];
  electrical_json?: { circuits: Circuit[] };
  created_at?: string;
  updated_at?: string;
}

interface VenueFormValues {
  name: string;
  width_m: number;
  depth_m: number;
  ceiling_m?: number;
}

function formatDate(dateStr: string | undefined): string {
  if (!dateStr) return '-';
  try {
    return new Date(dateStr).toLocaleDateString('zh-TW', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    });
  } catch {
    return dateStr;
  }
}

function formatDimensions(dims: Venue['dimensions_json']): string {
  const w = (dims.width_cm / 100).toFixed(1);
  const d = (dims.depth_cm / 100).toFixed(1);
  return `${w} x ${d} m`;
}

function VenueList() {
  const [venues, setVenues] = useState<Venue[]>([]);
  const [loading, setLoading] = useState(false);
  const [searchText, setSearchText] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editingVenue, setEditingVenue] = useState<Venue | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [form] = Form.useForm<VenueFormValues>();

  const fetchVenues = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<Venue[]>('/venues');
      setVenues(res.data);
    } catch {
      message.error('無法載入場地列表');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchVenues();
  }, []);

  const filteredVenues = useMemo(() => {
    if (!searchText.trim()) return venues;
    const keyword = searchText.trim().toLowerCase();
    return venues.filter((v) => v.name.toLowerCase().includes(keyword));
  }, [venues, searchText]);

  const openCreateModal = () => {
    setEditingVenue(null);
    form.resetFields();
    setModalOpen(true);
  };

  const openEditModal = (venue: Venue) => {
    setEditingVenue(venue);
    form.setFieldsValue({
      name: venue.name,
      width_m: venue.dimensions_json.width_cm / 100,
      depth_m: venue.dimensions_json.depth_cm / 100,
      ceiling_m: venue.dimensions_json.ceiling_cm
        ? venue.dimensions_json.ceiling_cm / 100
        : undefined,
    });
    setModalOpen(true);
  };

  const handleDelete = (venue: Venue) => {
    Modal.confirm({
      title: '確認刪除',
      content: `確定要刪除場地「${venue.name}」嗎？此操作無法復原。`,
      okText: '刪除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await apiClient.delete(`/venues/${venue.id}`);
          message.success('已刪除場地');
          fetchVenues();
        } catch {
          message.error('刪除失敗');
        }
      },
    });
  };

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields();
      setSubmitting(true);

      const body = {
        name: values.name,
        dimensions_json: {
          width_cm: Math.round(values.width_m * 100),
          depth_cm: Math.round(values.depth_m * 100),
          ...(values.ceiling_m != null
            ? { ceiling_cm: Math.round(values.ceiling_m * 100) }
            : {}),
        },
      };

      if (editingVenue) {
        await apiClient.patch(`/venues/${editingVenue.id}`, body);
        message.success('場地已更新');
      } else {
        await apiClient.post('/venues', body);
        message.success('場地已新增');
      }

      setModalOpen(false);
      fetchVenues();
    } catch {
      // validation errors handled by form; network errors surface via antd message
    } finally {
      setSubmitting(false);
    }
  };

  const columns: ColumnsType<Venue> = [
    {
      title: '場地名稱',
      dataIndex: 'name',
      key: 'name',
    },
    {
      title: '尺寸（寬×深m）',
      key: 'dimensions',
      render: (_, record) => formatDimensions(record.dimensions_json),
    },
    {
      title: '入口數',
      key: 'entrances',
      align: 'center',
      render: (_, record) => record.entrances_json?.length ?? 0,
    },
    {
      title: '障礙物數',
      key: 'obstacles',
      align: 'center',
      render: (_, record) => record.obstacles_json?.length ?? 0,
    },
    {
      title: '電力迴路數',
      key: 'circuits',
      align: 'center',
      render: (_, record) => record.electrical_json?.circuits?.length ?? 0,
    },
    {
      title: '建立日期',
      key: 'created_at',
      render: (_, record) => formatDate(record.created_at),
    },
    {
      title: '操作',
      key: 'actions',
      render: (_, record) => (
        <Space>
          <Button
            type="link"
            icon={<EditOutlined />}
            onClick={() => openEditModal(record)}
          >
            編輯
          </Button>
          <Button
            type="link"
            danger
            icon={<DeleteOutlined />}
            onClick={() => handleDelete(record)}
          >
            刪除
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1000, margin: '40px auto', padding: '0 24px' }}>
      <Space
        style={{
          width: '100%',
          justifyContent: 'space-between',
          marginBottom: 24,
        }}
      >
        <Space>
          <Link to="/">
            <Button icon={<ArrowLeftOutlined />}>返回專案列表</Button>
          </Link>
          <Title level={2} style={{ margin: 0 }}>
            場地庫
          </Title>
        </Space>
        <Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>
          新增場地
        </Button>
      </Space>

      <Search
        placeholder="搜尋場地名稱"
        allowClear
        onChange={(e) => setSearchText(e.target.value)}
        style={{ marginBottom: 16, maxWidth: 300 }}
      />

      <Table<Venue>
        rowKey="id"
        columns={columns}
        dataSource={filteredVenues}
        loading={loading}
        pagination={{ pageSize: 10 }}
        locale={{ emptyText: '尚無場地資料' }}
      />

      <Modal
        title={editingVenue ? '編輯場地' : '新增場地'}
        open={modalOpen}
        onOk={handleSubmit}
        onCancel={() => setModalOpen(false)}
        confirmLoading={submitting}
        okText={editingVenue ? '儲存' : '新增'}
        cancelText="取消"
        destroyOnClose
      >
        <Form form={form} layout="vertical" preserve={false}>
          <Form.Item
            name="name"
            label="場地名稱"
            rules={[{ required: true, message: '請輸入場地名稱' }]}
          >
            <Input placeholder="例：駁二 P3 倉庫" />
          </Form.Item>
          <Form.Item
            name="width_m"
            label="寬度（公尺）"
            rules={[{ required: true, message: '請輸入寬度' }]}
          >
            <InputNumber min={0.1} step={0.1} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item
            name="depth_m"
            label="深度（公尺）"
            rules={[{ required: true, message: '請輸入深度' }]}
          >
            <InputNumber min={0.1} step={0.1} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="ceiling_m" label="天花板高度（公尺，選填）">
            <InputNumber min={0.1} step={0.1} style={{ width: '100%' }} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default VenueList;
