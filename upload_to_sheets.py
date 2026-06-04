"""
上傳道具清單 CSV 到 Google Sheets

直接重用 Rice-erp-LogiSync 的 credentials.json + token.json，
不需要重新授權。

需求安裝（使用 Rice-erp-LogiSync 的 venv 即可）：
    pip install gspread google-auth-oauthlib

使用方式：
    # 方式一：使用 Rice-erp-LogiSync 的 venv
    source ../Rice-erp-LogiSync/venv/bin/activate
    python upload_to_sheets.py

    # 方式二：自行安裝
    pip install gspread google-auth-oauthlib
    python upload_to_sheets.py
"""

import csv
from pathlib import Path

import gspread
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# ── 設定區 ──────────────────────────────────────────────
CSV_PATH = Path(__file__).parent / "道具清單-5大維度.csv"
SHEET_TITLE = "IAM 道具清單－5大維度"

# 直接指向 Rice-erp-LogiSync 的現有憑證
_ERP_ROOT = Path(__file__).parent.parent / "Rice-erp-LogiSync"
CREDENTIALS_FILE = _ERP_ROOT / "credentials.json"
TOKEN_FILE = _ERP_ROOT / "token.json"

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

# Google Drive 目標資料夾（iam-layout）
DRIVE_FOLDER_ID = "1BS2m9oKh34Ri1r-3cyLmQhfnRmUUtuRZ"
# ────────────────────────────────────────────────────────

# 欄位寬度（對應 15 個欄位，單位 px）
COLUMN_WIDTHS = [80, 80, 180, 80, 70, 70, 70, 120, 70, 70, 70, 110, 80, 80, 280]

# 狀態欄背景色對應
STATUS_COLORS = {
    "可用":     {"red": 0.85, "green": 0.96, "blue": 0.85},
    "不可用":   {"red": 1.0,  "green": 0.85, "blue": 0.85},
    "已退役":   {"red": 0.9,  "green": 0.9,  "blue": 0.9},
    "租借":     {"red": 1.0,  "green": 0.95, "blue": 0.8},
    "狀態不明": {"red": 1.0,  "green": 1.0,  "blue": 0.8},
}
STATUS_COL_INDEX = 12  # 0-based，第 13 欄「庫存狀態」


def get_credentials():
    """
    重用 Rice-erp-LogiSync 的 token.json。
    token 過期時自動 refresh；完全沒有 token 才走瀏覽器授權流程。
    """
    creds = None

    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDENTIALS_FILE.exists():
                raise FileNotFoundError(
                    f"\n找不到憑證檔案：{CREDENTIALS_FILE}\n"
                    "請確認 Rice-erp-LogiSync 路徑正確，或手動指定 CREDENTIALS_FILE。"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_FILE), SCOPES
            )
            creds = flow.run_local_server(port=0)

        # 更新 token（同時更新 Rice-erp-LogiSync 的 token.json）
        with open(TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    return creds


def read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


def apply_header_format(ws):
    """第一列：藍底白字粗體＋置中。"""
    ws.format(
        "A1:O1",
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
    """依「庫存狀態」欄值替整列上底色。"""
    requests = []
    for row_idx, row in enumerate(rows, start=2):  # row 2 開始（跳過 header）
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
    print("📄 讀取 CSV...")
    header, rows = read_csv(CSV_PATH)
    print(f"   共 {len(rows)} 筆道具資料，{len(header)} 個欄位")

    print("🔐 取得 Google 授權...")
    creds = get_credentials()
    gc = gspread.authorize(creds)

    print(f'📊 建立 Google Sheets：「{SHEET_TITLE}」...')
    spreadsheet = gc.create(SHEET_TITLE)
    ws = spreadsheet.sheet1
    ws.update_title("Props_Table")

    print("✍️  寫入資料...")
    ws.update([header] + rows, value_input_option="RAW")

    print("🎨 套用格式...")
    apply_header_format(ws)
    apply_column_widths(ws)
    apply_status_row_colors(ws, rows)
    ws.freeze(rows=1)

    print("📁 移動至 iam-layout 資料夾...")
    drive = build("drive", "v3", credentials=creds)
    # 取得目前的父資料夾，再換成 iam-layout
    file_meta = drive.files().get(fileId=spreadsheet.id, fields="parents").execute()
    prev_parents = ",".join(file_meta.get("parents", []))
    drive.files().update(
        fileId=spreadsheet.id,
        addParents=DRIVE_FOLDER_ID,
        removeParents=prev_parents,
        fields="id, parents",
    ).execute()

    url = f"https://docs.google.com/spreadsheets/d/{spreadsheet.id}"
    print(f"\n✅ 完成！請點開連結查看：\n   {url}\n")
    return url


if __name__ == "__main__":
    main()
