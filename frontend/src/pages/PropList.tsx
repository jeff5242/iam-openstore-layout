import { useState, useEffect, useMemo, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Table,
  Tag,
  Drawer,
  Form,
  Input,
  InputNumber,
  Select,
  Button,
  Space,
  Typography,
  Statistic,
  Popover,
  message,
  Row,
  Col,
  Card,
} from 'antd';
import { ArrowLeftOutlined, SearchOutlined } from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import apiClient from '../api/client';

const { Title } = Typography;

interface PropData {
  prop_id: string;
  category: string | null;
  name: string | null;
  available_qty: string | null;
  length_cm: string | null;
  width_cm: string | null;
  height_cm: string | null;
  function_tag: string | null;
  voltage_v: string | null;
  power_w: string | null;
  current_a: string | null;
  ip_affinity: string | null;
  stock_status: string | null;
  fire_retardant: string | null;
  usage_type: string | null;
  mobility: string | null;
  notes: string | null;
  image_url: string | null;
}

type PropUpdate = Partial<Omit<PropData, 'prop_id'>>;

const CATEGORY_COLORS: Record<string, string> = {
  '展架': 'blue',
  '燈具': 'gold',
  '桌椅': 'green',
  '機台': 'purple',
  '裝飾': 'magenta',
  '收銀': 'cyan',
  '其他': 'default',
};

function getCategoryColor(category: string): string {
  return CATEGORY_COLORS[category] ?? 'default';
}

function getFireRetardantTag(value: string | null): React.ReactNode {
  if (value === null) return '-';
  if (value === '是') return <Tag color="green">是</Tag>;
  if (value === '否') return <Tag color="red">否</Tag>;
  return <Tag color="orange">{value}</Tag>;
}

function formatPower(prop: PropData): string {
  const { voltage_v, power_w } = prop;
  if (!voltage_v && !power_w) return '-';
  const vPart = voltage_v ? `${voltage_v} V` : '';
  const wPart = power_w ? `${power_w} W` : '';
  if (vPart && wPart) return `${vPart} / ${wPart}`;
  return vPart || wPart;
}

function PropList() {
  const navigate = useNavigate();
  const [props, setProps] = useState<PropData[]>([]);
  const [loading, setLoading] = useState(false);
  const [searchText, setSearchText] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string | undefined>(undefined);
  const [ipFilter, setIpFilter] = useState<string | undefined>(undefined);
  const [maxLength, setMaxLength] = useState<number | undefined>(undefined);
  const [maxWidth, setMaxWidth] = useState<number | undefined>(undefined);
  const [maxHeight, setMaxHeight] = useState<number | undefined>(undefined);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedProp, setSelectedProp] = useState<PropData | null>(null);
  const [saving, setSaving] = useState(false);
  const [editingDim, setEditingDim] = useState<{ propId: string; field: 'length_cm' | 'width_cm' | 'height_cm' } | null>(null);
  const [form] = Form.useForm();

  const fetchProps = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiClient.get<PropData[]>('/props');
      setProps(res.data);
    } catch {
      message.error('無法載入道具列表');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchProps();
  }, [fetchProps]);

  const categories = useMemo(
    () => [...new Set(props.map((p) => p.category).filter(Boolean))] as string[],
    [props],
  );

  const ipAffinities = useMemo(
    () => [...new Set(props.map((p) => p.ip_affinity).filter(Boolean))] as string[],
    [props],
  );

  const filteredProps = useMemo(() => {
    const lowerSearch = searchText.toLowerCase();
    return props.filter((p) => {
      if (
        searchText &&
        !(p.name ?? '').toLowerCase().includes(lowerSearch) &&
        !p.prop_id.toLowerCase().includes(lowerSearch)
      ) {
        return false;
      }
      if (categoryFilter && p.category !== categoryFilter) return false;
      if (ipFilter && p.ip_affinity !== ipFilter) return false;
      if (maxLength !== undefined && parseFloat(p.length_cm ?? '0') > maxLength) return false;
      if (maxWidth !== undefined && parseFloat(p.width_cm ?? '0') > maxWidth) return false;
      if (maxHeight !== undefined && parseFloat(p.height_cm ?? '0') > maxHeight) return false;
      return true;
    });
  }, [props, searchText, categoryFilter, ipFilter, maxLength, maxWidth, maxHeight]);

  const categoryBreakdown = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const p of filteredProps) {
      const cat = p.category ?? '未分類';
      counts[cat] = (counts[cat] ?? 0) + 1;
    }
    return counts;
  }, [filteredProps]);

  const handleRowClick = (record: PropData) => {
    setSelectedProp(record);
    form.setFieldsValue(record);
    setDrawerOpen(true);
  };

  const handleSave = async () => {
    if (!selectedProp) return;
    setSaving(true);
    try {
      const values = form.getFieldsValue() as PropUpdate;
      await apiClient.patch(`/props/${selectedProp.prop_id}`, values);
      message.success('已儲存變更');
      setDrawerOpen(false);
      setSelectedProp(null);
      await fetchProps();
    } catch {
      message.error('儲存失敗');
    } finally {
      setSaving(false);
    }
  };

  const handleDrawerClose = () => {
    setDrawerOpen(false);
    setSelectedProp(null);
    form.resetFields();
  };

  const handleDimSave = async (propId: string, field: 'length_cm' | 'width_cm' | 'height_cm', value: string) => {
    try {
      await apiClient.patch(`/props/${propId}`, { [field]: value });
      setProps((prev) => prev.map((p) => p.prop_id === propId ? { ...p, [field]: value } : p));
      message.success('尺寸已更新');
    } catch {
      message.error('更新失敗');
    }
    setEditingDim(null);
  };

  const renderDimCell = (record: PropData, field: 'length_cm' | 'width_cm' | 'height_cm', label: string) => {
    const isEditing = editingDim?.propId === record.prop_id && editingDim?.field === field;
    const value = record[field] ?? '-';
    if (isEditing) {
      return (
        <Input
          size="small"
          style={{ width: 60 }}
          defaultValue={record[field] ?? ''}
          autoFocus
          onPressEnter={(e) => {
            handleDimSave(record.prop_id, field, (e.target as HTMLInputElement).value);
          }}
          onBlur={(e) => {
            handleDimSave(record.prop_id, field, e.target.value);
          }}
          onClick={(e) => e.stopPropagation()}
        />
      );
    }
    return (
      <span
        title={`點擊修改${label}`}
        style={{ cursor: 'pointer', borderBottom: '1px dashed #ccc' }}
        onClick={(e) => {
          e.stopPropagation();
          setEditingDim({ propId: record.prop_id, field });
        }}
      >
        {value}
      </span>
    );
  };

  const columns: ColumnsType<PropData> = [
    {
      title: '編號',
      dataIndex: 'prop_id',
      key: 'prop_id',
      width: 100,
    },
    {
      title: '名稱',
      dataIndex: 'name',
      key: 'name',
      ellipsis: true,
      render: (name: string | null, record: PropData) => {
        const displayName = name ?? '-';
        if (record.image_url) {
          return (
            <Popover
              content={
                <img
                  src={record.image_url}
                  alt={displayName}
                  style={{ maxWidth: 300, maxHeight: 300, objectFit: 'contain' }}
                />
              }
              title={displayName}
              trigger="hover"
              placement="right"
            >
              <span style={{ cursor: 'pointer', color: '#1890ff' }}>{displayName}</span>
            </Popover>
          );
        }
        return displayName;
      },
    },
    {
      title: '類別',
      dataIndex: 'category',
      key: 'category',
      width: 100,
      render: (cat: string | null) =>
        cat ? <Tag color={getCategoryColor(cat)}>{cat}</Tag> : '-',
    },
    {
      title: '長',
      key: 'length_cm',
      width: 70,
      render: (_: unknown, record: PropData) => renderDimCell(record, 'length_cm', '長'),
    },
    {
      title: '寬',
      key: 'width_cm',
      width: 70,
      render: (_: unknown, record: PropData) => renderDimCell(record, 'width_cm', '寬'),
    },
    {
      title: '高',
      key: 'height_cm',
      width: 70,
      render: (_: unknown, record: PropData) => renderDimCell(record, 'height_cm', '高'),
    },
    {
      title: '功能標籤',
      dataIndex: 'function_tag',
      key: 'function_tag',
      width: 110,
      render: (tag: string | null) => (tag ? <Tag>{tag}</Tag> : '-'),
    },
    {
      title: 'IP歸屬',
      dataIndex: 'ip_affinity',
      key: 'ip_affinity',
      width: 110,
      render: (ip: string | null) => (ip ? <Tag color="geekblue">{ip}</Tag> : '-'),
    },
    {
      title: '數量',
      dataIndex: 'available_qty',
      key: 'available_qty',
      width: 80,
      render: (qty: string | null) => qty ?? '-',
    },
    {
      title: '防火材質',
      dataIndex: 'fire_retardant',
      key: 'fire_retardant',
      width: 100,
      render: (val: string | null) => getFireRetardantTag(val),
    },
    {
      title: '電力',
      key: 'power',
      width: 140,
      render: (_: unknown, record: PropData) => formatPower(record),
    },
    {
      title: '可移動性',
      dataIndex: 'mobility',
      key: 'mobility',
      width: 100,
      render: (val: string | null) => val ?? '-',
    },
  ];

  return (
    <div style={{ maxWidth: 1200, margin: '40px auto', padding: '0 24px' }}>
      <Space style={{ width: '100%', justifyContent: 'space-between', marginBottom: 24 }}>
        <Title level={2} style={{ margin: 0 }}>
          道具庫管理
        </Title>
        <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/')}>
          返回專案列表
        </Button>
      </Space>

      {/* Stats bar */}
      <Card style={{ marginBottom: 16 }}>
        <Row gutter={16} align="middle">
          <Col>
            <Statistic title="道具總數" value={filteredProps.length} />
          </Col>
          {Object.entries(categoryBreakdown).map(([cat, count]) => (
            <Col key={cat}>
              <Statistic
                title={cat}
                value={count}
                valueStyle={{ fontSize: 16 }}
              />
            </Col>
          ))}
        </Row>
      </Card>

      {/* Filters */}
      <Space style={{ marginBottom: 8, flexWrap: 'wrap' }}>
        <Input
          placeholder="搜尋名稱或編號"
          prefix={<SearchOutlined />}
          allowClear
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          style={{ width: 240 }}
        />
        <Select
          placeholder="篩選類別"
          allowClear
          value={categoryFilter}
          onChange={setCategoryFilter}
          style={{ width: 160 }}
          options={categories.map((c) => ({ label: c, value: c }))}
        />
        <Select
          placeholder="篩選 IP 歸屬"
          allowClear
          value={ipFilter}
          onChange={setIpFilter}
          style={{ width: 160 }}
          options={ipAffinities.map((ip) => ({ label: ip, value: ip }))}
        />
      </Space>
      <Space style={{ marginBottom: 16, flexWrap: 'wrap' }}>
        <InputNumber
          placeholder="最大長度"
          value={maxLength}
          onChange={(v) => setMaxLength(v ?? undefined)}
          min={0}
          style={{ width: 130 }}
          addonAfter="cm"
        />
        <InputNumber
          placeholder="最大寬度"
          value={maxWidth}
          onChange={(v) => setMaxWidth(v ?? undefined)}
          min={0}
          style={{ width: 130 }}
          addonAfter="cm"
        />
        <InputNumber
          placeholder="最大高度"
          value={maxHeight}
          onChange={(v) => setMaxHeight(v ?? undefined)}
          min={0}
          style={{ width: 130 }}
          addonAfter="cm"
        />
      </Space>

      <Table<PropData>
        columns={columns}
        dataSource={filteredProps}
        rowKey="prop_id"
        loading={loading}
        pagination={{ pageSize: 50, showSizeChanger: true, showTotal: (total) => `共 ${total} 筆` }}
        scroll={{ x: 1100 }}
        onRow={(record) => ({
          onClick: () => handleRowClick(record),
          style: { cursor: 'pointer' },
        })}
        locale={{
          emptyText: (
            <div style={{ padding: 48, textAlign: 'center' }}>
              <p style={{ color: '#999' }}>尚無道具資料</p>
            </div>
          ),
        }}
      />

      {/* Edit Drawer */}
      <Drawer
        title={selectedProp ? `編輯道具 - ${selectedProp.name ?? selectedProp.prop_id}` : '編輯道具'}
        placement="right"
        width={480}
        open={drawerOpen}
        onClose={handleDrawerClose}
        extra={
          <Space>
            <Button onClick={handleDrawerClose}>取消</Button>
            <Button type="primary" loading={saving} onClick={handleSave}>
              儲存
            </Button>
          </Space>
        }
      >
        <Form form={form} layout="vertical">
          <Form.Item label="編號">
            <Input value={selectedProp?.prop_id} disabled />
          </Form.Item>
          <Form.Item label="名稱" name="name">
            <Input />
          </Form.Item>
          <Form.Item label="類別" name="category">
            <Input />
          </Form.Item>
          <Form.Item label="數量" name="available_qty">
            <Input />
          </Form.Item>
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item label="長 (cm)" name="length_cm">
                <Input />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item label="寬 (cm)" name="width_cm">
                <Input />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item label="高 (cm)" name="height_cm">
                <Input />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item label="功能標籤" name="function_tag">
            <Input />
          </Form.Item>
          <Form.Item label="IP 歸屬" name="ip_affinity">
            <Input />
          </Form.Item>
          <Form.Item label="庫存狀態" name="stock_status">
            <Input />
          </Form.Item>
          <Form.Item label="防火材質" name="fire_retardant">
            <Select
              allowClear
              options={[
                { label: '是', value: '是' },
                { label: '否', value: '否' },
                { label: '待確認', value: '待確認' },
              ]}
            />
          </Form.Item>
          <Form.Item label="使用類型" name="usage_type">
            <Input />
          </Form.Item>
          <Form.Item label="可移動性" name="mobility">
            <Input />
          </Form.Item>
          <Row gutter={12}>
            <Col span={8}>
              <Form.Item label="電壓 (V)" name="voltage_v">
                <Input />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item label="功率 (W)" name="power_w">
                <Input />
              </Form.Item>
            </Col>
            <Col span={8}>
              <Form.Item label="電流 (A)" name="current_a">
                <Input />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item label="圖片網址" name="image_url">
            <Input placeholder="https://..." />
          </Form.Item>
          {selectedProp?.image_url && (
            <div style={{ marginBottom: 16, textAlign: 'center' }}>
              <img
                src={selectedProp.image_url}
                alt={selectedProp.name ?? ''}
                style={{ maxWidth: '100%', maxHeight: 200, objectFit: 'contain', borderRadius: 4, border: '1px solid #f0f0f0' }}
              />
            </div>
          )}
          <Form.Item label="備註" name="notes">
            <Input.TextArea rows={3} />
          </Form.Item>
        </Form>
      </Drawer>
    </div>
  );
}

export default PropList;
