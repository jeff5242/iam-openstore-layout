import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Table, Button, Input, Typography, Space, Modal, message, Tag } from 'antd';
import { PlusOutlined, DeleteOutlined, CopyOutlined, SearchOutlined } from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import apiClient from '../api/client';

const { Title } = Typography;

interface Project {
  id: string;
  name: string;
  venue_id: string;
  created_at: string;
  updated_at: string;
}

interface Venue {
  id: string;
  name: string;
}

function formatDate(dateStr: string): string {
  try {
    const date = new Date(dateStr);
    return date.toLocaleDateString('zh-TW', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    });
  } catch {
    return dateStr;
  }
}

function ProjectList() {
  const navigate = useNavigate();
  const [projects, setProjects] = useState<Project[]>([]);
  const [venueMap, setVenueMap] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [searchText, setSearchText] = useState('');

  const fetchData = async () => {
    setLoading(true);
    try {
      const [projectsRes, venuesRes] = await Promise.all([
        apiClient.get<Project[]>('/projects'),
        apiClient.get<Venue[]>('/venues'),
      ]);

      setProjects(projectsRes.data);

      const map: Record<string, string> = {};
      for (const venue of venuesRes.data) {
        map[venue.id] = venue.name;
      }
      setVenueMap(map);
    } catch {
      message.error('無法載入專案列表');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleDelete = (project: Project) => {
    Modal.confirm({
      title: '刪除專案',
      content: '確定要刪除此專案嗎？此操作無法復原。',
      okText: '刪除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await apiClient.delete(`/projects/${project.id}`);
          message.success('已刪除專案');
          fetchData();
        } catch {
          message.error('刪除失敗');
        }
      },
    });
  };

  const handleCopy = async (project: Project) => {
    try {
      await apiClient.post('/projects', {
        name: `${project.name} (副本)`,
        venue_id: project.venue_id,
      });
      message.success('已複製專案');
      fetchData();
    } catch {
      message.error('複製失敗');
    }
  };

  const filteredProjects = projects
    .filter((p) => p.name.toLowerCase().includes(searchText.toLowerCase()))
    .sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime());

  const columns: ColumnsType<Project> = [
    {
      title: '專案名稱',
      dataIndex: 'name',
      key: 'name',
      render: (name: string, record: Project) => (
        <a onClick={() => navigate(`/project/${record.id}`)}>{name}</a>
      ),
    },
    {
      title: '場地',
      dataIndex: 'venue_id',
      key: 'venue',
      render: (venueId: string) => (
        <Tag>{venueMap[venueId] ?? '未知場地'}</Tag>
      ),
    },
    {
      title: '建立日期',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (date: string) => formatDate(date),
    },
    {
      title: '更新日期',
      dataIndex: 'updated_at',
      key: 'updated_at',
      render: (date: string) => formatDate(date),
    },
    {
      title: '操作',
      key: 'actions',
      width: 120,
      render: (_: unknown, record: Project) => (
        <Space>
          <Button
            icon={<CopyOutlined />}
            size="small"
            onClick={() => handleCopy(record)}
            title="複製專案"
          />
          <Button
            danger
            icon={<DeleteOutlined />}
            size="small"
            onClick={() => handleDelete(record)}
            title="刪除專案"
          />
        </Space>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 960, margin: '40px auto', padding: '0 24px' }}>
      <Space style={{ width: '100%', justifyContent: 'space-between', marginBottom: 24 }}>
        <Title level={2} style={{ margin: 0 }}>展場佈置專案</Title>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => navigate('/project/new')}
        >
          新建專案
        </Button>
      </Space>

      <Space style={{ marginBottom: 16 }}>
        <Button onClick={() => navigate('/venues')}>場地庫管理</Button>
        <Button onClick={() => navigate('/props')}>道具庫管理</Button>
      </Space>

      <Input.Search
        placeholder="搜尋專案名稱"
        prefix={<SearchOutlined />}
        allowClear
        value={searchText}
        onChange={(e) => setSearchText(e.target.value)}
        style={{ marginBottom: 16 }}
      />

      <Table<Project>
        columns={columns}
        dataSource={filteredProjects}
        rowKey="id"
        loading={loading}
        pagination={false}
        locale={{
          emptyText: (
            <div style={{ padding: 48, textAlign: 'center' }}>
              <p style={{ color: '#999', marginBottom: 16 }}>尚無專案</p>
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={() => navigate('/project/new')}
              >
                新建專案
              </Button>
            </div>
          ),
        }}
      />
    </div>
  );
}

export default ProjectList;
