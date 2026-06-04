import { useState, useCallback, useEffect, useMemo } from 'react';
import {
  Form,
  InputNumber,
  Select,
  Button,
  Card,
  Divider,
  Space,
  Typography,
  message,
} from 'antd';
import { PlusOutlined, DeleteOutlined } from '@ant-design/icons';
import { Stage, Layer, Rect, Circle, Line, Text, Group } from 'react-konva';
import apiClient from '../../api/client';

const { Title } = Typography;

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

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

interface VenueData {
  dimensions_json: { width_cm: number; depth_cm: number; ceiling_cm: number };
  entrances_json: Entrance[];
  obstacles_json: Obstacle[];
  electrical_json: { circuits: Circuit[] };
}

interface VenueSetupProps {
  projectId: string;
  venueId: string;
  venueData: VenueData | null;
  onVenueUpdate: (data: VenueData) => void;
  onNext: () => void;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const WALL_OPTIONS = [
  { label: '北側', value: 'north' },
  { label: '南側', value: 'south' },
  { label: '東側', value: 'east' },
  { label: '西側', value: 'west' },
];

const VOLTAGE_OPTIONS = [
  { label: '110V', value: 110 },
  { label: '220V', value: 220 },
];

const CANVAS_MAX_WIDTH = 600;
const CANVAS_PADDING = 40;

function generateId(): string {
  return crypto.randomUUID();
}

function mToCm(m: number): number {
  return Math.round(m * 100);
}

function cmToM(cm: number): number {
  return cm / 100;
}

// ---------------------------------------------------------------------------
// Canvas preview
// ---------------------------------------------------------------------------

interface CanvasPreviewProps {
  widthCm: number;
  depthCm: number;
  entrances: Entrance[];
  obstacles: Obstacle[];
  circuits: Circuit[];
}

function CanvasPreview({
  widthCm,
  depthCm,
  entrances,
  obstacles,
  circuits,
}: CanvasPreviewProps) {
  const safeWidth = Math.max(widthCm, 100);
  const safeDepth = Math.max(depthCm, 100);

  const drawableWidth = CANVAS_MAX_WIDTH - CANVAS_PADDING * 2;
  const pxPerCm = drawableWidth / safeWidth;
  const drawableHeight = safeDepth * pxPerCm;
  const stageHeight = drawableHeight + CANVAS_PADDING * 2;

  const ox = CANVAS_PADDING;
  const oy = CANVAS_PADDING;

  const wallPosition = useCallback(
    (wall: string, offsetCm: number): { x: number; y: number } => {
      const o = offsetCm * pxPerCm;
      switch (wall) {
        case 'north':
          return { x: ox + o, y: oy };
        case 'south':
          return { x: ox + o, y: oy + drawableHeight };
        case 'west':
          return { x: ox, y: oy + o };
        case 'east':
          return { x: ox + drawableWidth, y: oy + o };
        default:
          return { x: ox, y: oy };
      }
    },
    [pxPerCm, ox, oy, drawableWidth, drawableHeight],
  );

  const wallSegments = useMemo(() => {
    type Segment = { wall: string; start: number; end: number };

    const wallLengths: Record<string, number> = {
      north: safeWidth,
      south: safeWidth,
      east: safeDepth,
      west: safeDepth,
    };

    const walls = ['north', 'south', 'east', 'west'];
    const segments: Segment[] = [];

    for (const w of walls) {
      const totalLen = wallLengths[w];
      const gaps = entrances
        .filter((e) => e.wall === w)
        .map((e) => ({
          start: e.offset_cm,
          end: e.offset_cm + e.width_cm,
        }))
        .sort((a, b) => a.start - b.start);

      let cursor = 0;
      for (const g of gaps) {
        if (g.start > cursor) {
          segments.push({ wall: w, start: cursor, end: g.start });
        }
        cursor = g.end;
      }
      if (cursor < totalLen) {
        segments.push({ wall: w, start: cursor, end: totalLen });
      }
    }

    return segments;
  }, [safeWidth, safeDepth, entrances]);

  const segmentToPoints = useCallback(
    (seg: { wall: string; start: number; end: number }): number[] => {
      const s = seg.start * pxPerCm;
      const e = seg.end * pxPerCm;
      switch (seg.wall) {
        case 'north':
          return [ox + s, oy, ox + e, oy];
        case 'south':
          return [ox + s, oy + drawableHeight, ox + e, oy + drawableHeight];
        case 'west':
          return [ox, oy + s, ox, oy + e];
        case 'east':
          return [ox + drawableWidth, oy + s, ox + drawableWidth, oy + e];
        default:
          return [];
      }
    },
    [pxPerCm, ox, oy, drawableWidth, drawableHeight],
  );

  const entranceLines = useMemo(() => {
    return entrances.map((ent) => {
      const s = ent.offset_cm * pxPerCm;
      const e = (ent.offset_cm + ent.width_cm) * pxPerCm;
      switch (ent.wall) {
        case 'north':
          return { points: [ox + s, oy, ox + e, oy], id: ent.id };
        case 'south':
          return {
            points: [ox + s, oy + drawableHeight, ox + e, oy + drawableHeight],
            id: ent.id,
          };
        case 'west':
          return { points: [ox, oy + s, ox, oy + e], id: ent.id };
        case 'east':
          return {
            points: [ox + drawableWidth, oy + s, ox + drawableWidth, oy + e],
            id: ent.id,
          };
        default:
          return { points: [] as number[], id: ent.id };
      }
    });
  }, [entrances, pxPerCm, ox, oy, drawableWidth, drawableHeight]);

  return (
    <Stage width={CANVAS_MAX_WIDTH} height={Math.max(stageHeight, 200)}>
      <Layer>
        {/* Venue fill */}
        <Rect
          x={ox}
          y={oy}
          width={drawableWidth}
          height={drawableHeight}
          fill="#f5f5f5"
        />

        {/* Wall segments (blue) */}
        {wallSegments.map((seg, i) => {
          const pts = segmentToPoints(seg);
          return (
            <Line
              key={`wall-${i}`}
              points={pts}
              stroke="#1677ff"
              strokeWidth={3}
            />
          );
        })}

        {/* Entrance indicators (green) */}
        {entranceLines.map((el) => (
          <Line
            key={`ent-${el.id}`}
            points={el.points}
            stroke="#52c41a"
            strokeWidth={5}
          />
        ))}

        {/* Obstacles (dark gray rectangles) */}
        {obstacles.map((ob) => (
          <Rect
            key={`obs-${ob.id}`}
            x={ox + ob.x_cm * pxPerCm}
            y={oy + ob.y_cm * pxPerCm}
            width={ob.width_cm * pxPerCm}
            height={ob.depth_cm * pxPerCm}
            fill="#595959"
            opacity={0.8}
          />
        ))}

        {/* Power outlets (yellow circles on walls) */}
        {circuits.map((c) => {
          const pos = wallPosition(c.wall, c.offset_cm);
          return (
            <Group key={`cir-${c.id}`}>
              <Circle x={pos.x} y={pos.y} radius={6} fill="#faad14" />
              <Text
                x={pos.x + 8}
                y={pos.y - 6}
                text={`${c.voltage}V/${c.ampere}A`}
                fontSize={10}
                fill="#8c8c00"
              />
            </Group>
          );
        })}

        {/* Dimension labels */}
        <Text
          x={ox + drawableWidth / 2 - 30}
          y={oy - 20}
          text={`${cmToM(safeWidth).toFixed(2)}m`}
          fontSize={13}
          fill="#1677ff"
          fontStyle="bold"
        />
        <Text
          x={ox + drawableWidth + 6}
          y={oy + drawableHeight / 2 - 8}
          text={`${cmToM(safeDepth).toFixed(2)}m`}
          fontSize={13}
          fill="#1677ff"
          fontStyle="bold"
          rotation={90}
        />

        {/* Legend */}
        <Group x={ox} y={oy + drawableHeight + 14}>
          <Rect x={0} y={0} width={10} height={10} fill="#52c41a" />
          <Text x={14} y={0} text="入口" fontSize={11} fill="#333" />
          <Rect x={60} y={0} width={10} height={10} fill="#595959" />
          <Text x={74} y={0} text="障礙物" fontSize={11} fill="#333" />
          <Circle x={145} y={5} radius={5} fill="#faad14" />
          <Text x={154} y={0} text="電源" fontSize={11} fill="#333" />
        </Group>
      </Layer>
    </Stage>
  );
}

// ---------------------------------------------------------------------------
// Main component
// ---------------------------------------------------------------------------

function VenueSetup({
  venueId,
  venueData,
  onVenueUpdate,
  onNext,
}: VenueSetupProps) {
  const [widthM, setWidthM] = useState<number>(
    venueData ? cmToM(venueData.dimensions_json.width_cm) : 10,
  );
  const [depthM, setDepthM] = useState<number>(
    venueData ? cmToM(venueData.dimensions_json.depth_cm) : 8,
  );
  const [ceilingM, setCeilingM] = useState<number>(
    venueData ? cmToM(venueData.dimensions_json.ceiling_cm) : 3,
  );

  const [entrances, setEntrances] = useState<Entrance[]>(
    venueData?.entrances_json ?? [],
  );

  const [obstacles, setObstacles] = useState<Obstacle[]>(
    venueData?.obstacles_json ?? [],
  );

  const [circuits, setCircuits] = useState<Circuit[]>(
    venueData?.electrical_json?.circuits ?? [],
  );

  const [saving, setSaving] = useState(false);

  // Sync from parent when venueData changes externally
  useEffect(() => {
    if (!venueData) return;
    setWidthM(cmToM(venueData.dimensions_json.width_cm));
    setDepthM(cmToM(venueData.dimensions_json.depth_cm));
    setCeilingM(cmToM(venueData.dimensions_json.ceiling_cm));
    setEntrances(venueData.entrances_json);
    setObstacles(venueData.obstacles_json);
    setCircuits(venueData.electrical_json?.circuits ?? []);
  }, [venueData]);

  // ---- Entrance CRUD ----
  const addEntrance = () => {
    setEntrances((prev) => [
      ...prev,
      { id: generateId(), wall: 'north', offset_cm: 0, width_cm: 200 },
    ]);
  };

  const updateEntrance = (id: string, patch: Partial<Entrance>) => {
    setEntrances((prev) =>
      prev.map((e) => (e.id === id ? { ...e, ...patch } : e)),
    );
  };

  const removeEntrance = (id: string) => {
    setEntrances((prev) => prev.filter((e) => e.id !== id));
  };

  // ---- Obstacle CRUD ----
  const addObstacle = () => {
    setObstacles((prev) => [
      ...prev,
      { id: generateId(), x_cm: 100, y_cm: 100, width_cm: 50, depth_cm: 50 },
    ]);
  };

  const updateObstacle = (id: string, patch: Partial<Obstacle>) => {
    setObstacles((prev) =>
      prev.map((o) => (o.id === id ? { ...o, ...patch } : o)),
    );
  };

  const removeObstacle = (id: string) => {
    setObstacles((prev) => prev.filter((o) => o.id !== id));
  };

  // ---- Circuit CRUD ----
  const addCircuit = () => {
    setCircuits((prev) => [
      ...prev,
      { id: generateId(), wall: 'north', offset_cm: 0, voltage: 110, ampere: 15 },
    ]);
  };

  const updateCircuit = (id: string, patch: Partial<Circuit>) => {
    setCircuits((prev) =>
      prev.map((c) => (c.id === id ? { ...c, ...patch } : c)),
    );
  };

  const removeCircuit = (id: string) => {
    setCircuits((prev) => prev.filter((c) => c.id !== id));
  };

  // ---- Build payload ----
  const buildPayload = useCallback((): VenueData => {
    return {
      dimensions_json: {
        width_cm: mToCm(widthM),
        depth_cm: mToCm(depthM),
        ceiling_cm: mToCm(ceilingM),
      },
      entrances_json: entrances,
      obstacles_json: obstacles,
      electrical_json: { circuits },
    };
  }, [widthM, depthM, ceilingM, entrances, obstacles, circuits]);

  // ---- Save ----
  const save = useCallback(async (): Promise<boolean> => {
    setSaving(true);
    try {
      const payload = buildPayload();
      await apiClient.patch(`/venues/${venueId}`, payload);
      onVenueUpdate(payload);
      message.success('場地設定已儲存');
      return true;
    } catch (err: unknown) {
      const errorMessage =
        err instanceof Error ? err.message : '儲存失敗，請稍後再試';
      message.error(errorMessage);
      return false;
    } finally {
      setSaving(false);
    }
  }, [buildPayload, venueId, onVenueUpdate]);

  const handleSave = () => {
    save();
  };

  const handleNext = async () => {
    const ok = await save();
    if (ok) {
      onNext();
    }
  };

  return (
    <div style={{ display: 'flex', gap: 24 }}>
      {/* LEFT: Form */}
      <div style={{ width: 350, flexShrink: 0, overflowY: 'auto', maxHeight: '80vh' }}>
        <Card>
          <Title level={4}>場地環境定義</Title>

          {/* 場地尺寸 */}
          <Divider titlePlacement="left">場地尺寸</Divider>
          <Form layout="vertical">
            <Form.Item label="寬度 (公尺)">
              <InputNumber
                min={0.5}
                max={200}
                step={0.1}
                value={widthM}
                onChange={(v) => setWidthM(v ?? 1)}
                style={{ width: '100%' }}
              />
            </Form.Item>
            <Form.Item label="深度 (公尺)">
              <InputNumber
                min={0.5}
                max={200}
                step={0.1}
                value={depthM}
                onChange={(v) => setDepthM(v ?? 1)}
                style={{ width: '100%' }}
              />
            </Form.Item>
            <Form.Item label="天花板高度 (公尺)">
              <InputNumber
                min={1}
                max={20}
                step={0.1}
                value={ceilingM}
                onChange={(v) => setCeilingM(v ?? 2.5)}
                style={{ width: '100%' }}
              />
            </Form.Item>
          </Form>

          {/* 入口設定 */}
          <Divider titlePlacement="left">入口設定</Divider>
          {entrances.map((ent) => (
            <Card
              key={ent.id}
              size="small"
              style={{ marginBottom: 8 }}
              extra={
                <Button
                  type="text"
                  danger
                  icon={<DeleteOutlined />}
                  onClick={() => removeEntrance(ent.id)}
                />
              }
            >
              <Space direction="vertical" style={{ width: '100%' }} size="small">
                <Select
                  value={ent.wall}
                  options={WALL_OPTIONS}
                  onChange={(v) => updateEntrance(ent.id, { wall: v })}
                  style={{ width: '100%' }}
                  placeholder="牆面"
                />
                <InputNumber
                  addonBefore="偏移"
                  addonAfter="m"
                  min={0}
                  step={0.1}
                  value={cmToM(ent.offset_cm)}
                  onChange={(v) =>
                    updateEntrance(ent.id, { offset_cm: mToCm(v ?? 0) })
                  }
                  style={{ width: '100%' }}
                />
                <InputNumber
                  addonBefore="寬度"
                  addonAfter="m"
                  min={0.3}
                  step={0.1}
                  value={cmToM(ent.width_cm)}
                  onChange={(v) =>
                    updateEntrance(ent.id, { width_cm: mToCm(v ?? 0.3) })
                  }
                  style={{ width: '100%' }}
                />
              </Space>
            </Card>
          ))}
          <Button
            type="dashed"
            block
            icon={<PlusOutlined />}
            onClick={addEntrance}
            style={{ marginBottom: 16 }}
          >
            新增入口
          </Button>

          {/* 障礙物設定 */}
          <Divider titlePlacement="left">障礙物設定</Divider>
          {obstacles.map((ob) => (
            <Card
              key={ob.id}
              size="small"
              style={{ marginBottom: 8 }}
              extra={
                <Button
                  type="text"
                  danger
                  icon={<DeleteOutlined />}
                  onClick={() => removeObstacle(ob.id)}
                />
              }
            >
              <Space direction="vertical" style={{ width: '100%' }} size="small">
                <Space>
                  <InputNumber
                    addonBefore="X"
                    addonAfter="m"
                    min={0}
                    step={0.1}
                    value={cmToM(ob.x_cm)}
                    onChange={(v) =>
                      updateObstacle(ob.id, { x_cm: mToCm(v ?? 0) })
                    }
                    style={{ width: '100%' }}
                  />
                  <InputNumber
                    addonBefore="Y"
                    addonAfter="m"
                    min={0}
                    step={0.1}
                    value={cmToM(ob.y_cm)}
                    onChange={(v) =>
                      updateObstacle(ob.id, { y_cm: mToCm(v ?? 0) })
                    }
                    style={{ width: '100%' }}
                  />
                </Space>
                <Space>
                  <InputNumber
                    addonBefore="寬"
                    addonAfter="m"
                    min={0.1}
                    step={0.1}
                    value={cmToM(ob.width_cm)}
                    onChange={(v) =>
                      updateObstacle(ob.id, { width_cm: mToCm(v ?? 0.1) })
                    }
                    style={{ width: '100%' }}
                  />
                  <InputNumber
                    addonBefore="深"
                    addonAfter="m"
                    min={0.1}
                    step={0.1}
                    value={cmToM(ob.depth_cm)}
                    onChange={(v) =>
                      updateObstacle(ob.id, { depth_cm: mToCm(v ?? 0.1) })
                    }
                    style={{ width: '100%' }}
                  />
                </Space>
              </Space>
            </Card>
          ))}
          <Button
            type="dashed"
            block
            icon={<PlusOutlined />}
            onClick={addObstacle}
            style={{ marginBottom: 16 }}
          >
            新增障礙物
          </Button>

          {/* 電源配置 */}
          <Divider titlePlacement="left">電源配置</Divider>
          {circuits.map((c) => (
            <Card
              key={c.id}
              size="small"
              style={{ marginBottom: 8 }}
              extra={
                <Button
                  type="text"
                  danger
                  icon={<DeleteOutlined />}
                  onClick={() => removeCircuit(c.id)}
                />
              }
            >
              <Space direction="vertical" style={{ width: '100%' }} size="small">
                <Select
                  value={c.wall}
                  options={WALL_OPTIONS}
                  onChange={(v) => updateCircuit(c.id, { wall: v })}
                  style={{ width: '100%' }}
                  placeholder="牆面"
                />
                <InputNumber
                  addonBefore="偏移"
                  addonAfter="m"
                  min={0}
                  step={0.1}
                  value={cmToM(c.offset_cm)}
                  onChange={(v) =>
                    updateCircuit(c.id, { offset_cm: mToCm(v ?? 0) })
                  }
                  style={{ width: '100%' }}
                />
                <Select
                  value={c.voltage}
                  options={VOLTAGE_OPTIONS}
                  onChange={(v) => updateCircuit(c.id, { voltage: v })}
                  style={{ width: '100%' }}
                />
                <InputNumber
                  addonBefore="安培"
                  addonAfter="A"
                  min={1}
                  max={100}
                  step={1}
                  value={c.ampere}
                  onChange={(v) =>
                    updateCircuit(c.id, { ampere: v ?? 15 })
                  }
                  style={{ width: '100%' }}
                />
              </Space>
            </Card>
          ))}
          <Button
            type="dashed"
            block
            icon={<PlusOutlined />}
            onClick={addCircuit}
            style={{ marginBottom: 16 }}
          >
            新增電源插座
          </Button>

          {/* Action buttons */}
          <Divider />
          <Space>
            <Button onClick={handleSave} loading={saving}>
              儲存
            </Button>
            <Button type="primary" onClick={handleNext} loading={saving}>
              下一步
            </Button>
          </Space>
        </Card>
      </div>

      {/* RIGHT: Canvas preview */}
      <div style={{ flex: 1, minWidth: 0 }}>
        <Card title="場地預覽" styles={{ body: { padding: 12 } }}>
          <CanvasPreview
            widthCm={mToCm(widthM)}
            depthCm={mToCm(depthM)}
            entrances={entrances}
            obstacles={obstacles}
            circuits={circuits}
          />
        </Card>
      </div>
    </div>
  );
}

export default VenueSetup;
