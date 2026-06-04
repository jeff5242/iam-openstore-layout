"""
道具屬性擴充說明書 — PDF 生成腳本

產出一份給客戶填寫的道具屬性擴充表，包含：
1. 現有欄位一覽
2. 建議新增欄位（含格式、範例、必填/選填）
3. 填寫說明與範例

用法：python3 generate_props_attribute_pdf.py
"""
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak,
)

# 中文字型
pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
FONT = 'STSong-Light'

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name='CNTitle', fontName=FONT, fontSize=18, leading=24,
    spaceAfter=12, alignment=1,
))
styles.add(ParagraphStyle(
    name='CNH2', fontName=FONT, fontSize=14, leading=18,
    spaceAfter=8, spaceBefore=16, textColor=colors.HexColor('#1565C0'),
))
styles.add(ParagraphStyle(
    name='CNBody', fontName=FONT, fontSize=10, leading=14,
    spaceAfter=6,
))
styles.add(ParagraphStyle(
    name='CNSmall', fontName=FONT, fontSize=8, leading=11,
))
styles.add(ParagraphStyle(
    name='CNNote', fontName=FONT, fontSize=9, leading=12,
    textColor=colors.HexColor('#666'), spaceAfter=4,
))


def build_pdf():
    doc = SimpleDocTemplate(
        'output/道具屬性擴充說明書.pdf',
        pagesize=A4,
        leftMargin=1.5*cm, rightMargin=1.5*cm,
        topMargin=2*cm, bottomMargin=2*cm,
    )
    story = []

    # ── 封面 ──
    story.append(Spacer(1, 3*cm))
    story.append(Paragraph('IAM 快閃店佈局系統', styles['CNTitle']))
    story.append(Paragraph('道具屬性擴充說明書', styles['CNTitle']))
    story.append(Spacer(1, 1*cm))
    story.append(Paragraph('— 請客戶依此表補充道具資料 —', styles['CNNote']))
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph('版本：2026-05-25', styles['CNNote']))
    story.append(Paragraph('目的：讓自動佈局引擎能更精準地安排道具位置', styles['CNNote']))
    story.append(PageBreak())

    # ── 第一部分：現有欄位一覽 ──
    story.append(Paragraph('一、現有欄位（已在道具清單 CSV 中）', styles['CNH2']))
    story.append(Paragraph(
        '以下欄位是目前道具清單已有的資料，引擎已能使用：', styles['CNBody']))

    existing_data = [
        ['欄位名稱', '格式', '範例', '用途'],
        ['prop_id', '文字', 'P-001', '唯一識別碼'],
        ['類別', '文字', '機台/FRP/櫃體', '道具大分類'],
        ['名稱', '文字', '大扭蛋機', '道具名稱'],
        ['可用數量', '數字/文字', '5 / 多 / 少', '庫存數量'],
        ['長_cm', '數字', '200', '長度（公分）'],
        ['寬_cm', '數字', '200', '寬度（公分）'],
        ['高_cm', '數字', '240', '高度（公分）'],
        ['功能標籤', '文字', '互動機台', '功能分類'],
        ['電壓_V', '數字', '110', '電壓需求'],
        ['功率_W', '數字', '400', '功率'],
        ['IP適配度', '文字', '通用/客製:moomin', '品牌限定'],
        ['庫存狀態', '文字', '可用/不可用', '是否可用'],
        ['購入年月', '日期', '2025/3', '購入時間'],
        ['注意事項', '文字', '搖桿位置須確認', '特殊注意'],
        ['防火材質', '文字', '是/否/待確認', '消防合規'],
        ['使用類型', '文字', '可重複/一次性', '使用方式'],
        ['可移動性', '文字', '可移動/需工具拆裝', '搬運方式'],
    ]

    t = Table(existing_data, colWidths=[3*cm, 3*cm, 4*cm, 7*cm])
    t.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), FONT),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1565C0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#DDD')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1),
         [colors.white, colors.HexColor('#F5F5F5')]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t)
    story.append(PageBreak())

    # ── 第二部分：建議新增欄位 ──
    story.append(Paragraph('二、建議新增欄位（請客戶補充）', styles['CNH2']))
    story.append(Paragraph(
        '以下欄位能讓自動佈局引擎做出更接近人工設計的排版效果。'
        '標示「必填」的欄位對排版品質影響最大，請優先填寫。',
        styles['CNBody']))

    new_fields = [
        ['安裝方式', '選項', '必填',
         '落地 / 壁掛 / 懸吊 / 桌上',
         '決定放置策略。壁掛道具會貼牆安裝，'
         '懸吊道具掛天花板，落地道具佔地面積。'],
        ['需靠牆', '選項', '必填',
         '必須 / 建議 / 不需要',
         '壁櫃「必須」靠牆，木層架「建議」靠牆，'
         '流水台「不需要」靠牆。影響沿牆排列優先順序。'],
        ['前方淨空距離_cm', '數字', '必填',
         '120 / 100 / 0',
         'FRP打卡點需120cm以上拍照空間，'
         '扭蛋機前方需100cm操作空間，層架可為0。'],
        ['引流等級', '選項', '必填',
         '高 / 中 / 低',
         '高引流道具（FRP/大型裝飾）放展場中段或深處吸引人流，'
         '低引流道具（層架/桌子）沿牆佈置。'],
        ['消費類型', '選項', '建議',
         '高週轉 / 展示 / 體驗',
         '高週轉（扭蛋/拍貼）放門口方便快速消費，'
         '體驗類（DIY/投影）放深處延長停留。'],
        ['組合搭配', 'prop_id 列表', '建議',
         'P-005,P-006',
         '必須相鄰放置的道具組合。例如：大扭蛋機(P-005)+'
         '獎項櫃(P-006)、洞洞板(P-001)+八格櫃(P-132)。'],
        ['品牌展示規則', '選項', '建議',
         '單品牌 / 混合可',
         '強制單品牌層架不混放（品牌授權要求），'
         '或允許混合展示。'],
        ['可疊放', '選項', '選填',
         '是 / 否',
         '小扭蛋可上下疊放（H130cm x 2），'
         '木箱可堆疊展示。影響高度利用計算。'],
        ['需電類型', '選項', '建議',
         '110V / 220V / 不需電',
         '配合場地迴路分配，避免同一迴路接太多大功率道具'
         '（如扭蛋400W+拍貼400W）導致跳電。'],
        ['搬運限制', '選項', '建議',
         '正常 / 需貨梯 / 不可傾斜 / 需多人',
         '姆明房子(H350cm)、美寶(H149cm)等大型FRP'
         '需確認貨梯高度寬度是否可進出。'],
        ['IP審核狀態', '選項', '必填',
         '已過審 / 待審 / 已被拒',
         '老舊miffy FRP（大紅/大橘/旗袍/花衣）需重新過審，'
         '充氣氣球打樣未過。影響是否可上架。'],
        ['使用次數剩餘', '數字', '選填',
         '15 / 3 / 0',
         '接近壽命上限的道具（如FRP建議20次）預警。'
         '0次表示需要汰換或維修。'],
        ['背面可展示', '選項', '選填',
         '是 / 否',
         '雙面展示的隔板牆、白鐵架中間可延長。'
         '「是」的道具可作為區域隔間使用。'],
        ['最低天花高度_cm', '數字', '建議',
         '350 / 400 / 0',
         '姆明房子需350cm、充氣偶需400cm天花高度。'
         '0表示無特殊要求。用於場地適配檢查。'],
        ['重量_kg', '數字', '選填',
         '50 / 120 / 5',
         '影響搬運人力規劃和場地承重確認。'
         '大型FRP和機台通常較重。'],
    ]

    for page_start in range(0, len(new_fields), 8):
        page_fields = new_fields[page_start:page_start + 8]

        for f in page_fields:
            field_name, fmt, required, example, desc = f

            if required == '必填':
                req_color = '#D32F2F'
            elif required == '建議':
                req_color = '#EF6C00'
            else:
                req_color = '#666'

            row_data = [
                [Paragraph(f'<b>{field_name}</b>',
                           ParagraphStyle('f', fontName=FONT, fontSize=10)),
                 Paragraph(f'格式：{fmt}', styles['CNSmall']),
                 Paragraph(
                     f'<font color="{req_color}"><b>[{required}]</b></font>',
                     ParagraphStyle('r', fontName=FONT, fontSize=9)),
                 ],
                [Paragraph(
                     f'範例：<font color="#1565C0">{example}</font>',
                     ParagraphStyle('e', fontName=FONT, fontSize=9)),
                 '', ''],
                [Paragraph(desc, styles['CNSmall']), '', ''],
            ]

            t = Table(row_data, colWidths=[8 * cm, 5 * cm, 4 * cm])
            t.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, -1), FONT),
                ('SPAN', (0, 1), (2, 1)),
                ('SPAN', (0, 2), (2, 2)),
                ('BACKGROUND', (0, 0), (-1, 0),
                 colors.HexColor('#E3F2FD')),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
                ('TOPPADDING', (0, 0), (-1, -1), 3),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCC')),
            ]))
            story.append(t)
            story.append(Spacer(1, 0.3 * cm))

        if page_start + 8 < len(new_fields):
            story.append(PageBreak())

    story.append(PageBreak())

    # ── 第三部分：填寫範例 ──
    story.append(Paragraph('三、填寫範例', styles['CNH2']))
    story.append(Paragraph(
        '以下以大扭蛋機(P-005)為例，展示新欄位如何填寫：',
        styles['CNBody']))

    example_data = [
        ['欄位', '填寫內容'],
        ['prop_id', 'P-005'],
        ['名稱', '大扭蛋機'],
        ['安裝方式', '落地'],
        ['需靠牆', '不需要'],
        ['前方淨空距離_cm', '100'],
        ['引流等級', '中'],
        ['消費類型', '高週轉'],
        ['組合搭配', 'P-006'],
        ['品牌展示規則', '混合可'],
        ['可疊放', '否'],
        ['需電類型', '110V'],
        ['搬運限制', '需工具拆裝'],
        ['IP審核狀態', '已過審'],
        ['使用次數剩餘', '15'],
        ['背面可展示', '否'],
        ['最低天花高度_cm', '250'],
        ['重量_kg', '120'],
    ]

    t = Table(example_data, colWidths=[5 * cm, 12 * cm])
    t.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), FONT),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2E7D32')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#DDD')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1),
         [colors.white, colors.HexColor('#E8F5E9')]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(t)

    story.append(Spacer(1, 1 * cm))
    story.append(Paragraph('四、注意事項', styles['CNH2']))

    notes = [
        '1. 標示「必填」的欄位對自動排版品質影響最大，請優先填寫。',
        '2. 「組合搭配」欄位請填寫對應的 prop_id（可多個，用逗號分隔）。',
        '3. 「IP審核狀態」直接影響道具是否能上架，請確實更新。',
        '4. 所有尺寸單位為公分(cm)，重量為公斤(kg)。',
        '5. 如有新購入道具，請同步更新庫存狀態和數量。',
        '6. 填寫完成後請回傳 CSV 檔案，我們會匯入佈局系統。',
    ]
    for n in notes:
        story.append(Paragraph(n, styles['CNBody']))

    doc.build(story)
    print('PDF 已生成：output/道具屬性擴充說明書.pdf')


if __name__ == '__main__':
    build_pdf()
