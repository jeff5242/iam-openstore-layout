import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Card,
  Checkbox,
  InputNumber,
  Slider,
  Table,
  Input,
  Select,
  Tag,
  Badge,
  Space,
  Row,
  Col,
  Typography,
  Button,
  Divider,
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { WarningOutlined } from '@ant-design/icons';
import apiClient from '../../api/client';

const { Title, Text } = Typography;
const { TextArea } = Input;

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface VenueDataShape {
  dimensions_json: { width_cm: number; depth_cm: number; ceiling_cm: number };
  entrances_json: unknown[];
  obstacles_json: unknown[];
  electrical_json: unknown;
}

interface IPConfigProps {
  projectId: string;
  venueId?: string;
  venueData?: VenueDataShape | null;
  onNext: () => void;
  onPrev: () => void;
}

interface IPBrand {
  key: string;
  name: string;
  selected: boolean;
  ratio: number;
}

interface PropRecord {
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
  fire_retardant: string;
  usage_type: string;
  mobility: string;
  ip_affinity: string;
}

interface SavedIPConfig {
  brands: Array<{ key: string; name: string; ratio: number }>;
  selected_prop_ids: string[];
  special_requirements: string;
}

interface ProjectResponse {
  id: string;
  ip_config_json?: SavedIPConfig | null;
  special_requirements?: string | null;
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const DEFAULT_BRANDS: IPBrand[] = [
  { key: 'miffy', name: 'Miffy', selected: false, ratio: 0 },
  { key: 'moomin', name: 'Moomin', selected: false, ratio: 0 },
  { key: 'brunch_brother', name: 'Brunch Brother', selected: false, ratio: 0 },
  { key: 'snoopy', name: 'Snoopy', selected: false, ratio: 0 },
  { key: 'sanrio', name: '三麗鷗', selected: false, ratio: 0 },
  { key: 'chibi_maruko', name: '櫻桃小丸子', selected: false, ratio: 0 },
  { key: 'emoji', name: 'Emoji', selected: false, ratio: 0 },
  { key: 'marusin', name: '丸真', selected: false, ratio: 0 },
];

const BRAND_COLORS: Record<string, string> = {
  miffy: '#FFB800',
  moomin: '#5B9BD5',
  brunch_brother: '#FF6B6B',
  snoopy: '#4CAF50',
  sanrio: '#FF69B4',
  chibi_maruko: '#FF8C00',
  emoji: '#9C27B0',
  marusin: '#00BCD4',
};

const CATEGORY_OPTIONS = [
  { label: '結構', value: '結構' },
  { label: '機台', value: '機台' },
  { label: '展場道具', value: '展場道具' },
  { label: '商售道具', value: '商售道具' },
  { label: '木作裝飾', value: '木作裝飾' },
  { label: 'FRP', value: 'FRP' },
  { label: '櫃體', value: '櫃體' },
  { label: '輕食設備', value: '輕食設備' },
];

const IP_AFFINITY_OPTIONS = [
  { label: '全部', value: '' },
  { label: '通用', value: '通用' },
  { label: '客製:miffy', value: '客製:miffy' },
  { label: '客製:moomin', value: '客製:moomin' },
  { label: '客製:BB', value: '客製:BB' },
];

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function cmToM(cm: number): string {
  return (cm / 100).toFixed(2);
}

function buildAffinityKeywords(brands: readonly IPBrand[]): string[] {
  const keywords: string[] = ['通用'];
  for (const b of brands) {
    if (!b.selected) continue;
    if (b.key === 'brunch_brother') {
      keywords.push('客製:BB');
    } else {
      keywords.push(`客製:${b.key}`);
    }
  }
  return keywords;
}

// ---------------------------------------------------------------------------
// Zone bar visualisation
// ---------------------------------------------------------------------------

interface ZoneBarProps {
  brands: readonly IPBrand[];
  venueWidthCm: number;
}

function ZoneBar({ brands, venueWidthCm }: ZoneBarProps) {
  const activeBrands = brands.filter((b) => b.selected && b.ratio > 0);

  if (activeBrands.length === 0) {
    return (
      <Text type="secondary" style={{ fontSize: 12 }}>
        請選擇品牌並設定比例以預覽區域劃分
      </Text>
    );
  }

  const totalRatio = activeBrands.reduce((sum, b) => sum + b.ratio, 0);

  return (
    <div>
      <div
        style={{
          display: 'flex',
          height: 36,
          borderRadius: 6,
          overflow: 'hidden',
          border: '1px solid #d9d9d9',
        }}
      >
        {activeBrands.map((b) => {
          const pct = totalRatio > 0 ? (b.ratio / totalRatio) * 100 : 0;
          const widthM = totalRatio > 0
            ? ((b.ratio / totalRatio) * venueWidthCm) / 100
            : 0;
          return (
            <div
              key={b.key}
              style={{
                width: `${pct}%`,
                background: BRAND_COLORS[b.key] ?? '#999',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#fff',
                fontSize: 11,
                fontWeight: 600,
                minWidth: pct > 5 ? undefined : 0,
                overflow: 'hidden',
                whiteSpace: 'nowrap',
              }}
              title={`${b.name}: ${widthM.toFixed(2)}m (${b.ratio}%)`}
            >
              {pct > 8 ? `${b.name} ${widthM.toFixed(1)}m` : ''}
            </div>
          );
        })}
      </div>
      <div style={{ display: 'flex', marginTop: 4 }}>
        {activeBrands.map((b) => {
          const pct = totalRatio > 0 ? (b.ratio / totalRatio) * 100 : 0;
          return (
            <div
              key={b.key}
              style={{
                width: `${pct}%`,
                textAlign: 'center',
                fontSize: 10,
                color: '#8c8c8c',
              }}
            >
              {pct > 8 ? `${b.ratio}%` : ''}
            </div>
          );
        })}
      </div>
      <Text type="secondary" style={{ fontSize: 12, marginTop: 2, display: 'block' }}>
        場地寬度：{cmToM(venueWidthCm)}m
      </Text>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Fire retardant tag
// ---------------------------------------------------------------------------

function FireRetardantTag({ value }: { value: string }) {
  if (value === '是') return <Tag color="green">是</Tag>;
  if (value === '否') return <Tag color="red">否</Tag>;
  return <Tag color="orange">待確認</Tag>;
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

function IPConfig({ projectId, venueData, onNext, onPrev }: IPConfigProps) {
  const [brands, setBrands] = useState<IPBrand[]>(DEFAULT_BRANDS);
  const [selectedPropIds, setSelectedPropIds] = useState<string[]>([]);
  const [specialRequirements, setSpecialRequirements] = useState('');
  const [props, setProps] = useState<PropRecord[]>([]);
  const [propsLoading, setPropsLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [initialLoaded, setInitialLoaded] = useState(false);

  // Filters
  const [categoryFilter, setCategoryFilter] = useState<string | undefined>(undefined);
  const [functionTagSearch, setFunctionTagSearch] = useState('');
  const [affinityFilter, setAffinityFilter] = useState('');
  const [idNameSearch, setIdNameSearch] = useState('');
  const [maxWidthCm, setMaxWidthCm] = useState<number | undefined>(undefined);
  const [maxDepthCm, setMaxDepthCm] = useState<number | undefined>(undefined);
  const [maxHeightCm, setMaxHeightCm] = useState<number | undefined>(undefined);

  // ---- Venue width ----
  const venueWidthCm = venueData?.dimensions_json?.width_cm ?? 1000;

  // ---- Load existing project config ----
  useEffect(() => {
    if (!projectId || initialLoaded) return;

    const loadConfig = async () => {
      try {
        const res = await apiClient.get<ProjectResponse>(`/projects/${projectId}`);
        const config = res.data.ip_config_json;
        if (config) {
          const restoredBrands = DEFAULT_BRANDS.map((db) => {
            const saved = config.brands.find((sb) => sb.key === db.key);
            if (saved) {
              return { ...db, selected: true, ratio: saved.ratio };
            }
            return db;
          });
          setBrands(restoredBrands);
          setSelectedPropIds(config.selected_prop_ids ?? []);
          setSpecialRequirements(config.special_requirements ?? '');
        }
        if (res.data.special_requirements) {
          setSpecialRequirements((prev) => prev || res.data.special_requirements || '');
        }
      } catch {
        // Project may not have config yet; ignore
      } finally {
        setInitialLoaded(true);
      }
    };

    loadConfig();
  }, [projectId, initialLoaded]);

  // ---- Load props ----
  useEffect(() => {
    const fetchProps = async () => {
      setPropsLoading(true);
      try {
        const res = await apiClient.get<PropRecord[]>('/props');
        setProps(res.data);
      } catch {
        message.error('無法載入道具清單');
      } finally {
        setPropsLoading(false);
      }
    };

    fetchProps();
  }, []);

  // ---- Brand handlers ----
  const handleBrandToggle = useCallback((key: string, checked: boolean) => {
    setBrands((prev) =>
      prev.map((b) =>
        b.key === key ? { ...b, selected: checked, ratio: checked ? b.ratio || 0 : 0 } : b,
      ),
    );
  }, []);

  const handleRatioChange = useCallback((key: string, value: number) => {
    setBrands((prev) =>
      prev.map((b) => (b.key === key ? { ...b, ratio: value } : b)),
    );
  }, []);

  // ---- Ratio validation ----
  const selectedBrands = useMemo(() => brands.filter((b) => b.selected), [brands]);
  const totalRatio = useMemo(
    () => selectedBrands.reduce((sum, b) => sum + b.ratio, 0),
    [selectedBrands],
  );
  const isRatioValid = selectedBrands.length === 0 || totalRatio === 100;

  // ---- Affinity keywords for highlighting ----
  const affinityKeywords = useMemo(() => buildAffinityKeywords(brands), [brands]);

  // ---- Filtered props ----
  const filteredProps = useMemo(() => {
    return props.filter((p) => {
      if (idNameSearch) {
        const keyword = idNameSearch.toLowerCase();
        if (
          !p.prop_id.toLowerCase().includes(keyword) &&
          !p.name.toLowerCase().includes(keyword)
        ) return false;
      }
      if (categoryFilter && p.category !== categoryFilter) return false;
      if (functionTagSearch && !p.function_tag?.includes(functionTagSearch)) return false;
      if (affinityFilter && p.ip_affinity !== affinityFilter) return false;
      if (maxWidthCm !== undefined && p.width_cm > maxWidthCm) return false;
      if (maxDepthCm !== undefined && p.length_cm > maxDepthCm) return false;
      if (maxHeightCm !== undefined && p.height_cm > maxHeightCm) return false;
      return true;
    });
  }, [props, idNameSearch, categoryFilter, functionTagSearch, affinityFilter, maxWidthCm, maxDepthCm, maxHeightCm]);

  // ---- Table columns ----
  const columns: ColumnsType<PropRecord> = useMemo(
    () => [
      {
        title: 'ID',
        dataIndex: 'prop_id',
        key: 'prop_id',
        width: 80,
        fixed: 'left' as const,
      },
      {
        title: '名稱',
        dataIndex: 'name',
        key: 'name',
        width: 140,
      },
      {
        title: '類別',
        dataIndex: 'category',
        key: 'category',
        width: 100,
      },
      {
        title: '尺寸 (W×D×H)',
        key: 'dimensions',
        width: 130,
        render: (_: unknown, record: PropRecord) =>
          `${record.width_cm}×${record.length_cm}×${record.height_cm}`,
      },
      {
        title: '功能標籤',
        dataIndex: 'function_tag',
        key: 'function_tag',
        width: 120,
      },
      {
        title: 'IP適配度',
        dataIndex: 'ip_affinity',
        key: 'ip_affinity',
        width: 120,
        render: (val: string) => {
          if (val === '通用') return <Tag color="blue">通用</Tag>;
          if (val?.startsWith('客製:')) return <Tag color="purple">{val}</Tag>;
          return <Tag>{val ?? '-'}</Tag>;
        },
      },
      {
        title: '防火材質',
        dataIndex: 'fire_retardant',
        key: 'fire_retardant',
        width: 90,
        render: (val: string) => <FireRetardantTag value={val} />,
      },
      {
        title: '可用數量',
        dataIndex: 'available_qty',
        key: 'available_qty',
        width: 90,
        sorter: (a: PropRecord, b: PropRecord) => a.available_qty - b.available_qty,
      },
    ],
    [],
  );

  // ---- Row class for affinity highlighting ----
  const rowClassName = useCallback(
    (record: PropRecord): string => {
      if (affinityKeywords.includes(record.ip_affinity)) {
        return 'ip-affinity-highlight';
      }
      return '';
    },
    [affinityKeywords],
  );

  // ---- Save ----
  const handleSave = useCallback(async (): Promise<boolean> => {
    if (!isRatioValid) {
      message.warning('IP 品牌比例總和必須為 100%');
      return false;
    }

    setSaving(true);
    try {
      const payload = {
        ip_config_json: {
          brands: selectedBrands.map((b) => ({ key: b.key, name: b.name, ratio: b.ratio })),
          selected_prop_ids: selectedPropIds,
          special_requirements: specialRequirements,
        },
        special_requirements: specialRequirements,
      };
      await apiClient.patch(`/projects/${projectId}`, payload);
      message.success('佈置設定已儲存');
      return true;
    } catch (err: unknown) {
      const errorMessage =
        err instanceof Error ? err.message : '儲存失敗，請稍後再試';
      message.error(errorMessage);
      return false;
    } finally {
      setSaving(false);
    }
  }, [isRatioValid, selectedBrands, selectedPropIds, specialRequirements, projectId]);

  const handleNext = async () => {
    const ok = await handleSave();
    if (ok) {
      onNext();
    }
  };

  // ---- Render ----
  return (
    <Space direction="vertical" style={{ width: '100%' }} size="large">
      {/* ================================================================== */}
      {/* Section 1: IP 品牌與比例                                           */}
      {/* ================================================================== */}
      <Card>
        <Title level={4}>IP 品牌與比例</Title>
        <Row gutter={[16, 12]}>
          {brands.map((brand) => (
            <Col span={12} key={brand.key}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <Checkbox
                  checked={brand.selected}
                  onChange={(e) => handleBrandToggle(brand.key, e.target.checked)}
                >
                  <span style={{ fontWeight: brand.selected ? 600 : 400 }}>
                    {brand.name}
                  </span>
                </Checkbox>
                {brand.selected && (
                  <div style={{ flex: 1, display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Slider
                      min={0}
                      max={100}
                      value={brand.ratio}
                      onChange={(val) => handleRatioChange(brand.key, val)}
                      style={{ flex: 1, minWidth: 100 }}
                      tooltip={{ formatter: (val) => `${val}%` }}
                    />
                    <Text style={{ minWidth: 40, textAlign: 'right' }}>{brand.ratio}%</Text>
                  </div>
                )}
              </div>
            </Col>
          ))}
        </Row>

        {selectedBrands.length > 0 && (
          <>
            <Divider style={{ margin: '16px 0 12px' }} />
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <Text strong>比例總計：{totalRatio}%</Text>
              {!isRatioValid && (
                <Tag icon={<WarningOutlined />} color="warning">
                  總和需為 100%
                </Tag>
              )}
            </div>
            <ZoneBar brands={brands} venueWidthCm={venueWidthCm} />
          </>
        )}
      </Card>

      {/* ================================================================== */}
      {/* Section 2: 道具選取                                                */}
      {/* ================================================================== */}
      <Card>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <Title level={4} style={{ margin: 0 }}>道具選取</Title>
          <Badge
            count={`已選 ${selectedPropIds.length} 件 / 共 ${filteredProps.length} 件`}
            showZero
            style={{ backgroundColor: selectedPropIds.length > 0 ? '#1677ff' : '#d9d9d9' }}
          />
        </div>

        {/* Filter bar */}
        <Row gutter={[12, 12]} style={{ marginBottom: 8 }}>
          <Col span={6}>
            <Input
              allowClear
              placeholder="搜尋 ID 或名稱"
              value={idNameSearch}
              onChange={(e) => setIdNameSearch(e.target.value)}
            />
          </Col>
          <Col span={6}>
            <Select
              allowClear
              placeholder="依類別篩選"
              options={CATEGORY_OPTIONS}
              value={categoryFilter}
              onChange={(val) => setCategoryFilter(val)}
              style={{ width: '100%' }}
            />
          </Col>
          <Col span={6}>
            <Input
              allowClear
              placeholder="搜尋功能標籤"
              value={functionTagSearch}
              onChange={(e) => setFunctionTagSearch(e.target.value)}
            />
          </Col>
          <Col span={6}>
            <Select
              placeholder="IP適配度篩選"
              options={IP_AFFINITY_OPTIONS}
              value={affinityFilter}
              onChange={(val) => setAffinityFilter(val)}
              style={{ width: '100%' }}
            />
          </Col>
        </Row>
        <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
          <Col span={8}>
            <InputNumber
              placeholder="最大寬度 (cm)"
              value={maxWidthCm}
              onChange={(val) => setMaxWidthCm(val ?? undefined)}
              min={0}
              style={{ width: '100%' }}
              addonAfter="W cm"
            />
          </Col>
          <Col span={8}>
            <InputNumber
              placeholder="最大深度 (cm)"
              value={maxDepthCm}
              onChange={(val) => setMaxDepthCm(val ?? undefined)}
              min={0}
              style={{ width: '100%' }}
              addonAfter="D cm"
            />
          </Col>
          <Col span={8}>
            <InputNumber
              placeholder="最大高度 (cm)"
              value={maxHeightCm}
              onChange={(val) => setMaxHeightCm(val ?? undefined)}
              min={0}
              style={{ width: '100%' }}
              addonAfter="H cm"
            />
          </Col>
        </Row>

        <style>{`
          .ip-affinity-highlight {
            background-color: #e6f4ff !important;
          }
          .ip-affinity-highlight:hover > td {
            background-color: #bae0ff !important;
          }
        `}</style>

        <Table<PropRecord>
          columns={columns}
          dataSource={filteredProps}
          rowKey="prop_id"
          loading={propsLoading}
          rowClassName={rowClassName}
          rowSelection={{
            selectedRowKeys: selectedPropIds,
            onChange: (keys) => setSelectedPropIds(keys as string[]),
            preserveSelectedRowKeys: true,
          }}
          pagination={{ pageSize: 15, showSizeChanger: true, showTotal: (total) => `共 ${total} 件道具` }}
          size="small"
          scroll={{ x: 900 }}
        />
      </Card>

      {/* ================================================================== */}
      {/* Section 3: 特殊需求                                                */}
      {/* ================================================================== */}
      <Card>
        <Title level={4}>特殊需求</Title>
        <TextArea
          rows={4}
          value={specialRequirements}
          onChange={(e) => setSpecialRequirements(e.target.value)}
          placeholder={
            '請輸入特殊需求，例如：\n' +
            '• 收銀區需在中間偏後位置\n' +
            '• 拍貼機需獨立空間\n' +
            '• 入口處需要大型打卡景觀'
          }
          maxLength={2000}
          showCount
        />
      </Card>

      {/* ================================================================== */}
      {/* Navigation                                                         */}
      {/* ================================================================== */}
      <Space>
        <Button onClick={onPrev}>上一步</Button>
        <Button type="primary" onClick={handleNext} loading={saving}>
          下一步：生成佈局
        </Button>
      </Space>
    </Space>
  );
}

export default IPConfig;
