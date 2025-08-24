# Collage Maker (Local-Only Flask App)

Modern local web app to compose high‑quality, fully customizable image collages entirely on your machine (no external uploads or storage).

## Current Feature Set (Updated)

### Layouts
Core + advanced algorithms:
- Grid (auto square-ish by count or manual `Grid Columns`)
- Horizontal strip
- Vertical strip
- Masonry (waterfall variable height columns)
- Justified rows (target row height + tolerance balancing)
- Circle (ring layout; optional center image, start angle, CW/CCW, optional circular masking, custom radius)
- Diagonal (down-right / down-left with adjustable overlap for cascading effect)
- Hex (honeycomb / pointy-top hex tiling with gap + masking)
- Spiral (parametric golden-spiral-ish placement with angle step, spacing growth, scale decay)

### Per-Layout Key Params
Circle:
- `circle_start_angle` (deg, default -90 top) | `circle_direction` cw|ccw
- `circle_center_image` toggle + index + scale fraction
- `circle_mask` to crop items to circles | `circle_radius` explicit override
Diagonal:
- `diagonal_direction` down-right|down-left | `diagonal_overlap` px overlap
Hex:
- `hex_cell_size` approximate width | `hex_gap` spacing
Spiral:
- `spiral_start_angle`, `spiral_direction` cw|ccw
- `spiral_spacing` radial growth multiplier
- `spiral_angle_step` degrees between placements
- `spiral_scale_decay` 0..0.9 shrinking each successive image

### Image Handling
- Unlimited (practical) multi-upload (PNG / JPEG / WebP)
- Drag & drop reorder (persisted via hidden order field)
- Per-image transforms (rotate 90/180/270, square crop, clear/reset)
- Deterministic shuffle option (seeded by count)
- Optional early source downsizing (`Source Max Side`) to reduce memory/work

### Output Sizing & Fitting
- Legacy `Max Width` (pre-scale bound)
- Explicit `Final Width` / `Final Height`
- Fill modes:
	- Auto (if both dims → cover; otherwise contain)
	- Contain (fit fully inside; optional pad to exact if `Pad to Exact` checked / `final_exact=True`)
	- Cover (fill target box, center crop, no letterbox)
	- Stretch-Grid (only when layout=grid; forcibly stretches result to requested dims)
- `final_fill_mode` parameter governs final scaling; `final_exact` only applies to contain.

### Styling & Effects
- Background color or full transparency (PNG/WebP)
- Cell padding, borders (size & color), rounded corners
- Outer margin (canvas whitespace)
- Gradient overlay (start / end color, vertical or horizontal)
- Drop shadow (radius + XY offsets) applied to composite
- Optional per-image captions (line-per-image; currently grid-oriented)

### Watermark
- Text, font size, fill color, opacity, position (corners or center)
- Stroke outline (size + stroke color) for contrast

### Client-Side Optimization
- Optional client resize (max side + JPEG re-encode quality)
- Auto-Fit iterative mode to meet upload cap
- Live aggregate size display & compression logs

### Preview & Large Batch Safeguards
- Instant preview via `/api/preview` (returns base64 data URL JSON)
- Preview auto-samples if > 80 images (evenly distributed) to keep payload small (`truncated:true` in JSON)
- Client warns/asks confirmation at very large counts (125+), and caps preview thumbs to avoid memory spikes

### Async Generation & Progress
- Start long-running job: `POST /api/start` (multipart form identical to preview/make). Returns `{ job_id }`.
- Poll progress: `GET /api/progress/<job_id>` returns `{status, progress, message, image?}` where `image` appears when `status=done`.
- Status values: queued → running → done | error
- Progress is a float 0..1 with textual phase messages (loading, downscaled, ordering, rendering, etc.)
- Async path avoids blocking UI on large image sets or complex layouts (spiral / hex with many items).

### Direct Download
- Traditional synchronous form submit to `/make` still supported (immediate binary response)
- Async mode supplies base64; user JS converts to download link

### Theming / UI
- Light & dark themes (cookie toggled via `/toggle-dark` fetch)
- Responsive layout & accessible focus styles

### Formats & Quality
- Output: PNG (lossless), JPEG, WebP (`quality` range with clamping safeguards)

### Diagnostics / Dev Endpoints
- `/health` basic JSON health
- `/diag` JSON summary; `/diag/page` HTML variant
- `/_routes` enumerates Flask routes
- All responses carry `X-Elapsed-ms` timing header

## Tech Stack
- Python 3.11+/3.13: Flask + Pillow
- Vanilla JS (no build step) for drag/reorder, preview, async polling, client compression
- Pure CSS design tokens & layout
- Pytest suite (20+ tests) covering: every layout (grid, masonry, justified, circle, diagonal, hex, spiral), output formats, transforms, watermark, sizing/fill modes, preview & route behavior

## Environment Config
`MAX_UPLOAD_MB` (default 25) — total multipart payload cap (enforced by Flask `MAX_CONTENT_LENGTH`).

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
App binds to port 5001 by default (port 5000 reserved by macOS ControlCenter). Visit:
http://127.0.0.1:5001/

## Quick Usage Tips
- Want exact dimensions w/out letterbox: set both Final Width & Height → Fill Mode Auto (→ Cover) or explicit Cover.
- Need exact canvas while preserving aspect: Contain + Pad to Exact.
- Avoid upscaling sources: supply a sensible `Source Max Side` (e.g. 1600) so huge originals are downscaled early.
- Many images slow preview? Use async generation or raise spiral angle step to spread out faster.
- Preserve transparency: PNG or WebP + Transparent background.

## API Overview
Synchronous build (binary response): `POST /make`
Preview (sampled / base64 JSON): `POST /api/preview`
Async start: `POST /api/start` → `{job_id}`
Async progress / result: `GET /api/progress/<job_id>`
Toggle dark mode cookie: `POST /toggle-dark`

Example async (curl):
```bash
# Start
curl -F "images=@one.png" -F "images=@two.jpg" -F layout=spiral http://127.0.0.1:5001/api/start
# Progress
curl http://127.0.0.1:5001/api/progress/<job_id>
```

`image` field (when done) is a `data:<mime>;base64,...` string; decode if you need raw bytes.

## Tests
```bash
pytest -q
```
All tests should pass (20+). Add new tests for any new layout behaviors, scaling modes, or visual transforms before refactoring core logic.

## Potential Next Enhancements
- Job cancellation & expiration cleanup for async queue
- README parameter reference table (auto-generated) / screenshot gallery
- Optional no-upscale guard for final sizing
- Focal point / smart crop for cover mode
- Cancel / pause for client compression and upload
- GitHub Actions CI workflow (pytest on push) & code coverage badge
- Export to PSD / layered file (experimental)

## Security / Production Notes
- Designed for local/offline use (no persistence). For production consider: CSP & security headers, rate limiting, MIME sniff prevention, strict file type validation, per-user storage isolation.
- Replace `SECRET_KEY` for any real session usage.

## License
MIT (adjust as desired)

---
### Maintainer Quick Start Checklist
1. Activate venv & install deps.
2. Run `python app.py` (port 5001).
3. Open `/` and test an upload + preview + async generate.
4. Run tests (`pytest -q`) before committing.
5. Add tests for new behavior (especially resizing / layout math) before refactors.
6. Update README + changelog when adding layouts or parameters.

Happy collaging!
