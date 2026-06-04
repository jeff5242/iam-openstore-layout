"""
更新既有的 Google Sheets 道具清單（176 筆）

開啟既有的試算表（by ID），保留「圖示連結」欄，
用最新 CSV 覆寫其他 15 欄，再補回圖示連結。

使用方式：
    source ../Rice-erp-LogiSync/venv/bin/activate
    python update_sheets.py
"""

import csv
from pathlib import Path

import gspread
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

# ── 設定區 ──────────────────────────────────────────────
CSV_PATH = Path(__file__).parent / "道具清單-5大維度.csv"
EXISTING_SHEET_ID = "1PFxR7CIoeGe13X5tMzNHQ3bUMD_JOtf7B2PEgNkEVb0"

_ERP_ROOT = Path(__file__).parent.parent / "Rice-erp-LogiSync"
CREDENTIALS_FILE = _ERP_ROOT / "credentials.json"
TOKEN_FILE = _ERP_ROOT / "token.json"

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# Google Sheet 的 16 欄（前 15 欄來自 CSV，第 16 欄為圖示連結）
SHEET_HEADER = [
    "prop_id", "類別", "名稱", "可用數量",
    "長_cm", "寬_cm", "高_cm", "功能標籤",
    "電壓_V", "功率_W", "電流_A", "IP適配度",
    "庫存狀態", "購入年月", "注意事項", "圖示連結",
]

# 欄位寬度（16 欄）
COLUMN_WIDTHS = [80, 80, 180, 80, 70, 70, 70, 120, 70, 70, 70, 110, 80, 80, 280, 300]

STATUS_COLORS = {
    "可用":     {"red": 0.85, "green": 0.96, "blue": 0.85},
    "不可用":   {"red": 1.0,  "green": 0.85, "blue": 0.85},
    "已退役":   {"red": 0.9,  "green": 0.9,  "blue": 0.9},
    "租借":     {"red": 1.0,  "green": 0.95, "blue": 0.8},
    "狀態不明": {"red": 1.0,  "green": 1.0,  "blue": 0.8},
}
STATUS_COL_INDEX = 12  # 0-based

# 舊名 → 新名 對應表（上次比對結果）
NAME_MAP = {
    "嗡嗡米拍貼機": "嚕嚕米拍貼機",
    "嗡嗡米扭蛋機": "嚕嚕米扭蛋機",
    "嗡嗡米手機殼機": "嚕嚕米手機殼機",
    "嗡嗡米娃娃機": "嚕嚕米娃娃機",
    "拍貼機（嗡嗡米）": "嚕嚕米拍貼機",
    "扭蛋機（嗡嗡米）": "嚕嚕米扭蛋機",
    "櫃欄": "櫃檯",
}


def get_credentials():
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDENTIALS_FILE.exists():
                raise FileNotFoundError(f"找不到憑證檔案：{CREDENTIALS_FILE}")
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_FILE), SCOPES
            )
            creds = flow.run_local_server(port=0)
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())
    return creds


def read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


def build_photo_map(old_rows: list[list[str]]) -> tuple[dict[str, str], dict[str, str]]:
    """
    從舊 Sheet 資料建立 prop_id → 圖示連結 對應。
    同時建立 名稱 → 圖示連結 作為備用匹配。
    """
    by_id: dict[str, str] = {}
    by_name: dict[str, str] = {}

    for row in old_rows:
        if len(row) < 16:
            continue
        pid = row[0].strip()
        name = row[2].strip()
        link = row[15].strip()
        if link:
            by_id[pid] = link
            by_name[name] = link
            new_name = NAME_MAP.get(name)
            if new_name:
                by_name[new_name] = link

    return by_id, by_name


def apply_header_format(ws):
    ws.format(
        "A1:P1",
        {
            "backgroundColor": {"red": 0.22, "green": 0.46, "blue": 0.77},
            "textFormat": {
                "bold": True,
                "foregroundColor": {"red": 1.0, "green": 1.0, "blue": 1.0},
            },
            "horizontalAlignment": "CENTER",
        },
    )


def apply_column_widths(ws):
    requests = [
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": ws.id,
                    "dimension": "COLUMNS",
                    "startIndex": i,
                    "endIndex": i + 1,
                },
                "properties": {"pixelSize": w},
                "fields": "pixelSize",
            }
        }
        for i, w in enumerate(COLUMN_WIDTHS)
    ]
    ws.spreadsheet.batch_update({"requests": requests})


def apply_status_row_colors(ws, rows: list[list[str]]):
    requests = []
    for row_idx, row in enumerate(rows, start=2):
        if len(row) <= STATUS_COL_INDEX:
            continue
        status = row[STATUS_COL_INDEX].strip()
        color = STATUS_COLORS.get(status)
        if not color:
            continue
        requests.append(
            {
                "repeatCell": {
                    "range": {
                        "sheetId": ws.id,
                        "startRowIndex": row_idx - 1,
                        "endRowIndex": row_idx,
                        "startColumnIndex": 0,
                        "endColumnIndex": len(COLUMN_WIDTHS),
                    },
                    "cell": {"userEnteredFormat": {"backgroundColor": color}},
                    "fields": "userEnteredFormat.backgroundColor",
                }
            }
        )
    if requests:
        ws.spreadsheet.batch_update({"requests": requests})


def main():
    print("📄 讀取本地 CSV...")
    csv_header, csv_rows = read_csv(CSV_PATH)
    print(f"   共 {len(csv_rows)} 筆道具，{len(csv_header)} 個欄位")

    print("🔐 取得 Google 授權...")
    creds = get_credentials()
    gc = gspread.authorize(creds)

    print(f"📊 開啟既有試算表 {EXISTING_SHEET_ID}...")
    spreadsheet = gc.open_by_key(EXISTING_SHEET_ID)
    ws = spreadsheet.sheet1

    print("📥 讀取舊資料（保留圖示連結）...")
    old_data = ws.get_all_values()
    old_rows = old_data[1:] if len(old_data) > 1 else []
    print(f"   舊資料 {len(old_rows)} 筆")

    photo_by_id, photo_by_name = build_photo_map(old_rows)
    print(f"   找到 {len(photo_by_id)} 筆圖示連結（by ID）")

    # 組合新資料：取 CSV 前 15 欄 + 匹配圖示連結
    new_rows = []
    matched = 0
    for row in csv_rows:
        sheet_row = row[:15]
        pid = row[0].strip()
        name = row[2].strip()

        link = photo_by_id.get(pid, "") or photo_by_name.get(name, "")
        if link:
            matched += 1
        sheet_row.append(link)
        new_rows.append(sheet_row)

    print(f"   成功匹配 {matched}/{len(new_rows)} 筆圖示連結")

    print("🗑️  清除舊內容...")
    ws.clear()

    print(f"✍️  寫入新資料（16 欄 × {len(new_rows)} 筆）...")
    ws.update([SHEET_HEADER] + new_rows, value_input_option="RAW")

    print("🎨 套用格式...")
    apply_header_format(ws)
    apply_column_widths(ws)
    apply_status_row_colors(ws, new_rows)
    ws.freeze(rows=1)

    url = f"https://docs.google.com/spreadsheets/d/{EXISTING_SHEET_ID}"
    print(f"\n✅ 更新完成！{len(new_rows)} 筆道具已寫入")
    print(f"   {url}\n")
    return url


if __name__ == "__main__":
    main()
