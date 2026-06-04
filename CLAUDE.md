# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

IAM 開店 (openstore) — a pop-up store layout planning system combining design assets, a layout engine, and a web application. The repo contains print-ready design files, a Python-based layout engine with historical case data, and a React+FastAPI web app for interactive layout generation.

Primary file types: Adobe Illustrator (`.ai`), PDF, PNG/JPG images, PSD, CAD files (`.dwg`, `.dxf`), Python, TypeScript.

## Repository Structure

```
01-機台/             Machine graphics and display assets (扭蛋機, 拍貼機, DIY手機殼機)
02-POP/              Point-of-purchase signage, organized by brand (miffy, moomin, snoopy, sanrio, BB, etc.)

快閃店/              Historical pop-up store events — floor plans, photos, design assets
  202501-新光南西-moomin 80 & miffy/         Nanxi Moomin+Miffy
  202503 南港LaLaport/                       LaLaport Nangang Miffy
  202503-高雄漢神巨蛋-iam/                   Hanshin Arena
  202506-松菸文創園區-moomin 80/             Songshan Moomin 80 (approved)
  202506松菸moomin80/                        Songshan full design (AI, CAD, electrical)
  202507-新竹巨城-我適綜合/                  Hsinchu BigCity
  202508-高雄夢時代8F-moomin 80 & miffy 70/  Dream Mall 8F
  202508夢時代miffyj 70+moomin80/           Dream Mall full design (AI, refs)
  202509巨城-miffy 70週年/                   BigCity Miffy 70th
  202512駁二 MM+MF+BB/                      Pier-2 3-brand (full package)
  202604新光三越南西(MM MF BB)/              2026 Nanxi 3-brand
  *.jpg / *.pdf / *.png                      Standalone floor plan snapshots

engine/              Layout engine (Python)
  layout_engine.py   Core algorithm (grid/serpentine/loop, row-based placement)
  placement_rules.py Prop placement rules by function tag
  fire_safety_rules.py  Fire safety regulation checker
  venues/            Venue JSON definitions
  cases/             Historical case JSON for RAG retrieval
    _template.json   Case template (mode: pop_up/long_term)

backend/             FastAPI backend (routers, models, seed_db)
frontend/            React + TypeScript frontend (LayoutCanvas, ProjectList, Export)

道具清單-5大維度.csv  Master props inventory (used by engine)
展場道具清單.pdf      Exhibition props checklist (visual reference)
```

## Asset Conventions

- **輸出/** subdirectories contain finalized, print-ready files (curves-outlined `.ai` or PDF)
- **02-平配圖/** subdirectories within event folders contain floor plans
- Folder naming: `{YYYYMM}-{venue}-{brands}` for event directories
- Brand assets siloed per IP holder for licensing separation
- CAD files (`.dwg`, `.dxf`) for machine enclosure cuts and venue measurements

## Key Design Rules (from operations team)

- **儲藏室 is MUST** — every pop-up needs ~1.4m deep storage along wall
- **拍貼機靠牆** — photo sticker machines must be against walls
- **品牌不混放** — each shelf holds single brand only
- **走道寬度 130-170cm** — legal minimum 120cm
- **道具可替換** — 壁櫃 ↔ 木層架 interchangeable; checkout 1-3 tables flexible
- **百貨走道不放東西** — mall public walkways strictly off-limits

## Key Files

- `展場道具清單.pdf` — Exhibition props checklist (14 pages, all categories)
- `道具清單-5大維度.csv` — Master props data used by layout engine
- `engine/cases/_template.json` — Template for historical case files
- `02-POP/日貨 POP.ai` — Master Japanese merchandise POP source file
