from flask import Flask, render_template, request, send_file, redirect, url_for, flash, jsonify, g
from werkzeug.utils import secure_filename
from werkzeug.exceptions import RequestEntityTooLarge
from io import BytesIO
from collage import build_collage, CollageError
import os
import uuid
import logging
import time
import threading
from collections import deque
from typing import Dict, Any

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, 'templates'),
    static_folder=os.path.join(BASE_DIR, 'static')
)
# Configurable upload cap via env var MAX_UPLOAD_MB (default 25)
_max_upload_mb = 25
try:
    _max_upload_mb = int(os.environ.get('MAX_UPLOAD_MB', '25'))
except Exception:
    _max_upload_mb = 25
app.config['MAX_CONTENT_LENGTH'] = _max_upload_mb * 1024 * 1024
app.config['SECRET_KEY'] = 'replace-this-in-production'

logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')

# Simple in-memory async job system for long-running collage builds
_jobs: Dict[str, Dict[str, Any]] = {}
_job_queue: deque[str] = deque()
_queue_lock = threading.Lock()

def _worker():
    from collage import build_collage
    while True:
        try:
            with _queue_lock:
                if not _job_queue:
                    pass
                else:
                    job_id = _job_queue.popleft()
            if not _job_queue and job_id is None:
                time.sleep(0.05)
                continue
        except Exception:
            time.sleep(0.1)
            continue
        job = _jobs.get(job_id)
        if not job or job.get('status') != 'queued':
            continue
        data = job['data']
        imgs = data['images']
        params = data['params']
        def cb(pct: float, msg: str):  # progress callback
            job['progress'] = pct
            job['message'] = msg
        job['status'] = 'running'
        try:
            out_bytes, mime = build_collage(imgs, progress_callback=cb, **params)
            job['result'] = out_bytes
            job['mime'] = mime
            job['status'] = 'done'
            job['progress'] = 1.0
            job['message'] = 'done'
        except Exception as e:  # noqa: BLE001
            job['status'] = 'error'
            job['error'] = str(e)
            job['message'] = 'error'

threading.Thread(target=_worker, daemon=True).start()


def allowed_file(filename: str) -> bool:
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route('/', methods=['GET'])
def index():
    if request.args.get('plain') == '1':
        return 'INDEX PLAIN OK'
    dark = request.cookies.get('dark', '0') == '1'
    # Provide current upload limit (MB) to template
    upload_limit_mb = int(app.config.get('MAX_CONTENT_LENGTH', 0) / (1024*1024)) or 0
    return render_template('index.html', dark=dark, upload_limit_mb=upload_limit_mb)

@app.route('/raw')
def raw():
    return '<!doctype html><title>Raw</title><h2>Raw Route OK</h2><p>If you see this, templates may be fine. If / is blank, check browser extensions.</p>'


@app.route('/make', methods=['GET', 'POST'])
def make():
    # Redirect accidental GET navigation to form
    if request.method == 'GET':
        return redirect(url_for('index'))
    files = request.files.getlist('images')
    layout = request.form.get('layout', 'grid')
    background = request.form.get('background', '#ffffff')
    if request.form.get('transparent') == 'on':
        background = '#00000000'
    max_width = request.form.get('max_width', type=int, default=1200)
    source_max_side = request.form.get('source_max_side', type=int)
    final_width = request.form.get('final_width', type=int)
    final_height = request.form.get('final_height', type=int)
    final_exact = request.form.get('final_exact') == 'on'
    final_fill_mode = request.form.get('final_fill_mode', 'contain')
    padding = request.form.get('padding', type=int, default=8)
    output_format = request.form.get('output_format', 'png')
    quality = request.form.get('quality', type=int, default=90)
    grid_cols = request.form.get('grid_cols', type=int)
    order_raw = request.form.get('order')
    order = None
    if order_raw:
        try:
            order = [int(x) for x in order_raw.split(',') if x.strip().isdigit()]
        except ValueError:
            flash('Invalid order parameter ignored.', 'warning')
    import json
    transforms = None
    transforms_raw = request.form.get('transforms')
    if transforms_raw:
        try:
            transforms = json.loads(transforms_raw)
        except json.JSONDecodeError:
            flash('Invalid transforms payload ignored.', 'warning')
    watermark_text = request.form.get('watermark_text') or None
    watermark_size = request.form.get('watermark_size', type=int, default=32)
    watermark_color = request.form.get('watermark_color', '#000000')
    watermark_opacity = request.form.get('watermark_opacity', type=int, default=40)
    watermark_position = request.form.get('watermark_position', 'bottom-right')
    border_size = request.form.get('border_size', type=int, default=0)
    border_color = request.form.get('border_color', '#000000')
    corner_radius = request.form.get('corner_radius', type=int, default=0)
    outer_margin = request.form.get('outer_margin', type=int, default=0)
    justified_row_height = request.form.get('justified_row_height', type=int, default=240)
    justified_tolerance = request.form.get('justified_tolerance', type=float, default=0.15)
    # New style / effect params (must be parsed before build_collage call)
    shuffle = request.form.get('shuffle') == 'on'
    gradient_start = request.form.get('gradient_start') or None
    gradient_end = request.form.get('gradient_end') or None
    gradient_direction = request.form.get('gradient_direction') or 'vertical'
    watermark_stroke_size = request.form.get('watermark_stroke_size', type=int, default=0)
    watermark_stroke_color = request.form.get('watermark_stroke_color', '#000000')
    captions_raw = request.form.get('captions', '')
    captions = [c.strip() for c in captions_raw.split('\n')] if captions_raw.strip() else None
    drop_shadow = request.form.get('drop_shadow') == 'on'
    drop_shadow_radius = request.form.get('drop_shadow_radius', type=int, default=12)
    drop_shadow_offset_x = request.form.get('drop_shadow_offset_x', type=int, default=8)
    drop_shadow_offset_y = request.form.get('drop_shadow_offset_y', type=int, default=8)
    # Circle layout params
    circle_start_angle = request.form.get('circle_start_angle', type=float, default=-90.0)
    circle_direction = request.form.get('circle_direction', 'cw')
    circle_mask = request.form.get('circle_mask') == 'on'
    circle_radius = request.form.get('circle_radius', type=int)
    circle_center_image = request.form.get('circle_center_image') == 'on'
    circle_center_index = request.form.get('circle_center_index', type=int, default=0)
    circle_center_scale = request.form.get('circle_center_scale', type=float, default=0.55)
    # Diagonal layout params
    diagonal_direction = request.form.get('diagonal_direction', 'down-right')
    diagonal_overlap = request.form.get('diagonal_overlap', type=int, default=0)
    # Hex params
    hex_cell_size = request.form.get('hex_cell_size', type=int, default=160)
    hex_gap = request.form.get('hex_gap', type=int, default=8)
    # Spiral params
    spiral_start_angle = request.form.get('spiral_start_angle', type=float, default=-90.0)
    spiral_direction = request.form.get('spiral_direction', 'cw')
    spiral_spacing = request.form.get('spiral_spacing', type=float, default=1.1)
    spiral_angle_step = request.form.get('spiral_angle_step', type=float, default=42.0)
    spiral_scale_decay = request.form.get('spiral_scale_decay', type=float, default=0.0)

    imgs: list[bytes] = []
    for f in files:
        if not f or not f.filename:
            continue
        if not allowed_file(f.filename):
            flash(f"Skipped unsupported file: {f.filename}", 'warning')
            continue
        filename = secure_filename(f.filename)
        try:
            data = f.read()
            if not data:
                flash(f"Empty file skipped: {filename}", 'warning')
            else:
                imgs.append(data)
        except Exception as e:  # noqa: BLE001
            logging.exception("Error reading file %s", filename)
            flash(f"Failed to read {filename}: {e}", 'error')
        finally:
            try:
                f.close()
            except Exception:
                pass

    if not imgs:
        flash('No valid images uploaded', 'error')
        return redirect(url_for('index'))
    try:
        output_bytes, mime = build_collage(
            imgs,
            layout=layout,
            background=background,
            max_width=max_width,
            padding=padding,
            output_format=output_format,
            quality=quality,
            grid_cols=grid_cols,
            order=order,
            watermark_text=watermark_text,
            watermark_size=watermark_size,
            watermark_color=watermark_color,
            watermark_opacity=watermark_opacity,
            watermark_position=watermark_position,
            transforms=transforms,
            border_size=border_size,
            border_color=border_color,
            corner_radius=corner_radius,
            outer_margin=outer_margin,
            justified_row_height=justified_row_height,
            justified_tolerance=justified_tolerance,
            shuffle=shuffle,
            gradient_start=gradient_start,
            gradient_end=gradient_end,
            gradient_direction=gradient_direction,
            watermark_stroke_size=watermark_stroke_size,
            watermark_stroke_color=watermark_stroke_color,
            captions=captions,
            drop_shadow=drop_shadow,
            drop_shadow_radius=drop_shadow_radius,
            drop_shadow_offset_x=drop_shadow_offset_x,
            drop_shadow_offset_y=drop_shadow_offset_y,
            final_width=final_width,
            final_height=final_height,
            final_exact=final_exact,
            source_max_side=source_max_side,
            final_fill_mode=final_fill_mode,
            circle_start_angle=circle_start_angle,
            circle_direction=circle_direction,
            circle_mask=circle_mask,
            circle_radius=circle_radius,
            circle_center_image=circle_center_image,
            circle_center_index=circle_center_index,
            circle_center_scale=circle_center_scale,
            diagonal_direction=diagonal_direction,
            diagonal_overlap=diagonal_overlap,
            hex_cell_size=hex_cell_size,
            hex_gap=hex_gap,
            spiral_start_angle=spiral_start_angle,
            spiral_direction=spiral_direction,
            spiral_spacing=spiral_spacing,
            spiral_angle_step=spiral_angle_step,
            spiral_scale_decay=spiral_scale_decay,
        )
    except CollageError as e:
        logging.warning("Collage error: %s", e)
        flash(str(e), 'error')
        return redirect(url_for('index'))

    resp = send_file(BytesIO(output_bytes), mimetype=mime, as_attachment=True, download_name=f'collage-{uuid.uuid4().hex}.png')
    if request.form.get('dark_toggle'):
        # toggle cookie
        current = request.cookies.get('dark', '0')
        new_val = '0' if current == '1' else '1'
        resp.set_cookie('dark', new_val, max_age=60*60*24*365)
    return resp


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(e):  # noqa: D401
    # Provide JSON response for API endpoints to avoid client JSON parse errors.
    if request.path.startswith('/api/'):
        return jsonify({'error': 'Upload too large (limit 25MB total).'}), 413
    flash('Upload too large (limit 25MB total).', 'error')
    return redirect(url_for('index'))


@app.route('/health')
def health():
    return {'status': 'ok'}


def _list_static_files():
    files = []
    root = app.static_folder
    for base, _dirs, fs in os.walk(root):
        for f in fs:
            rel = os.path.relpath(os.path.join(base, f), root)
            files.append(rel)
    return sorted(files)


@app.route('/diag')
def diag():
    try:
        templates = sorted([f for f in os.listdir(app.template_folder) if f.endswith('.html')])
    except Exception:
        templates = []
    data = {
        'template_folder': app.template_folder,
        'static_folder': app.static_folder,
        'templates': templates,
        'static_files': _list_static_files(),
        'cwd': os.getcwd(),
        'config': {
            'MAX_CONTENT_LENGTH': app.config.get('MAX_CONTENT_LENGTH'),
            'DEBUG': app.debug,
        }
    }
    return jsonify(data)


@app.route('/diag/page')
def diag_page():
    from markupsafe import escape
    files = _list_static_files()
    return (
        '<h2>Diagnostics</h2>'
        f'<p>Template folder: {escape(app.template_folder)}</p>'
        f'<p>Static folder: {escape(app.static_folder)}</p>'
        '<h3>Templates</h3><ul>' + ''.join(f'<li>{escape(t)}</li>' for t in os.listdir(app.template_folder)) + '</ul>'
        '<h3>Static Files</h3><ul>' + ''.join(f'<li>{escape(f)}</li>' for f in files) + '</ul>'
        '<p><a href="/">Home</a></p>'
    )


@app.before_request
def _t_start():  # noqa: D401
    g._t0 = time.perf_counter()


@app.after_request
def _t_end(resp):  # noqa: D401
    t0 = getattr(g, '_t0', None)
    if t0 is not None:
        resp.headers['X-Elapsed-ms'] = f"{(time.perf_counter()-t0)*1000:.2f}"
    return resp


@app.route('/_routes')
def _routes():
    data = []
    for rule in app.url_map.iter_rules():
        methods = sorted(m for m in rule.methods if m not in {'HEAD','OPTIONS'})
        data.append({'rule': str(rule), 'endpoint': rule.endpoint, 'methods': methods})
    return jsonify(data)


@app.route('/api/preview', methods=['POST'])
def api_preview():
    files = request.files.getlist('images')
    layout = request.form.get('layout', 'grid')
    background = request.form.get('background', '#ffffff')
    transparent = request.form.get('transparent') == 'on'
    if transparent:
        background = '#00000000'
    max_width = request.form.get('max_width', type=int, default=800)
    source_max_side = request.form.get('source_max_side', type=int)
    final_width = request.form.get('final_width', type=int)
    final_height = request.form.get('final_height', type=int)
    final_exact = request.form.get('final_exact') == 'on'
    final_fill_mode = request.form.get('final_fill_mode', 'contain')
    padding = request.form.get('padding', type=int, default=4)
    output_format = request.form.get('output_format', 'png')
    quality = request.form.get('quality', type=int, default=80)
    grid_cols = request.form.get('grid_cols', type=int)
    order_raw = request.form.get('order')
    order = None
    if order_raw:
        try:
            order = [int(x) for x in order_raw.split(',') if x.strip().isdigit()]
        except ValueError:
            order = None
    import json
    transforms_raw = request.form.get('transforms')
    transforms = None
    if transforms_raw:
        try:
            transforms = json.loads(transforms_raw)
        except json.JSONDecodeError:
            transforms = None
    watermark_text = request.form.get('watermark_text') or None
    watermark_size = request.form.get('watermark_size', type=int, default=24)
    watermark_color = request.form.get('watermark_color', '#000000')
    watermark_opacity = request.form.get('watermark_opacity', type=int, default=40)
    watermark_position = request.form.get('watermark_position', 'bottom-right')
    border_size = request.form.get('border_size', type=int, default=0)
    border_color = request.form.get('border_color', '#000000')
    corner_radius = request.form.get('corner_radius', type=int, default=0)
    outer_margin = request.form.get('outer_margin', type=int, default=0)
    justified_row_height = request.form.get('justified_row_height', type=int, default=240)
    justified_tolerance = request.form.get('justified_tolerance', type=float, default=0.15)
    # New style/effect params (must appear before build_collage call)
    shuffle = request.form.get('shuffle') == 'on'
    gradient_start = request.form.get('gradient_start') or None
    gradient_end = request.form.get('gradient_end') or None
    gradient_direction = request.form.get('gradient_direction') or 'vertical'
    watermark_stroke_size = request.form.get('watermark_stroke_size', type=int, default=0)
    watermark_stroke_color = request.form.get('watermark_stroke_color', '#000000')
    captions_raw = request.form.get('captions', '')
    captions = [c.strip() for c in captions_raw.split('\n')] if captions_raw.strip() else None
    drop_shadow = request.form.get('drop_shadow') == 'on'
    drop_shadow_radius = request.form.get('drop_shadow_radius', type=int, default=12)
    drop_shadow_offset_x = request.form.get('drop_shadow_offset_x', type=int, default=8)
    drop_shadow_offset_y = request.form.get('drop_shadow_offset_y', type=int, default=8)
    circle_start_angle = request.form.get('circle_start_angle', type=float, default=-90.0)
    circle_direction = request.form.get('circle_direction', 'cw')
    circle_mask = request.form.get('circle_mask') == 'on'
    circle_radius = request.form.get('circle_radius', type=int)
    circle_center_image = request.form.get('circle_center_image') == 'on'
    circle_center_index = request.form.get('circle_center_index', type=int, default=0)
    circle_center_scale = request.form.get('circle_center_scale', type=float, default=0.55)
    diagonal_direction = request.form.get('diagonal_direction', 'down-right')
    diagonal_overlap = request.form.get('diagonal_overlap', type=int, default=0)
    hex_cell_size = request.form.get('hex_cell_size', type=int, default=160)
    hex_gap = request.form.get('hex_gap', type=int, default=8)
    spiral_start_angle = request.form.get('spiral_start_angle', type=float, default=-90.0)
    spiral_direction = request.form.get('spiral_direction', 'cw')
    spiral_spacing = request.form.get('spiral_spacing', type=float, default=1.1)
    spiral_angle_step = request.form.get('spiral_angle_step', type=float, default=42.0)
    spiral_scale_decay = request.form.get('spiral_scale_decay', type=float, default=0.0)
    imgs = []
    for f in files:
        if f and f.filename and allowed_file(f.filename):
            imgs.append(f.read())
    if not imgs:
        return jsonify({'error': 'no images'}), 400
    # Limit images for preview to avoid extremely large base64 data URLs / memory pressure
    PREVIEW_LIMIT = 80
    truncated = False
    if len(imgs) > PREVIEW_LIMIT:
        # Sample evenly across the list to give representative preview
        import math as _math
        step = len(imgs)/PREVIEW_LIMIT
        sampled = []
        for i in range(PREVIEW_LIMIT):
            sampled.append(imgs[int(_math.floor(i*step))])
        imgs = sampled
        truncated = True
    try:
        out_bytes, mime = build_collage(
            imgs, layout=layout, background=background, max_width=max_width, padding=padding,
            output_format=output_format, quality=quality, grid_cols=grid_cols, order=order,
            watermark_text=watermark_text, watermark_size=watermark_size, watermark_color=watermark_color,
            watermark_opacity=watermark_opacity, watermark_position=watermark_position,
            transforms=transforms,
            border_size=border_size,
            border_color=border_color,
            corner_radius=corner_radius,
            outer_margin=outer_margin,
            justified_row_height=justified_row_height,
            justified_tolerance=justified_tolerance,
            shuffle=shuffle,
            gradient_start=gradient_start,
            gradient_end=gradient_end,
            gradient_direction=gradient_direction,
            watermark_stroke_size=watermark_stroke_size,
            watermark_stroke_color=watermark_stroke_color,
            captions=captions,
            drop_shadow=drop_shadow,
            drop_shadow_radius=drop_shadow_radius,
            drop_shadow_offset_x=drop_shadow_offset_x,
            drop_shadow_offset_y=drop_shadow_offset_y,
            final_width=final_width,
            final_height=final_height,
            final_exact=final_exact,
            source_max_side=source_max_side,
            final_fill_mode=final_fill_mode,
            circle_start_angle=circle_start_angle,
            circle_direction=circle_direction,
            circle_mask=circle_mask,
            circle_radius=circle_radius,
            circle_center_image=circle_center_image,
            circle_center_index=circle_center_index,
            circle_center_scale=circle_center_scale,
            diagonal_direction=diagonal_direction,
            diagonal_overlap=diagonal_overlap,
            hex_cell_size=hex_cell_size,
            hex_gap=hex_gap,
            spiral_start_angle=spiral_start_angle,
            spiral_direction=spiral_direction,
            spiral_spacing=spiral_spacing,
            spiral_angle_step=spiral_angle_step,
            spiral_scale_decay=spiral_scale_decay,
        )
    except CollageError as e:
        return jsonify({'error': str(e)}), 400
    import base64
    b64 = base64.b64encode(out_bytes).decode('ascii')
    return jsonify({'image': f'data:{mime};base64,{b64}', 'truncated': truncated})


@app.route('/toggle-dark', methods=['POST'])
def toggle_dark():
    current = request.cookies.get('dark', '0')
    new_val = '0' if current == '1' else '1'
    resp = jsonify({'dark': new_val == '1'})
    # 1 year
    resp.set_cookie('dark', new_val, max_age=60*60*24*365)
    return resp


def _extract_common_params(req):
    # Shared param extraction (subset) for async start
    background = req.form.get('background', '#ffffff')
    if req.form.get('transparent') == 'on':
        background = '#00000000'
    p = {
        'layout': req.form.get('layout', 'grid'),
        'background': background,
        'max_width': req.form.get('max_width', type=int, default=1200),
        'padding': req.form.get('padding', type=int, default=8),
        'output_format': req.form.get('output_format', 'png'),
        'quality': req.form.get('quality', type=int, default=90),
        'grid_cols': req.form.get('grid_cols', type=int),
        'watermark_text': req.form.get('watermark_text') or None,
        'watermark_size': req.form.get('watermark_size', type=int, default=32),
        'watermark_color': req.form.get('watermark_color', '#000000'),
        'watermark_opacity': req.form.get('watermark_opacity', type=int, default=40),
        'watermark_position': req.form.get('watermark_position', 'bottom-right'),
        'border_size': req.form.get('border_size', type=int, default=0),
        'border_color': req.form.get('border_color', '#000000'),
        'corner_radius': req.form.get('corner_radius', type=int, default=0),
        'outer_margin': req.form.get('outer_margin', type=int, default=0),
        'justified_row_height': req.form.get('justified_row_height', type=int, default=240),
        'justified_tolerance': req.form.get('justified_tolerance', type=float, default=0.15),
        'shuffle': req.form.get('shuffle') == 'on',
        'gradient_start': req.form.get('gradient_start') or None,
        'gradient_end': req.form.get('gradient_end') or None,
        'gradient_direction': req.form.get('gradient_direction') or 'vertical',
        'watermark_stroke_size': req.form.get('watermark_stroke_size', type=int, default=0),
        'watermark_stroke_color': req.form.get('watermark_stroke_color', '#000000'),
        'drop_shadow': req.form.get('drop_shadow') == 'on',
        'drop_shadow_radius': req.form.get('drop_shadow_radius', type=int, default=12),
        'drop_shadow_offset_x': req.form.get('drop_shadow_offset_x', type=int, default=8),
        'drop_shadow_offset_y': req.form.get('drop_shadow_offset_y', type=int, default=8),
        'final_width': req.form.get('final_width', type=int),
        'final_height': req.form.get('final_height', type=int),
        'final_exact': req.form.get('final_exact') == 'on',
        'source_max_side': req.form.get('source_max_side', type=int),
        'final_fill_mode': req.form.get('final_fill_mode', 'contain'),
        'circle_start_angle': req.form.get('circle_start_angle', type=float, default=-90.0),
        'circle_direction': req.form.get('circle_direction', 'cw'),
        'circle_mask': req.form.get('circle_mask') == 'on',
        'circle_radius': req.form.get('circle_radius', type=int),
        'circle_center_image': req.form.get('circle_center_image') == 'on',
        'circle_center_index': req.form.get('circle_center_index', type=int, default=0),
        'circle_center_scale': req.form.get('circle_center_scale', type=float, default=0.55),
        'diagonal_direction': req.form.get('diagonal_direction', 'down-right'),
        'diagonal_overlap': req.form.get('diagonal_overlap', type=int, default=0),
        'hex_cell_size': req.form.get('hex_cell_size', type=int, default=160),
        'hex_gap': req.form.get('hex_gap', type=int, default=8),
        'spiral_start_angle': req.form.get('spiral_start_angle', type=float, default=-90.0),
        'spiral_direction': req.form.get('spiral_direction', 'cw'),
        'spiral_spacing': req.form.get('spiral_spacing', type=float, default=1.1),
        'spiral_angle_step': req.form.get('spiral_angle_step', type=float, default=42.0),
        'spiral_scale_decay': req.form.get('spiral_scale_decay', type=float, default=0.0),
    }
    # order & transforms & captions
    order_raw = req.form.get('order')
    if order_raw:
        try:
            p['order'] = [int(x) for x in order_raw.split(',') if x.strip().isdigit()]
        except Exception:
            pass
    import json
    transforms_raw = req.form.get('transforms')
    if transforms_raw:
        try:
            p['transforms'] = json.loads(transforms_raw)
        except Exception:
            pass
    captions_raw = req.form.get('captions','')
    if captions_raw.strip():
        p['captions'] = [c.strip() for c in captions_raw.split('\n')]
    return p


@app.route('/api/start', methods=['POST'])
def api_start():
    files = request.files.getlist('images')
    imgs = []
    for f in files:
        if f and f.filename and allowed_file(f.filename):
            imgs.append(f.read())
    if not imgs:
        return jsonify({'error': 'no images'}), 400
    params = _extract_common_params(request)
    job_id = uuid.uuid4().hex
    _jobs[job_id] = {'status': 'queued', 'progress': 0.0, 'message': 'queued', 'data': {'images': imgs, 'params': params}}
    with _queue_lock:
        _job_queue.append(job_id)
    return jsonify({'job_id': job_id})


@app.route('/api/progress/<job_id>')
def api_progress(job_id):
    job = _jobs.get(job_id)
    if not job:
        return jsonify({'error': 'not found'}), 404
    resp = {
        'status': job.get('status'),
        'progress': round(job.get('progress', 0.0), 4),
        'message': job.get('message'),
    }
    if job.get('status') == 'done':
        import base64
        mime = job.get('mime','image/png')
        b64 = base64.b64encode(job.get('result', b'' )).decode('ascii')
        resp['image'] = f'data:{mime};base64,{b64}'
    if job.get('status') == 'error':
        resp['error'] = job.get('error')
    return jsonify(resp)


if __name__ == '__main__':
    # Prefer env PORT else fall back to 5001 (5000 occupied by system ControlCenter)
    default_port = 5001
    try:
        env_port = int(os.environ.get('PORT', default_port))
    except Exception:
        env_port = default_port
    logging.info('Starting server on http://127.0.0.1:%s', env_port)
    app.run(host='127.0.0.1', port=env_port, debug=True)
