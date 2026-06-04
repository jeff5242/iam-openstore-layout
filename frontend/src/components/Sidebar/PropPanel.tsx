import { useState, useEffect, useMemo } from 'react';
import { Card, Input, Collapse, Button, Tag, Typography, Badge, Spin, Alert } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import apiClient from '../../api/client';

const { Search } = Input;

export interface PropData {
  prop_id: string;
  category: string;
  name: string;
  available_qty: number;
  length_cm: number;
  width_cm: number;
  height_cm: number;
  function_tag: string;
  voltage_v: number;
  power_w: number;
  current_a: number;
  ip_affinity: string;
  stock_status: string;
  fire_retardant: string;
  usage_type: string;
  mobility: string;
}

interface PropPanelProps {
  onAddProp: (prop: PropData) => void;
}

const FUNCTION_TAG_COLORS: Record<string, string> = {
  '打卡景觀': '#eb2f96',
  '背景裝飾': '#eb2f96',
  '商品陳列': '#52c41a',
  '商品展示': '#52c41a',
  '展示架': '#52c41a',
  '壁欄': '#52c41a',
  '中島': '#52c41a',
  '互動機台': '#722ed1',
  '互動投影': '#722ed1',
  '體驗區': '#722ed1',
  '扭蛋': '#fa8c16',
  '收銀設備': '#faad14',
  '收銀': '#faad14',
  '燈光投影': '#13c2c2',
  '燈光裝飾': '#13c2c2',
  '裝飾小物': '#13c2c2',
  '活動道具': '#13c2c2',
  '壁面結構': '#8c8c8c',
  '輕食區': '#8c8c8c',
  '監控設備': '#8c8c8c',
  '通訊設備': '#8c8c8c',
  '拍照點': '#f5222d',
};

const CATEGORY_COLORS: Record<string, string> = {
  '結構': '#8c8c8c',
  '機台': '#722ed1',
  '展示': '#52c41a',
  '收銀': '#faad14',
  'IP公仔/裝飾品': '#eb2f96',
  '配件': '#13c2c2',
  '家具': '#1890ff',
};

function getTagColor(tag: string): string {
  return FUNCTION_TAG_COLORS[tag] ?? '#8c8c8c';
}

function PropPanel({ onAddProp }: PropPanelProps) {
  const [searchText, setSearchText] = useState('');
  const [props, setProps] = useState<PropData[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    apiClient
      .get<PropData[]>('/props')
      .then((res) => {
        if (!cancelled) {
          setProps(res.data);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const message =
            err instanceof Error ? err.message : '無法載入道具資料';
          setError(message);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const filteredProps = useMemo(() => {
    if (!searchText) return props;
    const query = searchText.toLowerCase();
    return props.filter(
      (p) =>
        p.name.toLowerCase().includes(query) ||
        p.function_tag.toLowerCase().includes(query),
    );
  }, [props, searchText]);

  const groupedByCategory = useMemo(() => {
    const groups: Record<string, PropData[]> = {};
    for (const prop of filteredProps) {
      const cat = prop.category || '其他';
      if (!groups[cat]) {
        groups[cat] = [];
      }
      groups[cat].push(prop);
    }
    return groups;
  }, [filteredProps]);

  const collapseItems = Object.entries(groupedByCategory).map(
    ([category, items]) => ({
      key: category,
      label: (
        <span>
          <Tag color={CATEGORY_COLORS[category] ?? 'default'}>{category}</Tag>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            ({items.length})
          </Typography.Text>
        </span>
      ),
      children: (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {items.map((item) => (
            <div
              key={item.prop_id}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '4px 0',
                borderBottom: '1px solid #f0f0f0',
              }}
            >
              <div style={{ flex: 1, minWidth: 0 }}>
                <Typography.Text
                  style={{ fontSize: 12, display: 'block' }}
                  ellipsis
                >
                  {item.name}
                </Typography.Text>
                <div style={{ display: 'flex', gap: 4, alignItems: 'center', flexWrap: 'wrap' }}>
                  <Typography.Text type="secondary" style={{ fontSize: 10 }}>
                    {item.width_cm}x{item.length_cm} cm
                  </Typography.Text>
                  <Tag
                    color={getTagColor(item.function_tag)}
                    style={{ fontSize: 10, lineHeight: '16px', padding: '0 4px', margin: 0 }}
                  >
                    {item.function_tag}
                  </Tag>
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexShrink: 0 }}>
                <Badge
                  count={item.available_qty}
                  size="small"
                  style={{
                    backgroundColor: item.available_qty > 0 ? '#52c41a' : '#ff4d4f',
                  }}
                />
                <Button
                  type="text"
                  size="small"
                  icon={<PlusOutlined />}
                  disabled={item.available_qty <= 0}
                  onClick={() => onAddProp(item)}
                />
              </div>
            </div>
          ))}
        </div>
      ),
    }),
  );

  return (
    <Card title="道具列表" size="small" style={{ height: '100%', overflow: 'auto' }}>
      <Search
        placeholder="搜尋名稱或功能標籤..."
        value={searchText}
        onChange={(e) => setSearchText(e.target.value)}
        style={{ marginBottom: 12 }}
        allowClear
      />
      {loading && (
        <div style={{ textAlign: 'center', padding: 24 }}>
          <Spin tip="載入道具中..." />
        </div>
      )}
      {error && (
        <Alert
          message="載入失敗"
          description={error}
          type="error"
          showIcon
          style={{ marginBottom: 12 }}
        />
      )}
      {!loading && !error && (
        <Collapse
          size="small"
          defaultActiveKey={Object.keys(groupedByCategory)}
          items={collapseItems}
        />
      )}
    </Card>
  );
}

export default PropPanel;
