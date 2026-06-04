"""
批次產出道具 QR Code 可列印 PDF

每個 QR Code 連結至 Google Sheets 對應列，掃描後可直接查看該道具的
尺寸規格、圖示、庫存狀態等所有資訊。

PDF 版面：每頁 4×4 = 16 個 QR Code，每格含道具 ID 與名稱。

需求安裝（使用 Rice-erp-LogiSync venv）：
    pip install "qrcode[pil]" reportlab

使用方式：
    source ../Rice-erp-LogiSync/venv/bin/activate
    python generate_qrcodes.py
"""

import csv
import io
from pathlib import Path

import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

# ── 設定區 ──────────────────────────────────────────────
CSV_PATH = Path(__file__).parent / "道具清單-5大維度.csv"
OUTPUT_PDF = Path(__file__).parent / "道具QR_Code.pdf"
SHEET_ID = "1YmZBu0n22LuhsZ8QaOvqzdXMHWw5RMUZvdnObElgSGw"

COLS_PER_ROW = 4
ROWS_PER_PAGE = 4
CELLS_PER_PAGE = COLS_PER_ROW * ROWS_PER_PAGE

PAGE_W, PAGE_H = A4
MARGIN = 1.2 * cm
CELL_W = (PAGE_W - 2 * MARGIN) / COLS_PER_ROW
CELL_H = (PAGE_H - 2 * MARGIN) / ROWS_PER_PAGE
QR_SIZE = min(CELL_W, CELL_H) * 0.65
# ────────────────────────────────────────────────────────


def make_qr_image(url: str) -> ImageReader:
    """產生 QR Code 並回傳 reportlab ImageReader。"""
    img = qrcode.make(url, box_size=6, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def read_props(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def draw_cell(c: canvas.Canvas, x: float, y: float, prop: dict, sheets_row: int):
    """在 (x, y) 位置繪製一個 QR Code 格子（左下角為原點）。"""
    prop_id = prop["prop_id"]
    name = prop["名稱"]
    url = (
        f"https://docs.google.com/spreadsheets/d/{SHEET_ID}"
        f"/edit#gid=0&range=A{sheets_row}"
    )

    qr_img = make_qr_image(url)
    qr_x = x + (CELL_W - QR_SIZE) / 2
    qr_y = y + CELL_H * 0.25

    # 框線
    c.setStrokeColorRGB(0.85, 0.85, 0.85)
    c.setLineWidth(0.5)
    c.rect(x, y, CELL_W, CELL_H)

    # QR Code 圖片
    c.drawImage(qr_img, qr_x, qr_y, width=QR_SIZE, height=QR_SIZE)

    # prop_id（小灰字）
    c.setFont("Helvetica", 7)
    c.setFillColorRGB(0.5, 0.5, 0.5)
    c.drawCentredString(x + CELL_W / 2, y + CELL_H * 0.18, prop_id)

    # 道具名稱（粗體，截短避免溢出）
    c.setFont("Helvetica-Bold", 8)
    c.setFillColorRGB(0, 0, 0)
    display_name = name if len(name) <= 14 else name[:13] + "…"
    c.drawCentredString(x + CELL_W / 2, y + CELL_H * 0.08, display_name)


def main():
    props = read_props(CSV_PATH)
    active = [p for p in props if p.get("庫存狀態") == "可用"]
    print(f"可用道具：{len(active)} 筆（共 {len(props)} 筆）")

    c = canvas.Canvas(str(OUTPUT_PDF), pagesize=A4)
    c.setTitle("IAM 道具清單 QR Code")

    for page_start in range(0, len(active), CELLS_PER_PAGE):
        page_items = active[page_start : page_start + CELLS_PER_PAGE]

        for idx, prop in enumerate(page_items):
            col = idx % COLS_PER_ROW
            row = (ROWS_PER_PAGE - 1) - (idx // COLS_PER_ROW)
            x = MARGIN + col * CELL_W
            y = MARGIN + row * CELL_H

            sheets_row = props.index(prop) + 2  # header 是第1列，資料從第2列開始
            draw_cell(c, x, y, prop, sheets_row)

        c.showPage()

    c.save()
    total_pages = -(-len(active) // CELLS_PER_PAGE)
    print(f"✅ 完成！PDF 已儲存：{OUTPUT_PDF}")
    print(f"   共 {total_pages} 頁，{len(active)} 個 QR Code")


if __name__ == "__main__":
    main()
