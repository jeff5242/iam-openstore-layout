import { useState, useRef, useEffect, useMemo } from 'react';
import { Stage, Layer, Rect, Text, Circle, Line, Group } from 'react-konva';
import { Button, Space, Card, message, Spin, Badge, Dropdown, Slider, Radio, Checkbox, Select, Collapse } from 'antd';
import type { MenuProps } from 'antd';
import {
  ZoomInOutlined,
  ZoomOutOutlined,
  FullscreenOutlined,
  ThunderboltOutlined,
  SaveOutlined,
  DownOutlined,
} from '@ant-design/icons';
import type Konva from 'konva';
import apiClient from '../../api/client';
import PropRect from './PropRect';
import PropPanel from '../Sidebar/PropPanel';
import type { PropData } from '../Sidebar/PropPanel';
import PropertyPanel from '../Sidebar/PropertyPanel';

interface Entrance {
  id: string;
  wall: string;
  offset_cm: number;
  width_cm: number;
  label?: string;
}

interface Obstacle {
  id: string;
  x_cm: number;
  y_cm: number;
  width_cm: number;
  depth_cm: number;
}

interface VenueData {
  id?: string;
  name?: string;
  dimensions_json: {
    width_cm: number;
    depth_cm: number;
    ceiling_cm: number;
  };
  entrances_json: Entrance[];
  obstacles_json: Obstacle[];
  electrical_json: { circuits: Array<{ id: string; wall: string; offset_cm: number; voltage: number; ampere: number }> };
}

interface LayoutCanvasProps {
  projectId: string;
  venueId?: string;
  venueData?: VenueData | null;
  onNext: () => void;
  onPrev: () => void;
}

interface PlacedProp {
  id: string;
  prop_id: string;
  name: string;
  category: string;
  x: number;
  y: number;
  width: number;
  height: number;
  length_cm: number;
  width_cm: number;
  height_cm: number;
  function_tag: string;
  voltage_v: number;
  power_w: number;
  current_a: number;
  fire_retardant: string;
  usage_type: string;
  mobility: string;
  zone_ip?: string;
}

interface GeneratedProp {
  prop_id: string;
  name: string;
  x_cm: number;
  y_cm: number;
  zone_ip: string;
  rotated: boolean;
  width_cm: number;
  depth_cm: number;
  function_tag?: string;
}

interface FireWarning {
  code: string;
  severity: string;
  title: string;
  message: string;
  regulation: string;
  suggestion: string;
}

const CANVAS_PADDING = 40;
const SCALE_STEP = 0.1;

const ZONE_COLORS: Record<string, string> = {
  miffy: 'rgba(255, 165, 0, 0.08)',
  moomin: 'rgba(100, 149, 237, 0.08)',
  brunch_brother: 'rgba(144, 238, 144, 0.08)',
};

function LayoutCanvas({ projectId, venueData, onNext, onPrev }: LayoutCanvasProps) {
  const stageRef = useRef<Konva.Stage>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [containerWidth, setContainerWidth] = useState(1200);
  const [scale, setScale] = useState(1);
  const [placedProps, setPlacedProps] = useState<PlacedProp[]>([]);
  const [selectedPropId, setSelectedPropId] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);
  const [fireWarnings, setFireWarnings] = useState<FireWarning[]>([]);
  const [saving, setSaving] = useState(false);
  const [lastLayoutMode, setLastLayoutMode] = useState<string>('grid');
  const [aisleWidth, setAisleWidth] = useState<number>(140);
  const [strategy, setStrategy] = useState<string>('department_store');
  const [comboConfig, setComboConfig] = useState({
    checkout: true, checkout_mode: 'shared',
    gacha: true, small_gacha: true, wall_shelves: true,
    photo_booth: true, center_island: true, entrance_landmark: true,
    brand_boundary: false, frp_photo_spots: true, diy_zone: false, projection_zone: false,
  });

  // Auto-measure container width
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        setContainerWidth(entry.contentRect.width);
      }
    });
    ro.observe(el);
    setContainerWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  // Calculate scale factor: how many pixels per cm — fit to container
  const dims = venueData?.dimensions_json;
  const venueWidthCm = dims?.width_cm ?? 2000;
  const venueDepthCm = dims?.depth_cm ?? 1600;

  const pxPerCm = useMemo(() => {
    // Fit to container width; allow vertical scroll if needed
    const availableWidth = Math.max(containerWidth - CANVAS_PADDING * 2 - 40, 400);
    return availableWidth / venueWidthCm;
  }, [venueWidthCm, containerWidth]);

  const canvasVenueW = venueWidthCm * pxPerCm;
  const canvasVenueH = venueDepthCm * pxPerCm;
  const stageWidth = canvasVenueW + CANVAS_PADDING * 2;
  const stageHeight = canvasVenueH + CANVAS_PADDING * 2;

  // Load existing layout if project already has one
  useEffect(() => {
    const loadExistingLayout = async () => {
      try {
        const res = await apiClient.get(`/projects/${projectId}`);
        const layoutData = res.data.layout_data_json;
        if (layoutData?.placed_props?.length) {
          const loaded: PlacedProp[] = layoutData.placed_props.map((p: GeneratedProp, i: number) => ({
            id: `gen-${i}`,
            prop_id: p.prop_id,
            name: p.name,
            category: '',
            x: CANVAS_PADDING + p.x_cm * pxPerCm,
            y: CANVAS_PADDING + p.y_cm * pxPerCm,
            width: p.width_cm * pxPerCm,
            height: p.depth_cm * pxPerCm,
            length_cm: p.depth_cm,
            width_cm: p.width_cm,
            height_cm: 0,
            function_tag: p.function_tag || '',
            voltage_v: 0,
            power_w: 0,
            current_a: 0,
            fire_retardant: '',
            usage_type: '',
            mobility: '',
            zone_ip: p.zone_ip,
          }));
          setPlacedProps(loaded);
        }
        if (res.data.fire_warnings_json?.length) {
          setFireWarnings(res.data.fire_warnings_json);
        }
      } catch {
        // No existing layout — that's fine
      }
    };
    loadExistingLayout();
  }, [projectId, pxPerCm]);

  const handleZoomIn = () => setScale((s) => Math.min(s + SCALE_STEP, 3));
  const handleZoomOut = () => setScale((s) => Math.max(s - SCALE_STEP, 0.3));
  const handleResetZoom = () => setScale(1);

  const handleAddProp = (prop: PropData) => {
    const w = (prop.width_cm || 60) * pxPerCm;
    const h = (prop.length_cm || 60) * pxPerCm;
    const newProp: PlacedProp = {
      id: `prop-${Date.now()}`,
      prop_id: prop.prop_id,
      name: prop.name,
      category: prop.category,
      x: CANVAS_PADDING + 50 + Math.random() * (canvasVenueW - 100),
      y: CANVAS_PADDING + 50 + Math.random() * (canvasVenueH - 100),
      width: w,
      height: h,
      length_cm: prop.length_cm,
      width_cm: prop.width_cm,
      height_cm: prop.height_cm,
      function_tag: prop.function_tag,
      voltage_v: prop.voltage_v,
      power_w: prop.power_w,
      current_a: prop.current_a,
      fire_retardant: prop.fire_retardant,
      usage_type: prop.usage_type,
      mobility: prop.mobility,
    };
    setPlacedProps((prev) => [...prev, newProp]);
  };

  const handlePropDragEnd = (id: string, x: number, y: number) => {
    setPlacedProps((prev) =>
      prev.map((p) => (p.id === id ? { ...p, x, y } : p))
    );
  };

  const handleGenerate = async (mode: string = 'grid') => {
    setGenerating(true);
    setLastLayoutMode(mode);
    try {
      const res = await apiClient.post(`/projects/${projectId}/generate`, {
        layout_mode: mode,
        aisle_width_cm: aisleWidth,
        strategy,
        combo_config: comboConfig,
      });
      const generated: GeneratedProp[] = res.data.placed_props;
      const newProps: PlacedProp[] = generated.map((p, i) => ({
        id: `gen-${i}`,
        prop_id: p.prop_id,
        name: p.name,
        category: '',
        x: CANVAS_PADDING + p.x_cm * pxPerCm,
        y: CANVAS_PADDING + p.y_cm * pxPerCm,
        width: p.width_cm * pxPerCm,
        height: p.depth_cm * pxPerCm,
        length_cm: p.depth_cm,
        width_cm: p.width_cm,
        height_cm: 0,
        function_tag: p.function_tag || '',
        voltage_v: 0,
        power_w: 0,
        current_a: 0,
        fire_retardant: '',
        usage_type: '',
        mobility: '',
        zone_ip: p.zone_ip,
      }));
      setPlacedProps(newProps);
      setFireWarnings(res.data.fire_warnings ?? []);
      message.success(`自動排版完成：放置 ${generated.length} 件道具`);
    } catch {
      message.error('自動排版失敗，請確認後端服務已啟動');
    } finally {
      setGenerating(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const layoutData = {
        placed_props: placedProps.map((p) => ({
          prop_id: p.prop_id,
          name: p.name,
          x_cm: (p.x - CANVAS_PADDING) / pxPerCm,
          y_cm: (p.y - CANVAS_PADDING) / pxPerCm,
          zone_ip: p.zone_ip ?? '',
          rotated: false,
          width_cm: p.width_cm,
          depth_cm: p.length_cm,
        })),
      };
      await apiClient.patch(`/projects/${projectId}`, {
        layout_data_json: layoutData,
        fire_warnings_json: fireWarnings,
      });
      message.success('佈局已儲存');
    } catch {
      message.error('儲存失敗');
    } finally {
      setSaving(false);
    }
  };

  const selectedProp = placedProps.find((p) => p.id === selectedPropId) ?? null;

  // Entrance rendering helpers
  const entrances = venueData?.entrances_json ?? [];
  const obstacles = venueData?.obstacles_json ?? [];
  const circuits = venueData?.electrical_json?.circuits ?? [];

  const criticalWarnings = fireWarnings.filter((w) => w.severity === 'critical').length;
  const warningCount = fireWarnings.filter((w) => w.severity === 'warning').length;

  return (
    <div style={{ display: 'flex', gap: 16 }}>
      {/* Left sidebar — prop list */}
      <div style={{ width: 260, flexShrink: 0, maxHeight: '80vh', overflowY: 'auto' }}>
        <PropPanel onAddProp={handleAddProp} />
      </div>

      {/* Canvas area */}
      <div ref={containerRef} style={{ flex: 1, minWidth: 0 }}>
        <Card
          title={
            <Space>
              佈局畫布
              <span style={{ fontSize: 12, color: '#999' }}>
                {(venueWidthCm / 100).toFixed(1)}m × {(venueDepthCm / 100).toFixed(1)}m
              </span>
              {placedProps.length > 0 && (
                <Badge count={`${placedProps.length} 件`} style={{ backgroundColor: '#52c41a' }} />
              )}
            </Space>
          }
          extra={
            <Space>
              <Dropdown.Button
                type="primary"
                icon={<DownOutlined />}
                loading={generating}
                onClick={() => handleGenerate('grid')}
                menu={{
                  items: [
                    { key: 'grid', label: '均勻分散', icon: <ThunderboltOutlined /> },
                    { key: 'loop', label: '迴圈型動線' },
                    { key: 'serpentine', label: 'S 型動線' },
                  ] as MenuProps['items'],
                  onClick: ({ key }) => handleGenerate(key),
                }}
              >
                <ThunderboltOutlined /> 自動排版
              </Dropdown.Button>
              <Button
                icon={<SaveOutlined />}
                onClick={handleSave}
                loading={saving}
              >
                儲存
              </Button>
              <Button icon={<ZoomOutOutlined />} onClick={handleZoomOut} size="small" />
              <span>{Math.round(scale * 100)}%</span>
              <Button icon={<ZoomInOutlined />} onClick={handleZoomIn} size="small" />
              <Button icon={<FullscreenOutlined />} onClick={handleResetZoom} size="small" />
            </Space>
          }
        >
          {/* Strategy selector + Aisle width slider */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 16, marginBottom: 8, padding: '4px 0', flexWrap: 'wrap' }}>
            <span style={{ fontSize: 12, color: '#666', whiteSpace: 'nowrap' }}>營運模式：</span>
            <Radio.Group
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
              size="small"
              optionType="button"
              buttonStyle="solid"
            >
              <Radio.Button value="department_store">百貨模式</Radio.Button>
              <Radio.Button value="standalone_venue">獨立展場</Radio.Button>
            </Radio.Group>
            <span style={{ fontSize: 12, color: '#666', whiteSpace: 'nowrap', marginLeft: 8 }}>走道寬度：</span>
            <Slider
              min={120}
              max={150}
              step={5}
              value={aisleWidth}
              onChange={(v: number) => setAisleWidth(v)}
              marks={{ 120: '120', 130: '130', 140: '140', 150: '150' }}
              style={{ flex: 1, minWidth: 180 }}
            />
            <span style={{ fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap' }}>{aisleWidth} cm</span>
          </div>
          {/* Combo config panel */}
          <Collapse size="small" ghost items={[{
            key: 'combo',
            label: <span style={{ fontSize: 12, color: '#666' }}>道具組合設定</span>,
            children: (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px 16px', fontSize: 12 }}>
                <div style={{ width: '100%', color: '#1565C0', fontWeight: 600, marginBottom: 4 }}>A. 必備組合</div>
                <Checkbox checked={comboConfig.checkout} onChange={(e) => setComboConfig({...comboConfig, checkout: e.target.checked})}>
                  收銀組合
                </Checkbox>
                {comboConfig.checkout && (
                  <Select size="small" value={comboConfig.checkout_mode} onChange={(v) => setComboConfig({...comboConfig, checkout_mode: v})} style={{ width: 120 }}>
                    <Select.Option value="shared">共用收銀（預設）</Select.Option>
                    <Select.Option value="independent">獨立收銀</Select.Option>
                  </Select>
                )}
                <Checkbox checked={comboConfig.gacha} onChange={(e) => setComboConfig({...comboConfig, gacha: e.target.checked})}>
                  扭蛋組合
                </Checkbox>
                <Checkbox checked={comboConfig.small_gacha} onChange={(e) => setComboConfig({...comboConfig, small_gacha: e.target.checked})}>
                  小扭蛋排
                </Checkbox>
                <Checkbox checked={comboConfig.wall_shelves} onChange={(e) => setComboConfig({...comboConfig, wall_shelves: e.target.checked})}>
                  沿牆商品牆
                </Checkbox>
                <div style={{ width: '100%', color: '#EF6C00', fontWeight: 600, marginTop: 8, marginBottom: 4 }}>B. 常見組合</div>
                <Checkbox checked={comboConfig.photo_booth} onChange={(e) => setComboConfig({...comboConfig, photo_booth: e.target.checked})}>
                  拍貼體驗區
                </Checkbox>
                <Checkbox checked={comboConfig.center_island} onChange={(e) => setComboConfig({...comboConfig, center_island: e.target.checked})}>
                  中央島台
                </Checkbox>
                <Checkbox checked={comboConfig.entrance_landmark} onChange={(e) => setComboConfig({...comboConfig, entrance_landmark: e.target.checked})}>
                  入口地標
                </Checkbox>
                <Checkbox checked={comboConfig.brand_boundary} onChange={(e) => setComboConfig({...comboConfig, brand_boundary: e.target.checked})}>
                  品牌分界標示
                </Checkbox>
                <div style={{ width: '100%', color: '#666', fontWeight: 600, marginTop: 8, marginBottom: 4 }}>C. 選配組合</div>
                <Checkbox checked={comboConfig.frp_photo_spots} onChange={(e) => setComboConfig({...comboConfig, frp_photo_spots: e.target.checked})}>
                  FRP 打卡點
                </Checkbox>
                <Checkbox checked={comboConfig.diy_zone} onChange={(e) => setComboConfig({...comboConfig, diy_zone: e.target.checked})}>
                  DIY 體驗區
                </Checkbox>
                <Checkbox checked={comboConfig.projection_zone} onChange={(e) => setComboConfig({...comboConfig, projection_zone: e.target.checked})}>
                  互動投影區
                </Checkbox>
              </div>
            ),
          }]} />
          <Spin spinning={generating} tip="排版計算中...">
            <div style={{ border: '1px solid #d9d9d9', overflow: 'auto', background: '#e8e8e8' }}>
              <Stage
                ref={stageRef}
                width={stageWidth * scale}
                height={stageHeight * scale}
                scaleX={scale}
                scaleY={scale}
                onClick={(e) => {
                  if (e.target === e.target.getStage()) {
                    setSelectedPropId(null);
                  }
                }}
              >
                <Layer>
                  {/* Venue floor */}
                  <Rect
                    x={CANVAS_PADDING}
                    y={CANVAS_PADDING}
                    width={canvasVenueW}
                    height={canvasVenueH}
                    fill="#fafafa"
                    stroke="#1890ff"
                    strokeWidth={2}
                  />

                  {/* Dimension labels */}
                  <Text
                    x={CANVAS_PADDING}
                    y={CANVAS_PADDING - 20}
                    text={`${(venueWidthCm / 100).toFixed(1)}m`}
                    fontSize={12}
                    fill="#1890ff"
                    width={canvasVenueW}
                    align="center"
                  />
                  <Text
                    x={CANVAS_PADDING + canvasVenueW + 5}
                    y={CANVAS_PADDING + canvasVenueH / 2 - 6}
                    text={`${(venueDepthCm / 100).toFixed(1)}m`}
                    fontSize={12}
                    fill="#1890ff"
                    rotation={0}
                  />

                  {/* IP Zone overlays (if generated) */}
                  {venueData?.dimensions_json && placedProps.some((p) => p.zone_ip) && (() => {
                    const zones = new Set(placedProps.map((p) => p.zone_ip).filter(Boolean));
                    const zoneCount = zones.size || 1;
                    const zoneWidth = canvasVenueW / zoneCount;
                    return Array.from(zones).map((zone, i) => (
                      <Group key={zone}>
                        <Rect
                          x={CANVAS_PADDING + i * zoneWidth}
                          y={CANVAS_PADDING}
                          width={zoneWidth}
                          height={canvasVenueH}
                          fill={ZONE_COLORS[zone ?? ''] ?? 'rgba(200,200,200,0.05)'}
                        />
                        <Text
                          x={CANVAS_PADDING + i * zoneWidth + 5}
                          y={CANVAS_PADDING + 5}
                          text={zone ?? ''}
                          fontSize={14}
                          fill="#666"
                          fontStyle="bold"
                          opacity={0.5}
                        />
                      </Group>
                    ));
                  })()}

                  {/* Entrances */}
                  {entrances.map((ent) => {
                    const w = (ent.width_cm || 200) * pxPerCm;
                    const offset = (ent.offset_cm || 0) * pxPerCm;
                    let x = CANVAS_PADDING, y = CANVAS_PADDING;
                    let rw = w, rh = 6;

                    if (ent.wall === 'north') { x += offset; y = CANVAS_PADDING - 3; }
                    else if (ent.wall === 'south') { x += offset; y = CANVAS_PADDING + canvasVenueH - 3; }
                    else if (ent.wall === 'west') { x = CANVAS_PADDING - 3; y += offset; rw = 6; rh = w; }
                    else if (ent.wall === 'east') { x = CANVAS_PADDING + canvasVenueW - 3; y += offset; rw = 6; rh = w; }

                    return (
                      <Group key={ent.id}>
                        <Rect x={x} y={y} width={rw} height={rh} fill="#52c41a" cornerRadius={2} />
                        <Text
                          x={x}
                          y={y + (ent.wall === 'west' || ent.wall === 'east' ? rh + 2 : 8)}
                          text={ent.label ?? '入口'}
                          fontSize={9}
                          fill="#52c41a"
                        />
                      </Group>
                    );
                  })}

                  {/* Obstacles (columns) */}
                  {obstacles.map((obs) => (
                    <Rect
                      key={obs.id}
                      x={CANVAS_PADDING + (obs.x_cm || 0) * pxPerCm}
                      y={CANVAS_PADDING + (obs.y_cm || 0) * pxPerCm}
                      width={(obs.width_cm || 40) * pxPerCm}
                      height={(obs.depth_cm || 40) * pxPerCm}
                      fill="#595959"
                      stroke="#434343"
                      strokeWidth={1}
                    />
                  ))}

                  {/* Power outlets */}
                  {circuits.map((c) => {
                    const offset = (c.offset_cm || 0) * pxPerCm;
                    let cx = CANVAS_PADDING, cy = CANVAS_PADDING;
                    if (c.wall === 'north') { cx += offset; cy = CANVAS_PADDING; }
                    else if (c.wall === 'south') { cx += offset; cy = CANVAS_PADDING + canvasVenueH; }
                    else if (c.wall === 'west') { cx = CANVAS_PADDING; cy += offset; }
                    else if (c.wall === 'east') { cx = CANVAS_PADDING + canvasVenueW; cy += offset; }
                    return (
                      <Circle
                        key={c.id}
                        x={cx}
                        y={cy}
                        radius={4}
                        fill="#faad14"
                        stroke="#d48806"
                        strokeWidth={1}
                      />
                    );
                  })}

                  {/* Placed props */}
                  {placedProps.map((prop) => (
                    <PropRect
                      key={prop.id}
                      id={prop.id}
                      name={prop.name}
                      category={prop.category}
                      functionTag={prop.function_tag || undefined}
                      propId={prop.prop_id}
                      x={prop.x}
                      y={prop.y}
                      width={Math.max(prop.width, 8)}
                      height={Math.max(prop.height, 8)}
                      isSelected={prop.id === selectedPropId}
                      onSelect={() => setSelectedPropId(prop.id)}
                      onDragEnd={(x, y) => handlePropDragEnd(prop.id, x, y)}
                    />
                  ))}

                  {/* FRP Photo Spot markers */}
                  {placedProps.filter(p =>
                    p.function_tag === '打卡景觀' || p.function_tag === '背景裝飾'
                    || (p.name && (p.name.includes('FRP') || p.name.includes('充氣')
                        || p.name.includes('夜燈') || p.name.includes('氣球')))
                  ).map((prop, i) => (
                    <Group key={`frp-marker-${i}`}>
                      <Rect
                        x={prop.x - 4} y={prop.y - 4}
                        width={Math.max(prop.width, 8) + 8}
                        height={Math.max(prop.height, 8) + 8}
                        stroke="#E53935" strokeWidth={2} dash={[4, 3]}
                        fill="rgba(229,57,53,0.08)" cornerRadius={4}
                      />
                      <Text
                        x={prop.x + Math.max(prop.width, 8) / 2 - 12}
                        y={prop.y - 14}
                        text="📸 打卡點"
                        fontSize={8} fill="#E53935"
                      />
                    </Group>
                  ))}

                  {/* Sub-zone outlines (functional areas with dashed borders) */}
                  {(() => {
                    const pad = CANVAS_PADDING;
                    const vw = canvasVenueW;
                    const vh = canvasVenueH;
                    const zones2 = Array.from(new Set(placedProps.map(p => p.zone_ip).filter(Boolean)));
                    const zoneCount2 = zones2.length || 1;
                    const zoneW = vw / zoneCount2;
                    const subzoneAnnotations: React.ReactNode[] = [];
                    const entWall = entrances[0]?.wall || 'south';
                    const shelfD = 120 * pxPerCm;
                    const scenicR = 0.12;
                    const deepR = 0.12;

                    interface SzDef { label: string; x: number; y: number; w: number; h: number; color: string; }

                    for (let zi = 0; zi < zoneCount2; zi++) {
                      const zx = pad + zi * zoneW;
                      const zy = pad;
                      const zw2 = zoneW;
                      const zd2 = vh;
                      const szDefs: SzDef[] = [];

                      if (entWall === 'south' || entWall === 'north') {
                        const scenicH = zd2 * scenicR;
                        const deepH = zd2 * deepR;
                        const midY2 = entWall === 'south' ? zy + deepH : zy + scenicH;
                        const midH = zd2 - scenicH - deepH;
                        if (entWall === 'south') {
                          szDefs.push({ label: '入口景觀區', x: zx, y: zy + zd2 - scenicH, w: zw2, h: scenicH, color: '#EF6C00' });
                          szDefs.push({ label: '體驗深水區', x: zx, y: zy, w: zw2, h: deepH, color: '#6A1B9A' });
                        } else {
                          szDefs.push({ label: '入口景觀區', x: zx, y: zy, w: zw2, h: scenicH, color: '#EF6C00' });
                          szDefs.push({ label: '體驗深水區', x: zx, y: zy + zd2 - deepH, w: zw2, h: deepH, color: '#6A1B9A' });
                        }
                        szDefs.push({ label: '商品走廊', x: zx, y: midY2, w: shelfD, h: midH, color: '#1565C0' });
                        szDefs.push({ label: '商品走廊', x: zx + zw2 - shelfD, y: midY2, w: shelfD, h: midH, color: '#1565C0' });
                        szDefs.push({ label: '中央島台區', x: zx + shelfD, y: midY2, w: zw2 - shelfD * 2, h: midH, color: '#2E7D32' });
                      } else {
                        const scenicW2 = zw2 * scenicR;
                        const deepW2 = zw2 * deepR;
                        const midX2 = entWall === 'west' ? zx + scenicW2 : zx + deepW2;
                        const midW2 = zw2 - scenicW2 - deepW2;
                        if (entWall === 'west') {
                          szDefs.push({ label: '入口景觀區', x: zx, y: zy, w: scenicW2, h: zd2, color: '#EF6C00' });
                          szDefs.push({ label: '體驗深水區', x: zx + zw2 - deepW2, y: zy, w: deepW2, h: zd2, color: '#6A1B9A' });
                        } else {
                          szDefs.push({ label: '入口景觀區', x: zx + zw2 - scenicW2, y: zy, w: scenicW2, h: zd2, color: '#EF6C00' });
                          szDefs.push({ label: '體驗深水區', x: zx, y: zy, w: deepW2, h: zd2, color: '#6A1B9A' });
                        }
                        szDefs.push({ label: '商品走廊', x: midX2, y: zy, w: midW2, h: shelfD, color: '#1565C0' });
                        szDefs.push({ label: '商品走廊', x: midX2, y: zy + zd2 - shelfD, w: midW2, h: shelfD, color: '#1565C0' });
                        szDefs.push({ label: '中央島台區', x: midX2, y: zy + shelfD, w: midW2, h: zd2 - shelfD * 2, color: '#2E7D32' });
                      }

                      szDefs.forEach((sz, si) => {
                        subzoneAnnotations.push(
                          <Group key={`sz-${zi}-${si}`}>
                            <Rect x={sz.x} y={sz.y} width={sz.w} height={sz.h}
                              stroke={sz.color} strokeWidth={1.5} dash={[6, 4]}
                              fill="transparent" />
                            {sz.w > 40 && sz.h > 20 && (
                              <Text x={sz.x + 4} y={sz.y + 4}
                                text={sz.label} fontSize={10}
                                fill={sz.color} opacity={0.7} />
                            )}
                          </Group>
                        );
                      });
                    }
                    return subzoneAnnotations;
                  })()}

                  {/* Aisle width annotations */}
                  {placedProps.length > 0 && (() => {
                    const aisleW = aisleWidth; // cm (user-configurable)
                    const perimW = 60;  // cm
                    const aisleWPx = aisleW * pxPerCm;
                    const perimWPx = perimW * pxPerCm;
                    const annotations: React.ReactNode[] = [];

                    // Perimeter aisle — top
                    annotations.push(
                      <Group key="aisle-top">
                        <Rect x={CANVAS_PADDING} y={CANVAS_PADDING} width={canvasVenueW} height={perimWPx}
                          fill="rgba(24,144,255,0.06)" />
                        <Text x={CANVAS_PADDING + canvasVenueW / 2 - 30} y={CANVAS_PADDING + perimWPx / 2 - 5}
                          text={`${perimW}cm`} fontSize={9} fill="#1890ff" opacity={0.7} />
                      </Group>
                    );
                    // Perimeter aisle — bottom
                    annotations.push(
                      <Group key="aisle-bottom">
                        <Rect x={CANVAS_PADDING} y={CANVAS_PADDING + canvasVenueH - perimWPx} width={canvasVenueW} height={perimWPx}
                          fill="rgba(24,144,255,0.06)" />
                      </Group>
                    );
                    // Perimeter aisle — left
                    annotations.push(
                      <Group key="aisle-left">
                        <Rect x={CANVAS_PADDING} y={CANVAS_PADDING + perimWPx} width={perimWPx} height={canvasVenueH - perimWPx * 2}
                          fill="rgba(24,144,255,0.06)" />
                      </Group>
                    );
                    // Perimeter aisle — right
                    annotations.push(
                      <Group key="aisle-right">
                        <Rect x={CANVAS_PADDING + canvasVenueW - perimWPx} y={CANVAS_PADDING + perimWPx}
                          width={perimWPx} height={canvasVenueH - perimWPx * 2}
                          fill="rgba(24,144,255,0.06)" />
                      </Group>
                    );

                    // Inter-zone main aisle (between IP zones)
                    const zones = Array.from(new Set(placedProps.map((p) => p.zone_ip).filter(Boolean)));
                    if (zones.length >= 2) {
                      const zoneWidth = canvasVenueW / zones.length;
                      for (let i = 0; i < zones.length - 1; i++) {
                        const ax = CANVAS_PADDING + (i + 1) * zoneWidth - aisleWPx / 2;
                        annotations.push(
                          <Group key={`aisle-zone-${i}`}>
                            <Rect x={ax} y={CANVAS_PADDING} width={aisleWPx} height={canvasVenueH}
                              fill="rgba(24,144,255,0.08)" />
                            <Text x={ax + aisleWPx / 2 - 15} y={CANVAS_PADDING + canvasVenueH / 2 - 5}
                              text={`${aisleW}cm`} fontSize={9} fill="#1890ff" opacity={0.8} />
                          </Group>
                        );
                      }
                    }

                    // Flow arrows based on layout mode
                    const arrowColor = '#52c41a';
                    const arrowOpacity = 0.5;
                    const cx = CANVAS_PADDING + canvasVenueW / 2;
                    const cy = CANVAS_PADDING + canvasVenueH / 2;
                    const margin = perimWPx + 10;

                    if (lastLayoutMode === 'loop') {
                      // Loop arrows: clockwise around perimeter
                      const pts = [
                        [CANVAS_PADDING + margin, CANVAS_PADDING + margin,
                         CANVAS_PADDING + canvasVenueW - margin, CANVAS_PADDING + margin],
                        [CANVAS_PADDING + canvasVenueW - margin, CANVAS_PADDING + margin,
                         CANVAS_PADDING + canvasVenueW - margin, CANVAS_PADDING + canvasVenueH - margin],
                        [CANVAS_PADDING + canvasVenueW - margin, CANVAS_PADDING + canvasVenueH - margin,
                         CANVAS_PADDING + margin, CANVAS_PADDING + canvasVenueH - margin],
                        [CANVAS_PADDING + margin, CANVAS_PADDING + canvasVenueH - margin,
                         CANVAS_PADDING + margin, CANVAS_PADDING + margin + 50],
                      ];
                      pts.forEach((p, i) => {
                        annotations.push(
                          <Line key={`flow-loop-${i}`} points={p}
                            stroke={arrowColor} strokeWidth={2} opacity={arrowOpacity}
                            dash={[8, 4]}
                          />
                        );
                      });
                      annotations.push(
                        <Text key="flow-label" x={cx - 30} y={cy - 8}
                          text="迴圈動線" fontSize={12} fill={arrowColor} opacity={0.6} />
                      );
                    } else if (lastLayoutMode === 'serpentine') {
                      // S-shape arrows
                      const rows = 3;
                      const rowH = (canvasVenueH - margin * 2) / rows;
                      for (let r = 0; r < rows; r++) {
                        const y = CANVAS_PADDING + margin + r * rowH + rowH / 2;
                        const x1 = CANVAS_PADDING + margin;
                        const x2 = CANVAS_PADDING + canvasVenueW - margin;
                        if (r % 2 === 0) {
                          annotations.push(<Line key={`flow-s-${r}`} points={[x1, y, x2, y]}
                            stroke={arrowColor} strokeWidth={2} opacity={arrowOpacity} dash={[8, 4]} />);
                        } else {
                          annotations.push(<Line key={`flow-s-${r}`} points={[x2, y, x1, y]}
                            stroke={arrowColor} strokeWidth={2} opacity={arrowOpacity} dash={[8, 4]} />);
                        }
                        if (r < rows - 1) {
                          const connectX = r % 2 === 0 ? x2 : x1;
                          annotations.push(<Line key={`flow-s-c-${r}`}
                            points={[connectX, y, connectX, y + rowH]}
                            stroke={arrowColor} strokeWidth={2} opacity={arrowOpacity} dash={[8, 4]} />);
                        }
                      }
                      annotations.push(
                        <Text key="flow-label" x={cx - 25} y={cy - 8}
                          text="S 型動線" fontSize={12} fill={arrowColor} opacity={0.6} />
                      );
                    }

                    return annotations;
                  })()}

                  {/* Scale bar */}
                  {(() => {
                    const barCm = 100;
                    const barPx = barCm * pxPerCm;
                    const barY = CANVAS_PADDING + canvasVenueH + 15;
                    return (
                      <Group>
                        <Line
                          points={[CANVAS_PADDING, barY, CANVAS_PADDING + barPx, barY]}
                          stroke="#333"
                          strokeWidth={2}
                        />
                        <Line points={[CANVAS_PADDING, barY - 4, CANVAS_PADDING, barY + 4]} stroke="#333" strokeWidth={1} />
                        <Line points={[CANVAS_PADDING + barPx, barY - 4, CANVAS_PADDING + barPx, barY + 4]} stroke="#333" strokeWidth={1} />
                        <Text x={CANVAS_PADDING} y={barY + 5} text="1m" fontSize={10} fill="#333" />
                      </Group>
                    );
                  })()}
                </Layer>
              </Stage>
            </div>
          </Spin>

          {/* Color legend */}
          <div style={{ marginTop: 8, display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: 12 }}>
            <span><span style={{ display: 'inline-block', width: 14, height: 14, borderRadius: 2, backgroundColor: '#E8175D', verticalAlign: 'middle', marginRight: 4 }} />櫃檯</span>
            <span><span style={{ display: 'inline-block', width: 14, height: 14, borderRadius: 2, backgroundColor: '#1890FF', verticalAlign: 'middle', marginRight: 4 }} />陳列架</span>
            <span><span style={{ display: 'inline-block', width: 14, height: 14, borderRadius: 2, backgroundColor: '#FA541C', verticalAlign: 'middle', marginRight: 4 }} />扭蛋機</span>
            <span><span style={{ display: 'inline-block', width: 14, height: 14, borderRadius: 2, backgroundColor: '#eb2f96', verticalAlign: 'middle', marginRight: 4 }} />打卡景觀</span>
            <span><span style={{ display: 'inline-block', width: 14, height: 14, borderRadius: 2, backgroundColor: '#722ed1', verticalAlign: 'middle', marginRight: 4 }} />互動體驗</span>
            <span><span style={{ display: 'inline-block', width: 14, height: 14, borderRadius: 2, backgroundColor: '#8c8c8c', verticalAlign: 'middle', marginRight: 4 }} />其他</span>
          </div>

          {/* Fire warnings summary */}
          {fireWarnings.length > 0 && (
            <Card size="small" style={{ marginTop: 12, borderColor: criticalWarnings > 0 ? '#ff4d4f' : '#faad14' }}>
              <Space direction="vertical" style={{ width: '100%' }} size={4}>
                <strong>
                  消防檢核提醒 ({fireWarnings.length} 項
                  {criticalWarnings > 0 && <span style={{ color: '#ff4d4f' }}> / {criticalWarnings} 項重要</span>}
                  {warningCount > 0 && <span style={{ color: '#faad14' }}> / {warningCount} 項警告</span>})
                </strong>
                {fireWarnings.slice(0, 3).map((w) => (
                  <div key={w.code} style={{ fontSize: 12 }}>
                    <span style={{ color: w.severity === 'critical' ? '#ff4d4f' : w.severity === 'warning' ? '#faad14' : '#1890ff' }}>
                      [{w.code}]
                    </span>{' '}
                    {w.title}：{w.message}
                    {w.suggestion && <div style={{ color: '#999', marginLeft: 16 }}>{w.suggestion}</div>}
                  </div>
                ))}
                {fireWarnings.length > 3 && (
                  <div style={{ fontSize: 12, color: '#999' }}>...還有 {fireWarnings.length - 3} 項提醒</div>
                )}
              </Space>
            </Card>
          )}

          <Space style={{ marginTop: 16 }}>
            <Button onClick={onPrev}>上一步</Button>
            <Button type="primary" onClick={() => { handleSave(); onNext(); }}>
              下一步：輸出
            </Button>
          </Space>
        </Card>
      </div>

      {/* Right sidebar — property panel */}
      <div style={{ width: 260, flexShrink: 0 }}>
        <PropertyPanel selectedProp={selectedProp} scaleFactor={pxPerCm} />
      </div>
    </div>
  );
}

export default LayoutCanvas;
