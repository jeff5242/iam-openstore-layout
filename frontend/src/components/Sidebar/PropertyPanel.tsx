import { Card, Descriptions, Typography, Empty, Tag } from 'antd';

interface SelectedProp {
  id: string;
  name: string;
  category: string;
  x: number;
  y: number;
  width: number;
  height: number;
  prop_id?: string;
  length_cm?: number;
  width_cm?: number;
  height_cm?: number;
  function_tag?: string;
  voltage_v?: number;
  power_w?: number;
  current_a?: number;
  fire_retardant?: string;
  usage_type?: string;
  mobility?: string;
}

interface PropertyPanelProps {
  selectedProp: SelectedProp | null;
  scaleFactor?: number;
}

const FIRE_RETARDANT_COLOR: Record<string, string> = {
  '是': 'green',
  '否': 'red',
  '待確認': 'orange',
};

function pxToCm(px: number, scaleFactor: number): string {
  return (px / scaleFactor).toFixed(1);
}

function formatDimensions(
  lengthCm: number | undefined,
  widthCm: number | undefined,
  heightCm: number | undefined,
): string {
  if (lengthCm == null && widthCm == null && heightCm == null) {
    return '--';
  }
  return `${lengthCm ?? '--'} x ${widthCm ?? '--'} x ${heightCm ?? '--'} cm`;
}

function formatPower(
  voltage: number | undefined,
  power: number | undefined,
  current: number | undefined,
): string {
  const parts: string[] = [];
  if (voltage != null) parts.push(`${voltage}V`);
  if (power != null) parts.push(`${power}W`);
  if (current != null) parts.push(`${current}A`);
  return parts.length > 0 ? parts.join(' / ') : '--';
}

function PropertyPanel({ selectedProp, scaleFactor = 1 }: PropertyPanelProps) {
  if (!selectedProp) {
    return (
      <Card title="屬性面板" size="small" style={{ height: '100%' }}>
        <Empty description="請選擇一個道具" />
      </Card>
    );
  }

  const fireColor = selectedProp.fire_retardant
    ? FIRE_RETARDANT_COLOR[selectedProp.fire_retardant] ?? 'default'
    : 'default';

  return (
    <Card title="屬性面板" size="small" style={{ height: '100%' }}>
      <Descriptions column={1} size="small" bordered>
        <Descriptions.Item label="道具編號">
          <Typography.Text code>
            {selectedProp.prop_id ?? selectedProp.id}
          </Typography.Text>
        </Descriptions.Item>
        <Descriptions.Item label="名稱">
          {selectedProp.name}
        </Descriptions.Item>
        <Descriptions.Item label="類別">
          {selectedProp.category}
        </Descriptions.Item>
        <Descriptions.Item label="尺寸 (長x寬x高)">
          {formatDimensions(
            selectedProp.length_cm,
            selectedProp.width_cm,
            selectedProp.height_cm,
          )}
        </Descriptions.Item>
        <Descriptions.Item label="功能標籤">
          {selectedProp.function_tag ? (
            <Tag>{selectedProp.function_tag}</Tag>
          ) : (
            <Typography.Text type="secondary">--</Typography.Text>
          )}
        </Descriptions.Item>
        <Descriptions.Item label="X 座標">
          {pxToCm(selectedProp.x, scaleFactor)} cm
        </Descriptions.Item>
        <Descriptions.Item label="Y 座標">
          {pxToCm(selectedProp.y, scaleFactor)} cm
        </Descriptions.Item>
        <Descriptions.Item label="電力需求">
          {formatPower(
            selectedProp.voltage_v,
            selectedProp.power_w,
            selectedProp.current_a,
          )}
        </Descriptions.Item>
        <Descriptions.Item label="防火材質">
          {selectedProp.fire_retardant ? (
            <Tag color={fireColor}>{selectedProp.fire_retardant}</Tag>
          ) : (
            <Typography.Text type="secondary">待確認</Typography.Text>
          )}
        </Descriptions.Item>
        <Descriptions.Item label="使用類型">
          {selectedProp.usage_type ?? (
            <Typography.Text type="secondary">--</Typography.Text>
          )}
        </Descriptions.Item>
        <Descriptions.Item label="可移動性">
          {selectedProp.mobility ?? (
            <Typography.Text type="secondary">--</Typography.Text>
          )}
        </Descriptions.Item>
      </Descriptions>
    </Card>
  );
}

export default PropertyPanel;
