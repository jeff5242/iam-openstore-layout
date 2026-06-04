# IAM 快閃店平配圖規劃工具 — Web App 開發規劃書

**版本：** v1.0
**建立日期：** 2026-05-08
**目標：** 將平配圖規劃流程做成網頁前端工具，讓設計人員透過引導式操作完成場地佈局，並對接後端資料庫管理物件存取。

---

## 1. 產品概觀

### 1.1 使用者角色

| 角色 | 職責 | 使用場景 |
|---|---|---|
| **設計人員** | 主要操作者，建立平配圖 | 日常使用，完整流程 |
| **業主/審稿人員** | 審核平配圖 | 檢視輸出圖面、確認防火材質等合規性 |
| **倉管人員** | 依據檢貨清單備貨 | 檢視撿貨單 + 掃描 QR Code |

### 1.2 核心流程

```
┌─────────────┐    ┌─────────────┐    ┌──────────────┐    ┌──────────────┐
│  Step 1     │    │  Step 2     │    │  Step 3      │    │  Step 4      │
│  環境定義   │ →  │  佈置設定   │ →  │  生成與調整  │ →  │  輸出功能    │
│             │    │             │    │              │    │              │
│ • 上傳底圖  │    │ • IP 資源   │    │ • 初版生成   │    │ • SVG/PDF    │
│ • 標示入口  │    │ • 道具選取  │    │ • 互動調整   │    │ • 檢貨清單   │
│ • 柱子/電源 │    │ • 特殊需求  │    │ • AI 對話    │    │ • 弱電走線圖 │
└─────────────┘    └─────────────┘    └──────────────┘    └──────────────┘
```

---

## 2. 系統架構

### 2.1 整體架構圖

```
                    ┌──────────────────────────────┐
                    │         前端 (React)          │
                    │                              │
                    │  ┌────────┐  ┌────────────┐  │
                    │  │ Wizard │  │ Konva.js   │  │
                    │  │ 步驟   │  │ 2D Canvas  │  │
                    │  │ 導引   │  │ 互動拖曳   │  │
                    │  └────────┘  └────────────┘  │
                    │        │           │          │
                    └────────┼───────────┼──────────┘
                             │           │
                    ─────────┼───────────┼──────── HTTP/WebSocket
                             │           │
                    ┌────────┼───────────┼──────────┐
                    │        ▼           ▼          │
                    │      FastAPI 後端              │
                    │                              │
                    │  ┌──────────┐ ┌───────────┐  │
                    │  │ 排版引擎 │ │ AI Gateway │  │
                    │  │ (既有)   │ │ (Claude    │  │
                    │  │ shapely  │ │  API)      │  │
                    │  │ rectpack │ │            │  │
                    │  └──────────┘ └───────────┘  │
                    │        │           │          │
                    │  ┌─────┴───────────┴───────┐  │
                    │  │    PostgreSQL            │  │
                    │  │  ┌───────┐ ┌──────────┐ │  │
                    │  │  │ Props │ │ Projects │ │  │
                    │  │  │ Table │ │  Table   │ │  │
                    │  │  └───────┘ └──────────┘ │  │
                    │  └─────────────────────────┘  │
                    │        │                      │
                    │  ┌─────┴───────────────────┐  │
                    │  │ 輸出引擎                 │  │
                    │  │ SVG → PDF (reportlab)   │  │
                    │  │ 弱電圖 / 檢貨清單       │  │
                    │  └─────────────────────────┘  │
                    └───────────────────────────────┘
```

### 2.2 技術選型

| 層級 | 技術 | 選型理由 |
|---|---|---|
| **前端框架** | React 18 + TypeScript | 生態成熟，Konva.js 有 react-konva 官方綁定 |
| **2D Canvas** | Konva.js (react-konva) | 支援拖曳、縮放、群組、圖層；適合互動式 2D 平面編輯 |
| **UI 元件庫** | Ant Design 或 Shadcn/UI | Wizard 步驟導引、表單、側邊面板 |
| **後端框架** | FastAPI (Python) | 與現有排版引擎同語言；async 效能佳 |
| **資料庫** | PostgreSQL | 從 Google Sheets 遷移；支援 JSONB 存場地結構 |
| **ORM** | SQLAlchemy 2.0 | Python 標準 ORM，支援 async |
| **AI 對話** | Claude API (Anthropic) | 特殊需求解析 + 對話式調整 |
| **檔案儲存** | Google Drive API / S3 | 場地底圖、輸出 PDF 存放 |
| **部署** | Render.com / Railway | 簡單部署，支援 PostgreSQL |

---

## 3. 功能規格

### 3.1 Step 1：環境定義

#### 3.1.1 上傳底圖 + 標示入口

**操作流程：**
1. 使用者上傳場地底圖（PDF/JPG/PNG）
2. 系統顯示圖片在 Canvas 上
3. 使用者用校準工具在圖上拉一條線，輸入實際長度（例如「這條線 = 500cm」）
4. 系統據此計算圖片像素與實際尺寸的比例
5. 使用者在圖上點擊標示入口位置，設定入口寬度與方向

**或者 — 手動定義模式：**
1. 不上傳底圖，直接輸入場地長 x 寬
2. 系統產生空白矩形
3. 使用者在矩形邊緣標示入口位置

**資料結構：**
```json
{
  "venue_id": "uuid",
  "name": "場地名稱",
  "width_cm": 1315,
  "depth_cm": 1212,
  "height_cm": 424,
  "floor_plan_image_url": "https://...",
  "scale_factor": 0.25,
  "entrances": [
    {"id": "e1", "wall": "west", "offset_cm": 500, "width_cm": 245, "label": "主入口"}
  ]
}
```

#### 3.1.2 基礎設施

**操作流程：**
1. 使用者在 Canvas 上點擊放置柱子（系統提供矩形/圓形柱子工具）
2. 點選柱子後可輸入精確尺寸
3. 電源配置：在牆面上點擊標示電源插座位置，輸入迴路編號、電壓/安培

**資料結構：**
```json
{
  "obstacles": [
    {"type": "column", "x_cm": 82, "y_cm": 341, "width_cm": 82, "depth_cm": 82}
  ],
  "electrical": {
    "voltage": 110,
    "circuits": 5,
    "outlets": [
      {"id": 1, "x_cm": 200, "y_cm": 0, "circuit": 1, "amps": 15}
    ]
  }
}
```

### 3.2 Step 2：佈置設定

#### 3.2.1 IP 資源配置

**操作流程：**
1. 系統顯示可用 IP 列表（從資料庫讀取）
2. 使用者勾選本次使用的 IP
3. 拖動滑桿調整各 IP 面積比例（即時更新 Canvas 上的分區預覽）
4. 可手動微調分區邊界

**UI 範例：**
```
 [v] miffy           [========--] 55%
 [v] moomin          [======----] 45%
 [ ] brunch_brother
 [ ] snoopy
              [預覽分區] [重置比例]
```

#### 3.2.2 道具選取

**操作流程：**
1. 左側面板顯示道具庫（分類篩選 + 搜尋）
2. 每個道具卡片顯示：縮圖、名稱、尺寸、庫存數量、IP 適配度
3. 使用者勾選「必放道具」（系統會優先排版這些）
4. 可設定每個道具的使用數量（不超過庫存）
5. **合規檢查提示**：防火材質為「待確認」或「否」的道具，顯示黃色/紅色警告

**篩選條件：**
- 依類別：結構 / 機台 / FRP / 櫃體 / 木作裝飾 / 展場道具
- 依 IP：通用 / miffy / moomin / ...
- 依狀態：可用 / 全部
- 依可移動性：可移動 / 需工具拆裝 / 全部

#### 3.2.3 特殊需求

**UI：**
- 多行文字輸入框，使用者可自由描述
- 範例提示：「需要輕食區」「入口正對面要放 3M 充氣 miffy」「走道寬度至少 150cm」
- 後端將此文字送 Claude API 解析為結構化約束條件

**AI 解析範例：**
```
輸入：「入口正對面要放 3M 充氣 miffy，走道寬度至少 150cm」
解析結果：
{
  "constraints": [
    {"type": "fixed_placement", "prop": "充氣miffy", "position": "opposite_entrance"},
    {"type": "min_aisle_width", "value_cm": 150}
  ]
}
```

### 3.3 Step 3：生成與調整

#### 3.3.1 初版生成

1. 使用者點擊「產生平配圖」
2. 前端呼叫後端 API，排版引擎執行
3. 結果回傳至 Canvas，顯示：
   - IP 分區底色
   - 每個道具的矩形（含名稱標籤）
   - 需電道具紅色標示
   - 入口/障礙物標示
4. 執行時間目標：< 3 秒

#### 3.3.2 互動調整 — 手動模式

**Canvas 操作：**
- **拖曳移動**：直接拖動道具矩形到新位置
- **旋轉**：選中後按 R 鍵或拖曳旋轉手把
- **刪除**：選中後按 Delete 或右鍵選單
- **新增**：從左側道具面板拖入 Canvas
- **對齊輔助**：靠近其他道具時顯示對齊線（snap-to-grid）
- **碰撞偵測**：即時檢查重疊，重疊時顯示紅色警告
- **尺寸標註**：選中道具顯示與相鄰道具/牆面的距離

#### 3.3.3 互動調整 — AI 對話模式

**UI：** 右下角浮動對話框
```
+------------------------------------+
| AI 助手                            |
|                                    |
| 你：拍貼機移到右下角               |
| AI：已將 2 台拍貼機移至右下角，     |
|     與牆面間距 80cm。               |
|     [查看變更] [還原]               |
|                                    |
| 你：走道太窄了，中間的層架往內縮   |
| AI：已將中央 3 組層架向內縮 50cm，  |
|     走道寬度從 90cm 增加到 140cm。  |
|     [查看變更] [還原]               |
|                                    |
| +----------------------------+     |
| | 輸入調整指令...            |[送出]|
| +----------------------------+     |
+------------------------------------+
```

**後端處理：**
1. 使用者指令 → Claude API 解析為操作指令
2. 操作指令套用到目前的佈局資料
3. 回傳更新後的佈局 + 變更說明
4. 前端即時更新 Canvas

**Token 用量控制：**
- 每次對話只傳目前佈局的摘要（道具清單 + 座標），不傳完整歷史
- 預估每次對話 ~2K input + ~500 output tokens
- 可在設定中限制每個專案的 AI 對話次數

### 3.4 Step 4：輸出功能

#### 3.4.1 平面圖輸出（SVG/PDF）

| 輸出格式 | 內容 | 用途 |
|---|---|---|
| SVG | 向量圖，可縮放 | 設計人員編輯、嵌入簡報 |
| PDF | A1/A3 比例尺平面圖 | 送審、列印現場使用 |

**圖面內容：**
- 場地外框 + 尺寸標註
- IP 分區底色 + 標籤
- 每個道具的位置、名稱、尺寸
- 入口/出口標示
- 柱子/障礙物
- 比例尺 + 圖例

#### 3.4.2 道具檢貨清單

| 欄位 | 說明 |
|---|---|
| prop_id | 道具編號 |
| 名稱 | 道具名稱 |
| 數量 | 本次使用數量 |
| 尺寸 | 長 x 寬 x 高 |
| 放置位置 | 「miffy 區 / 北牆旁」 |
| 防火材質 | 是/否/待確認 |
| 可移動性 | 可移動/需工具拆裝 |
| 需電源 | 是/否 |
| 倉庫棚號 | 取貨位置 |

**輸出格式：** PDF + Excel

#### 3.4.3 弱電走線圖

**圖面內容：**
- 場地底圖（同平面圖）
- 標示所有需電道具位置（紅色標記）
- 各道具的電力規格（電壓/功率/電流）
- 最近電源插座位置 + 建議走線路徑
- 各迴路負載統計表（總功率 / 總電流 / 是否超載警告）
- 預留給弱電廠商標示實際走線

#### 3.4.4 大視圖（立面圖參考）

- 各牆面的立面示意圖（wall elevation）
- 標示該牆面上的大圖輸出規格（寬 x 高）
- 標示掛載在牆面的道具高度

---

## 4. 資料庫設計

### 4.1 ER Diagram

```
+---------------+     +---------------+     +---------------+
|    venues     |     |   projects    |     |  project_     |
|               |     |               |     |  props        |
| id (PK)       |<----| venue_id (FK) |     |               |
| name          |     | id (PK)       |<----| project_id(FK)|
| location      |     | name          |     | prop_id (FK)  |-->+----------+
| width_cm      |     | created_at    |     | x_cm          |   |  props   |
| depth_cm      |     | status        |     | y_cm          |   |          |
| height_cm     |     | ip_config     |     | rotated       |   | id (PK)  |
| floor_plan_url|     | special_notes |     | zone_ip       |   | prop_id  |
| entrances     |     | layout_data   |     | quantity      |   | name     |
| obstacles     |     | ai_history    |     +---------------+   | category |
| electrical    |     +---------------+                         | width_cm |
+---------------+                                               | depth_cm |
                                                                | fire_safe|
                                                                | ...19欄  |
                                                                +----------+
```

### 4.2 主要資料表

| 資料表 | 用途 | 特殊欄位 |
|---|---|---|
| `props` | 道具庫（從現有 CSV 遷移） | 19 欄 + 圖示 URL |
| `venues` | 場地庫 | `entrances`, `obstacles`, `electrical` 用 JSONB |
| `projects` | 佈局專案 | `ip_config` (JSONB), `layout_data` (JSONB), `status` (draft/review/final) |
| `project_props` | 專案-道具關聯 | 座標、旋轉、分區、數量 |
| `ip_brands` | IP 品牌主檔 | 名稱、色碼、logo URL |
| `output_history` | 輸出紀錄 | PDF/SVG 檔案 URL、版本號 |

---

## 5. API 設計

### 5.1 RESTful Endpoints

```
# -- 道具管理 --
GET    /api/props                    # 道具列表（支援篩選、分頁）
GET    /api/props/{prop_id}          # 單一道具詳情
PATCH  /api/props/{prop_id}          # 更新道具欄位

# -- 場地管理 --
GET    /api/venues                   # 場地列表
POST   /api/venues                   # 新增場地
GET    /api/venues/{venue_id}        # 場地詳情
PATCH  /api/venues/{venue_id}        # 更新場地
POST   /api/venues/{venue_id}/upload # 上傳場地底圖

# -- 專案（佈局） --
GET    /api/projects                 # 專案列表
POST   /api/projects                 # 建立新專案
GET    /api/projects/{id}            # 專案詳情（含佈局資料）
PATCH  /api/projects/{id}            # 更新專案
POST   /api/projects/{id}/generate   # 執行自動排版
PATCH  /api/projects/{id}/props      # 批次更新道具座標（手動拖曳後存檔）

# -- AI 對話 --
POST   /api/projects/{id}/ai-chat   # AI 對話式調整
       Body: {"message": "拍貼機移到右下角"}
       Response: {"layout_changes": [...], "reply": "已移動..."}

# -- 輸出 --
POST   /api/projects/{id}/export/svg          # 輸出 SVG
POST   /api/projects/{id}/export/pdf          # 輸出 PDF
POST   /api/projects/{id}/export/picking-list # 輸出檢貨清單
POST   /api/projects/{id}/export/electrical   # 輸出弱電走線圖

# -- IP 品牌 --
GET    /api/ip-brands                # IP 品牌列表
```

### 5.2 WebSocket（即時互動）

```
WS /ws/projects/{id}/canvas
   # 雙向：Canvas 拖曳操作即時同步
   # 用途：未來支援多人協作
```

---

## 6. 前端頁面結構

### 6.1 路由規劃

```
/                          -> 首頁（專案列表）
/projects/new              -> 建立新專案（Wizard Step 1~2）
/projects/{id}/edit        -> 編輯佈局（Step 3 — Canvas 主畫面）
/projects/{id}/export      -> 輸出頁面（Step 4）
/props                     -> 道具庫管理
/venues                    -> 場地庫管理
```

### 6.2 Canvas 編輯頁（核心頁面）

```
+-----------------------------------------------------+
| [< 返回] 夢時代 miffy70+moomin80    [儲存] [輸出 v] |
+------------+----------------------------------------+
|            |                                        |
|  道具面板  |          Konva.js Canvas                |
|            |                                        |
|  搜尋      |    +-----------------------------+     |
|            |    |  miffy 區    |  moomin 區   |     |
| > 結構     |    |              |              |     |
| > 機台     |    |  [大扭蛋]    |  [FRP姆明]   |     |
| > FRP      |    |  [高木層架]  |  [拍貼機]    |     |
| > 櫃體     |    |              |              |     |
| > 木作裝飾 |    |  -> 入口     |              |     |
|            |    +-----------------------------+     |
| ---------  |                                        |
| 屬性面板   |    縮放：[-] 100% [+]   圖層：on off   |
| (選中道具) |                                        |
| 名稱：大扭蛋|                                       |
| 尺寸：200x200|                                      |
| 電力：110V  |    +------------------------------+   |
| 防火：是    |    | AI: 拍貼機移到右下角          |   |
| [旋轉][刪除]|   |    > 已移動 2 台... [還原]    |   |
|            |    | [輸入指令...]          [送出]  |   |
+------------+----+------------------------------+---+
| 統計：已放置 125 件 | 需電 11 件 | 總功率 4.2kW     |
+-----------------------------------------------------+
```

---

## 7. 開發階段規劃

### Sprint 0：基礎建設（1 週）

| # | 工作項目 | 說明 |
|---|---|---|
| 1 | 專案初始化 | monorepo：`/frontend` (React) + `/backend` (FastAPI) |
| 2 | PostgreSQL 設定 | 本地 Docker Compose + schema migration (Alembic) |
| 3 | 道具資料遷移 | CSV -> PostgreSQL（含 4 個合規欄位） |
| 4 | FastAPI 骨架 | CORS、認證中間件、props CRUD API |
| 5 | React 骨架 | 路由、Ant Design 佈局、API Client |

### Sprint 1：環境定義 — Step 1（1~2 週）

| # | 工作項目 | 說明 |
|---|---|---|
| 1 | 場地 CRUD API | POST/GET/PATCH venues |
| 2 | 圖片上傳 | 場地底圖上傳至 Google Drive 或本地 |
| 3 | Canvas 底圖顯示 | react-konva 載入底圖 + 縮放平移 |
| 4 | 比例校準工具 | 在圖上拉線 -> 輸入實際長度 -> 計算 scale |
| 5 | 入口標示工具 | 點擊牆面 -> 設定入口寬度/方向 |
| 6 | 障礙物標示 | 放置矩形柱子 + 輸入尺寸 |
| 7 | 電源標示 | 在牆面放置插座圖示 + 設定迴路 |
| 8 | 手動定義模式 | 不上傳圖，直接輸入尺寸產生空白矩形 |

### Sprint 2：佈置設定 — Step 2（1 週）

| # | 工作項目 | 說明 |
|---|---|---|
| 1 | IP 品牌管理 | ip_brands 表 + API + 前端選擇器 |
| 2 | IP 比例滑桿 | 調整比例 -> Canvas 即時預覽分區 |
| 3 | 道具選取面板 | 分類篩選 + 搜尋 + 勾選必放 + 數量設定 |
| 4 | 合規警告 | 防火材質/使用次數的視覺提醒 |
| 5 | 特殊需求輸入 | 多行文字框 + 範例提示 |

### Sprint 3：自動排版 + Canvas 互動 — Step 3（2 週）

| # | 工作項目 | 說明 |
|---|---|---|
| 1 | 排版引擎 API | `POST /projects/{id}/generate` -> 呼叫現有 Python 引擎 |
| 2 | Canvas 道具渲染 | 排版結果 -> Konva 矩形 + 文字標籤 |
| 3 | 拖曳移動 | 道具自由拖曳 + snap-to-grid |
| 4 | 旋轉 / 刪除 | 選中操作 |
| 5 | 碰撞偵測 | 即時高亮重疊 |
| 6 | 屬性面板 | 選中道具顯示詳細資訊 |
| 7 | 新增道具 | 從面板拖入 Canvas |
| 8 | 儲存佈局 | 座標批次更新 API |

### Sprint 4：AI 對話 + 輸出 — Step 3c & Step 4（1~2 週）

| # | 工作項目 | 說明 |
|---|---|---|
| 1 | AI Gateway | Claude API 整合，佈局摘要 -> 解析指令 -> 套用變更 |
| 2 | 對話 UI | 浮動對話框 + 歷史紀錄 + 還原操作 |
| 3 | SVG 輸出 | 現有引擎增強（尺寸標註、比例尺） |
| 4 | PDF 輸出 | reportlab A1/A3 排版 |
| 5 | 檢貨清單 | Excel (openpyxl) + PDF |
| 6 | 弱電走線圖 | 需電道具標示 + 迴路負載統計 |

### Sprint 5：完善與部署（1 週）

| # | 工作項目 | 說明 |
|---|---|---|
| 1 | 專案列表頁 | 歷史專案瀏覽、複製、刪除 |
| 2 | 場地庫 / 道具庫管理頁 | CRUD 介面 |
| 3 | 部署 | Docker Compose -> Render.com / Railway |
| 4 | 基本認證 | 簡易登入（初期 JWT） |

---

## 8. 檔案結構規劃

```
iam-openstore-layout/
|-- frontend/                    # React App
|   |-- src/
|   |   |-- components/
|   |   |   |-- Canvas/          # Konva.js 相關元件
|   |   |   |   |-- LayoutCanvas.tsx    # 主 Canvas
|   |   |   |   |-- PropRect.tsx        # 道具矩形元件
|   |   |   |   |-- ZoneOverlay.tsx     # IP 分區底色
|   |   |   |   |-- ObstacleMarker.tsx  # 柱子標記
|   |   |   |   +-- EntranceMarker.tsx  # 入口標記
|   |   |   |-- Wizard/          # Step 1~2 導引步驟
|   |   |   |   |-- VenueSetup.tsx
|   |   |   |   |-- IPConfig.tsx
|   |   |   |   +-- PropSelector.tsx
|   |   |   |-- Sidebar/         # 左側面板
|   |   |   |   |-- PropPanel.tsx
|   |   |   |   +-- PropertyPanel.tsx
|   |   |   +-- AIChat/          # AI 對話框
|   |   |       +-- ChatBox.tsx
|   |   |-- pages/
|   |   |   |-- ProjectList.tsx
|   |   |   |-- ProjectCreate.tsx
|   |   |   |-- ProjectEdit.tsx
|   |   |   +-- ProjectExport.tsx
|   |   |-- api/                 # API Client
|   |   +-- types/               # TypeScript 型別
|   +-- package.json
|
|-- backend/                     # FastAPI App
|   |-- app/
|   |   |-- main.py              # FastAPI 入口
|   |   |-- models/              # SQLAlchemy models
|   |   |   |-- prop.py
|   |   |   |-- venue.py
|   |   |   +-- project.py
|   |   |-- routers/             # API Routes
|   |   |   |-- props.py
|   |   |   |-- venues.py
|   |   |   |-- projects.py
|   |   |   +-- ai_chat.py
|   |   |-- services/            # 業務邏輯
|   |   |   |-- layout_service.py     # 呼叫排版引擎
|   |   |   |-- export_service.py     # SVG/PDF/Excel 輸出
|   |   |   +-- ai_service.py        # Claude API 整合
|   |   +-- migrations/          # Alembic
|   +-- requirements.txt
|
|-- engine/                      # 排版引擎（現有）
|   |-- layout_engine.py
|   |-- placement_rules.py
|   +-- venues/
|
|-- docker-compose.yml           # PostgreSQL + 開發環境
+-- WebApp開發規劃書.md
```

---

## 9. 需要討論/確認的問題

| # | 問題 | 影響範圍 | 建議 |
|---|---|---|---|
| 1 | **認證方式**：是否需要帳號登入？還是內部工具不需要？ | Sprint 5 | 初期建議簡單 JWT 登入，不做複雜權限 |
| 2 | **多人協作**：是否需要多人同時編輯同一張平配圖？ | WebSocket 架構 | 初版不做，預留 WebSocket 接口即可 |
| 3 | **歷史版本**：是否需要保存每次修改的歷史，方便 undo/比較？ | 資料庫設計 | 建議做，用 `layout_snapshots` 表存版本 |
| 4 | **Claude API key**：AI 對話功能需要 Anthropic API key，費用如何管控？ | Sprint 4 | 建議設每專案 AI 對話次數上限 |
| 5 | **道具照片來源**：目前 70 筆道具無圖，是否安排拍照？ | 道具選取面板 UX | 有圖才能讓設計人員快速辨識 |
| 6 | **部署環境**：公司內網 or 公開網址？ | 部署 + 安全 | 建議先用公開網址 + JWT，後續可加 VPN |
| 7 | **立面圖自動生成**：大視圖（牆面立面）是否需要自動生成，還是手動製作？ | Sprint 4 | 初版先做簡易版（牆面 + 掛載物標高） |
| 8 | **消防法規**：逃生通道最小寬度、滅火器間距等規範，是否需要系統自動檢查？ | 排版引擎 | 建議做，可參考各場地消防審查要求 |

---

## 10. 開發時程預估

```
Sprint 0  基礎建設          ====              1 週
Sprint 1  Step 1 環境定義   ========          2 週
Sprint 2  Step 2 佈置設定   ====              1 週
Sprint 3  Step 3 生成與調整 ========          2 週
Sprint 4  Step 4 輸出 + AI  ========          2 週
Sprint 5  完善與部署        ====              1 週
                            ------------------
                            合計：約 9 週（可用版本）
```

**MVP 最快路徑（4 週可用）：**
- Sprint 0 + Sprint 1（手動定義模式，跳過底圖上傳）+ Sprint 3（Canvas + 自動排版）
- 先不做 AI 對話，先用手動拖曳
- 先輸出 SVG，跳過 PDF/Excel

---

## 11. 下一步行動

1. **確認第 9 節的討論問題**
2. **Sprint 0 開始**：建立 monorepo、Docker Compose、資料庫 migration
3. **同步進行**：將現有道具 CSV（含 4 個合規欄位）遷移到 PostgreSQL
