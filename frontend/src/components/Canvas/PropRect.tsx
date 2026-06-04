import { Rect, Text, Group } from 'react-konva';

interface PropRectProps {
  id: string;
  name: string;
  category: string;
  functionTag?: string;
  propId?: string;
  x: number;
  y: number;
  width: number;
  height: number;
  isSelected: boolean;
  onSelect: () => void;
  onDragEnd: (x: number, y: number) => void;
}

// 特殊高亮色（方便辨識關鍵道具類型）
const HIGHLIGHT_COLORS = {
  CHECKOUT: '#E8175D',      // 櫃檯 — 深紅桃色，醒目
  DISPLAY_SHELF: '#1890FF', // 陳列架 — 藍色
  GACHA: '#FA541C',         // 扭蛋機 — 橘紅色
} as const;

const FUNCTION_TAG_COLOR_MAP: ReadonlyArray<{
  tags: readonly string[];
  color: string;
}> = [
  { tags: ['收銀設備', '收銀'], color: HIGHLIGHT_COLORS.CHECKOUT },
  { tags: ['商品陳列', '商品展示', '展示架', '壁欄', '中島'], color: HIGHLIGHT_COLORS.DISPLAY_SHELF },
  { tags: ['扭蛋'], color: HIGHLIGHT_COLORS.GACHA },
  { tags: ['打卡景觀', '背景裝飾'], color: '#eb2f96' },
  { tags: ['互動機台', '互動投影', '體驗區'], color: '#722ed1' },
  { tags: ['燈光投影', '燈光裝飾', '裝飾小物', '活動道具'], color: '#13c2c2' },
  { tags: ['壁面結構', '輕食區', '監控設備', '通訊設備'], color: '#8c8c8c' },
  { tags: ['拍照點'], color: '#f5222d' },
];

const DEFAULT_COLOR = '#8c8c8c';

export function getColorByFunctionTag(tag: string): string {
  for (const entry of FUNCTION_TAG_COLOR_MAP) {
    if (entry.tags.includes(tag)) {
      return entry.color;
    }
  }
  return DEFAULT_COLOR;
}

function PropRect({
  name,
  category: _category,
  functionTag,
  propId,
  x,
  y,
  width,
  height,
  isSelected,
  onSelect,
  onDragEnd,
}: PropRectProps) {
  const fillColor = functionTag
    ? getColorByFunctionTag(functionTag)
    : DEFAULT_COLOR;

  return (
    <Group
      x={x}
      y={y}
      draggable
      onClick={onSelect}
      onTap={onSelect}
      onDragEnd={(e) => {
        onDragEnd(e.target.x(), e.target.y());
      }}
    >
      <Rect
        width={width}
        height={height}
        fill={fillColor}
        opacity={0.7}
        stroke={isSelected ? '#000' : fillColor}
        strokeWidth={isSelected ? 2 : 1}
        cornerRadius={2}
      />
      <Text
        text={name}
        width={width}
        height={propId ? height * 0.6 : height}
        align="center"
        verticalAlign="middle"
        fontSize={11}
        fill="#fff"
        fontStyle="bold"
      />
      {propId && (
        <Text
          text={propId}
          width={width}
          height={height * 0.4}
          y={height * 0.6}
          align="center"
          verticalAlign="top"
          fontSize={9}
          fill="rgba(255,255,255,0.8)"
        />
      )}
    </Group>
  );
}

export default PropRect;
