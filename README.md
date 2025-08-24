# Collage Maker (Local-Only Flask App)

Modern local web app to compose customizable image collages entirely on your machine (no external uploads or storage).

## Current Feature Set

### Layouts
- Grid (auto columns or manual `Grid Columns`)
- Horizontal strip
- Vertical strip
- Masonry (variable height columns)
- Justified rows (target row height + tolerance)

### Image Handling
- Unlimited (practical) multi-upload (PNG / JPEG / WebP)
- Drag & drop reorder (order persisted to server via hidden field)
- Per-image transforms (rotate 90/180/270, square crop, clear)
- Deterministic shuffle option (randomizes placement)
- Optional early source downsizing (`Source Max Side`) before layout to reduce memory & upload size

### Output Sizing & Fitting
- `Max Width` (legacy scale bound)
- Explicit `Final Width` / `Final Height`
- Fill modes:
	- Auto (if both dims given → cover, else contain)
	- Contain (fit inside, optional pad to exact size)
	- Cover (fill & center crop — no empty space)
	- Stretch-Grid (force size by stretching when layout is grid)
- Optional `Pad to Exact` (only with contain)

### Styling & Effects
- Background color or transparent (PNG/WebP)
- Padding between cells
- Borders (size & color)
- Corner radius (per cell)
- Outer margin
- Gradient overlay (start/end color + vertical/horizontal)
- Drop shadow (radius & X/Y offset)
- Optional captions (grid layout, line-per-image order)

### Watermark
- Text, size, color, opacity, position (corners or center)
- Stroke outline (size + color) for readability

### Client-Side Optimization
- Optional client resize (max side + JPEG quality re-encode) before upload
- Auto-Fit mode iteratively reduces size & quality until under server upload cap
- Live status of total upload size & compression actions

### Preview & API
- Inline preview (AJAX `/api/preview`, returns base64 data URL)
- Download full collage via `/make`

### Diagnostics & Dev Endpoints
- `/health` simple JSON
- `/diag` JSON summary (templates/static/config)
- `/diag/page` HTML version
- `/_routes` enumerates Flask routes
- Timing header `X-Elapsed-ms` on all responses

### Theming / UI
- Light & dark themes (cookie toggled)
- Modern card layout, responsive grids, accessible focus states

### Formats & Quality
- Output: PNG (lossless), JPEG, WebP (quality adjustable)

## Tech Stack
- Python 3.11+/3.13: Flask, Pillow
- Vanilla JS (no bundler) for drag/reorder, preview, client compression
- CSS (hand-authored design system tokens)
- Pytest test suite (14 tests) covering layouts, formats, transforms, watermark, preview route

## Environment Config
`MAX_UPLOAD_MB` (default 25) — total multipart payload cap.

## Install
```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run
```bash
python app.py
```
App binds to port 5001 by default (port 5000 reserved on macOS by ControlCenter). Browse:
http://127.0.0.1:5001/

## Usage Tips
- Want exact dimensions with no blank space? Provide both Final Width & Height and set Fill Mode to Auto or Cover.
- Need exact canvas with padding? Use Contain + Pad to Exact.
- Large batch hitting upload limit: enable Client Compression (Auto Fit) AND/OR set Source Max Side.
- Preserve transparency: choose PNG or WebP + Transparent checkbox.

## Tests
```bash
pytest -q
```
All current tests must pass (expect 14 green). Add new ones for new layouts or processing behaviors.

## Potential Next Enhancements
- Crop anchor / focal point for cover mode
- Shared parameter parsing helper (reduce duplication in `app.py` routes)
- Progress bar for client compression + cancellation
- Gallery of previous outputs (local only, optional)
- Focal point UI per image

## Known Issues (to address next session)
- Download & Dark Toggle submit buttons reportedly not triggering (needs repro: verify network POST to /make, check for JS prevention or missing required inputs).

## Security / Production Notes
- Local-only design; no persistence. For production add: CSP/security headers, rate limiting, hardened file validation, and secret rotation.
- Replace `SECRET_KEY` if sessions (flash storage) need stronger guarantees.

## License
MIT (adjust if needed)

---
Maintainer Quick Start Checklist:
1. Activate venv & install deps.
2. Run `python app.py` (port 5001).
3. Open `/` and test an upload + inline preview.
4. Run test suite before changes (`pytest -q`).
5. Add tests for any new behavior (esp. sizing logic) before refactors.
