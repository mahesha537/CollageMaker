from __future__ import annotations
from typing import List, Tuple, Optional, Callable
from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageFilter
import io
import math

SUPPORTED_LAYOUTS = {"grid", "horizontal", "vertical", "masonry", "justified", "circle", "diagonal", "hex", "spiral"}

class CollageError(Exception):
    pass

def load_image_bytes(data: bytes) -> Image.Image:
    try:
        return Image.open(io.BytesIO(data)).convert('RGBA')
    except Exception as e:  # noqa: BLE001
        raise CollageError(f"Failed to load image: {e}") from e

def compute_grid_dims(n: int) -> Tuple[int, int]:
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    return rows, cols

def build_collage(
    images_bytes: List[bytes],
    layout: str = 'grid',
    background: str = '#ffffff',
    max_width: int = 1200,
    padding: int = 8,
    output_format: str = 'png',
    quality: int = 90,
    grid_cols: Optional[int] = None,
    order: Optional[List[int]] = None,
    watermark_text: str | None = None,
    watermark_size: int = 32,
    watermark_color: str = '#000000',
    watermark_opacity: int = 40,
    watermark_position: str = 'bottom-right',
    transforms: Optional[List[dict]] = None,
    # Style options
    border_size: int = 0,
    border_color: str = '#000000',
    corner_radius: int = 0,
    outer_margin: int = 0,
    # Justified layout options
    justified_row_height: int = 240,
    justified_tolerance: float = 0.15,
    shuffle: bool = False,
    gradient_start: str | None = None,
    gradient_end: str | None = None,
    gradient_direction: str = 'vertical',  # vertical|horizontal
    watermark_stroke_size: int = 0,
    watermark_stroke_color: str = '#000000',
    captions: Optional[List[str]] = None,
    drop_shadow: bool = False,
    drop_shadow_radius: int = 12,
    drop_shadow_offset_x: int = 8,
    drop_shadow_offset_y: int = 8,
    # Final output sizing (optional). If provided, collage will be scaled to fit within these bounds.
    final_width: Optional[int] = None,
    final_height: Optional[int] = None,
    final_exact: bool = False,  # if True and both width/height given, pad to exact size (contain)
    # Optional source image max side to reduce memory/size before processing
    source_max_side: Optional[int] = None,
    final_fill_mode: str = 'contain',  # contain|cover|stretch-grid|auto (auto chooses cover if both dims)
    # Circle layout options
    circle_start_angle: float = -90.0,  # degrees, 0 = +X axis (to right)
    circle_direction: str = 'cw',  # cw | ccw
    circle_mask: bool = True,
    circle_radius: Optional[int] = None,  # optional explicit radius (center to center)
    circle_center_image: bool = False,
    circle_center_index: int = 0,
    circle_center_scale: float = 0.55,  # fraction of diameter for center image
    # Diagonal layout options
    diagonal_direction: str = 'down-right',  # down-right | down-left
    diagonal_overlap: int = 0,  # px overlap between successive items
    # Hex layout options
    hex_cell_size: int = 160,  # approximate width of each hex cell
    hex_gap: int = 8,
    # Spiral layout options
    spiral_start_angle: float = -90.0,
    spiral_direction: str = 'cw',  # cw|ccw
    spiral_spacing: float = 1.1,  # radial growth multiplier per image (>=0.2)
    spiral_angle_step: float = 42.0,  # degrees between images
    spiral_scale_decay: float = 0.0,  # 0..0.9 reduce image size progressively
    # Internal / async support
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Tuple[bytes, str]:
    if layout not in SUPPORTED_LAYOUTS:
        raise CollageError(f"Unsupported layout '{layout}'. Choose from {', '.join(SUPPORTED_LAYOUTS)}")
    if not images_bytes:
        raise CollageError("No images provided")
    if max_width <= 0:
        raise CollageError("max_width must be positive")

    total_steps = max(5, len(images_bytes) + 8)
    cur_step = 0
    def _progress(msg: str):
        nonlocal cur_step
        cur_step += 1
        if progress_callback:
            try:
                progress_callback(min(cur_step/total_steps, 0.99), msg)
            except Exception:  # noqa: BLE001
                pass

    _progress('loading')
    images = []
    for b in images_bytes:
        images.append(load_image_bytes(b))
        _progress('image loaded')
    # Downscale sources early if requested
    if source_max_side and source_max_side > 0:
        source_max_side = max(32, min(10000, source_max_side))
        for i, img in enumerate(images):
            if img.width > source_max_side or img.height > source_max_side:
                try:
                    try:
                        resample = getattr(Image, 'Resampling', Image).LANCZOS
                    except Exception:  # noqa: BLE001
                        resample = Image.LANCZOS  # type: ignore[attr-defined]
                    img.thumbnail((source_max_side, source_max_side), resample)
                    images[i] = img
                except Exception:
                    pass
        _progress('downscaled sources')

    if shuffle:
        import random
        seed = len(images)  # deterministic-ish based on count
        random.seed(seed)
        random.shuffle(images)

    # Apply per-image transforms by original index before reordering
    if transforms:
        for t in transforms:
            try:
                idx = t.get('index')
                if idx is None or not (0 <= idx < len(images)):
                    continue
                img = images[idx]
                # Rotation (allowed 90,180,270)
                rot = t.get('rotate')
                if rot in (90, 180, 270):
                    img = img.rotate(-rot, expand=True)
                # Square crop
                if t.get('crop') == 'square':
                    w, h = img.size
                    side = min(w, h)
                    left = (w - side) // 2
                    top = (h - side) // 2
                    img = img.crop((left, top, left + side, top + side))
                images[idx] = img
            except Exception:  # noqa: BLE001
                continue

    # Reorder if explicit order indices provided
    if order:
        try:
            images = [images[i] for i in order if 0 <= i < len(images)]
        except Exception as e:  # noqa: BLE001
            raise CollageError(f"Invalid order indices: {e}") from e
    _progress('ordering applied')

    # Parse background
    try:
        bg_rgba = ImageColor.getcolor(background, 'RGBA')
    except ValueError:
        raise CollageError("Invalid background color")

    # Clamp style params
    border_size = max(0, min(200, border_size))
    corner_radius = max(0, min(500, corner_radius))
    outer_margin = max(0, min(200, outer_margin))
    justified_row_height = max(40, min(800, justified_row_height))
    justified_tolerance = max(0.01, min(0.6, justified_tolerance))

    # Helper to decorate an image with border & rounding
    def style_image(im: Image.Image) -> Image.Image:
        if corner_radius <= 0 and border_size <= 0:
            return im
        w, h = im.size
        base = Image.new('RGBA', (w + border_size*2, h + border_size*2), (0,0,0,0))
        # Rounded mask
        mask = Image.new('L', (w + border_size*2, h + border_size*2), 0)
        draw = ImageDraw.Draw(mask)
        r = corner_radius
        if r > 0:
            # Ensure radius not exceed half side
            r = min(r, (min(w, h) + border_size*2)//2)
            draw.rounded_rectangle((0,0,w+border_size*2,h+border_size*2), radius=r, fill=255)
        else:
            draw.rectangle((0,0,w+border_size*2,h+border_size*2), fill=255)
        # Border layer
        if border_size > 0:
            try:
                bc = ImageColor.getcolor(border_color, 'RGBA')
            except Exception:  # noqa: BLE001
                bc = (0,0,0,255)
            border_layer = Image.new('RGBA', (w + border_size*2, h + border_size*2), bc)
        else:
            border_layer = Image.new('RGBA', (w + border_size*2, h + border_size*2), (0,0,0,0))
        border_layer.paste(im, (border_size, border_size), im)
        border_layer.putalpha(mask)
        return border_layer

    # Determine target sizes / layouts
    placements = []  # (img,index,x,y) after all resizing/styling; index refers to order before reorder/shuffle
    if layout == 'horizontal':
        # scale each to fit max_width / n? keep height = min height? We'll scale by height to not exceed max_width combined
        target_h = min(img.height for img in images)
        resized = []
        total_w = padding * (len(images) - 1)
        for img in images:
            ratio = target_h / img.height
            w = int(img.width * ratio)
            resized.append(img.resize((w, target_h)))
            total_w += w
        scale = min(1.0, max_width / total_w)
        if scale < 1.0:
            resized = [im.resize((int(im.width * scale), int(im.height * scale))) for im in resized]
        height = resized[0].height
        width = sum(im.width for im in resized) + padding * (len(resized) - 1)
        canvas = Image.new('RGBA', (width, height), bg_rgba)
        x = 0
        for i, im in enumerate(resized):
            placements.append((im, i, x, 0))
            canvas.paste(im, (x, 0), im)
            x += im.width + padding

    elif layout == 'vertical':
        target_w = min(img.width for img in images)
        resized = []
        total_h = padding * (len(images) - 1)
        for img in images:
            ratio = target_w / img.width
            h = int(img.height * ratio)
            resized.append(img.resize((target_w, h)))
            total_h += h
        scale = min(1.0, max_width / target_w)
        if scale < 1.0:
            new_w = int(target_w * scale)
            resized = [im.resize((new_w, int(im.height * scale))) for im in resized]
            target_w = new_w
        width = target_w
        height = sum(im.height for im in resized) + padding * (len(resized) - 1)
        canvas = Image.new('RGBA', (width, height), bg_rgba)
        y = 0
        for i, im in enumerate(resized):
            placements.append((im, i, 0, y))
            canvas.paste(im, (0, y), im)
            y += im.height + padding

    elif layout == 'masonry':
        # Waterfall / masonry: choose column count; allow grid_cols override
        n = len(images)
        if grid_cols and grid_cols > 0:
            cols = min(grid_cols, n)
        else:
            if n <= 3:
                cols = 2 if n > 1 else 1
            elif n <= 8:
                cols = 3
            else:
                cols = 4
        col_padding_total = padding * (cols - 1)
        column_width = int((max_width - col_padding_total) / cols)
        resized = []
        for img in images:
            ratio = column_width / img.width
            new_h = int(img.height * ratio)
            resized.append(img.resize((column_width, new_h)))
        # Track cumulative column heights
        col_heights = [0] * cols
        placements = []  # (image, x, y)
        for im in resized:
            # choose column with min height
            c = min(range(cols), key=lambda i: col_heights[i])
            x = c * (column_width + padding)
            y = col_heights[c]
            placements.append((im, x, y))
            col_heights[c] += im.height + padding
        width = cols * column_width + col_padding_total
        height = max(col_heights) - padding if placements else 0
        canvas = Image.new('RGBA', (width, height), bg_rgba)
        for idx_place, (im, x, y) in enumerate(placements):
            placements[idx_place] = (im, idx_place, x, y)
            canvas.paste(im, (x, y), im)

    elif layout == 'justified':
        # Build rows whose combined width after scaling ~ max_width
        # Strategy: scale images to target row height; accumulate until width within tolerance then distribute rounding
        target_h = justified_row_height
        rows: list[list[Image.Image]] = []
        current: list[Image.Image] = []
        aspect_sum = 0.0
        for im in images:
            aspect = im.width / im.height
            current.append(im)
            aspect_sum += aspect
            est_width = aspect_sum * target_h + padding * (len(current)-1)
            if est_width > max_width * (1 - justified_tolerance):
                rows.append(current)
                current = []
                aspect_sum = 0.0
        if current:
            rows.append(current)
        y_cursor = 0
        row_canvases = []
        final_width = 0
        for row_i, row_imgs in enumerate(rows):
            aspects = [im.width / im.height for im in row_imgs]
            aspect_total = sum(aspects)
            # For last row allow ragged (no forced stretch) unless only one row
            if row_i == len(rows)-1 and len(rows) > 1:
                row_h = target_h
            else:
                row_h = min(target_h, int((max_width - padding*(len(row_imgs)-1)) / aspect_total))
            scaled = []
            for im, a in zip(row_imgs, aspects):
                w = int(row_h * a)
                scaled.append(im.resize((w, row_h)))
            row_w = sum(im.width for im in scaled) + padding*(len(scaled)-1)
            # If not last ragged row and width differs, scale proportionally to fit max_width
            if row_i != len(rows)-1 or len(rows)==1:
                if row_w != max_width and row_w>0:
                    scale = (max_width - padding*(len(scaled)-1)) / (row_w - padding*(len(scaled)-1))
                    scaled = [im.resize((max(1,int(im.width*scale)), max(1,int(im.height*scale)))) for im in scaled]
                    row_w = sum(im.width for im in scaled) + padding*(len(scaled)-1)
            # Style each image
            styled = [style_image(im) for im in scaled]
            styled_w = sum(im.width for im in styled) + padding*(len(styled)-1)
            row_canvas = Image.new('RGBA', (styled_w, max(im.height for im in styled)), (0,0,0,0))
            x = 0
            for sim in styled:
                row_canvas.paste(sim, (x, 0), sim)
                x += sim.width + padding
            row_canvases.append(row_canvas)
            final_width = max(final_width, row_canvas.width)
        height = sum(rc.height for rc in row_canvases) + padding*(len(row_canvases)-1)
        width = final_width
        canvas = Image.new('RGBA', (width, height), bg_rgba)
        y = 0
        for rc in row_canvases:
            canvas.paste(rc, (0, y), rc)
            y += rc.height + padding

    elif layout == 'circle':
        # Arrange images around a circle. All images scaled to uniform square thumb.
        n = len(images)
        # Clamp some circle params
        circle_center_scale = max(0.1, min(1.5, circle_center_scale))
        if circle_center_index < 0 or circle_center_index >= n:
            circle_center_index = 0
        if n == 1:
            img = images[0]
            scale = min(max_width / img.width, max_width / img.height, 1.0)
            new_size = (int(img.width*scale), int(img.height*scale))
            canvas = Image.new('RGBA', new_size, bg_rgba)
            img = img.resize(new_size)
            # Optional circular mask for single image (if circle_mask)
            if circle_mask:
                mask = Image.new('L', new_size, 0)
                ImageDraw.Draw(mask).ellipse((0,0,*new_size), fill=255)
                circ = Image.new('RGBA', new_size, (0,0,0,0))
                circ.paste(img, (0,0))
                circ.putalpha(mask)
                img = circ
            canvas.paste(img, (0,0), img)
            width, height = canvas.size
        else:
            # If center image requested, remove it temporarily for ring.
            center_im = None
            if circle_center_image and n >= 2:
                center_im = images[circle_center_index]
                ring_images = [im for i, im in enumerate(images) if i != circle_center_index]
            else:
                ring_images = images
            ring_n = len(ring_images)
            # Derive thumb_size target
            try:
                thumb_size = int((max_width - (ring_n*padding)/math.pi) / (1 + ring_n/math.pi))
            except Exception:  # noqa: BLE001
                thumb_size = max_width // (2 + max(1, ring_n//2))
            thumb_size = max(24, min(thumb_size, max_width//2))
            # Resize images to squares
            thumbs: list[Image.Image] = []
            for im in ring_images:
                ratio = min(thumb_size / im.width, thumb_size / im.height)
                new_size = (max(1,int(im.width*ratio)), max(1,int(im.height*ratio)))
                sq = Image.new('RGBA', (thumb_size, thumb_size), (0,0,0,0))
                rim = im.resize(new_size)
                off_x = (thumb_size - new_size[0])//2
                off_y = (thumb_size - new_size[1])//2
                sq.paste(rim, (off_x, off_y), rim)
                styled_sq = style_image(sq)
                if circle_mask:
                    mask = Image.new('L', styled_sq.size, 0)
                    ImageDraw.Draw(mask).ellipse((0,0,styled_sq.width, styled_sq.height), fill=255)
                    styled_sq.putalpha(mask)
                thumbs.append(styled_sq)
            # Determine radius
            if circle_radius and circle_radius > 0:
                r = int(circle_radius)
            else:
                circumference = ring_n * (thumb_size + padding)
                r = max(thumb_size, int(circumference / (2*math.pi)))
            # Estimate canvas size; accommodate potential center image
            canvas_d = thumb_size + 2*r
            if center_im is not None:
                center_side = int(canvas_d * circle_center_scale)
                canvas_d = max(canvas_d, center_side + padding*2)
            if canvas_d > max_width:
                scale = max_width / canvas_d
                thumb_size = max(12, int(thumb_size * scale))
                new_thumbs = []
                for t in thumbs:
                    new_thumbs.append(t.resize((thumb_size, thumb_size)))
                thumbs = new_thumbs
                r = int(r * scale)
                canvas_d = thumb_size + 2*r
            canvas = Image.new('RGBA', (canvas_d, canvas_d), bg_rgba)
            cx = cy = canvas_d/2
            start_rad = math.radians(circle_start_angle)
            for i, t in enumerate(thumbs):
                # Direction multiplier
                frac = i / ring_n
                theta = start_rad + ( ( -2*math.pi*frac) if circle_direction=='cw' else (2*math.pi*frac) )
                x = int(cx + (r * math.cos(theta)) - t.width/2)
                y = int(cy + (r * math.sin(theta)) - t.height/2)
                canvas.paste(t, (x, y), t)
            if center_im is not None:
                # Scale center image
                max_center_side = int(canvas_d * circle_center_scale)
                ratio = min(max_center_side / center_im.width, max_center_side / center_im.height)
                new_size = (max(1,int(center_im.width*ratio)), max(1,int(center_im.height*ratio)))
                cim = center_im.resize(new_size)
                if circle_mask:
                    mask = Image.new('L', new_size, 0)
                    ImageDraw.Draw(mask).ellipse((0,0,*new_size), fill=255)
                    circ = Image.new('RGBA', new_size, (0,0,0,0))
                    circ.paste(cim, (0,0))
                    circ.putalpha(mask)
                    cim = circ
                canvas.paste(cim, (int(cx - cim.width/2), int(cy - cim.height/2)), cim)
            width, height = canvas.size

    elif layout == 'diagonal':
        # Place images along a diagonal top-left to bottom-right.
        # Determine uniform target size so that total width <= max_width when possible.
        n = len(images)
        ov = max(0, min(10000, diagonal_overlap))
        target_side = int(max_width / (n + 0.3))  # heuristic slightly tighter
        target_side = max(40, min(target_side, 800))
        styled: list[Image.Image] = []
        for im in images:
            ratio = min(target_side / im.width, target_side / im.height)
            new_size = (max(1,int(im.width*ratio)), max(1,int(im.height*ratio)))
            rim = im.resize(new_size)
            sq = Image.new('RGBA', (target_side, target_side), (0,0,0,0))
            off_x = (target_side - new_size[0])//2
            off_y = (target_side - new_size[1])//2
            sq.paste(rim, (off_x, off_y), rim)
            styled.append(style_image(sq))
        step = max(4, target_side + padding - ov)
        width = step*(n-1) + target_side
        height = step*(n-1) + target_side
        if width > max_width:
            scale = max_width / width
            new_side = max(16, int(target_side * scale))
            new_styled = []
            for s in styled:
                new_styled.append(s.resize((new_side, new_side)))
            styled = new_styled
            target_side = new_side
            step = max(4, target_side + padding - ov)
            width = step*(n-1) + target_side
            height = step*(n-1) + target_side
        canvas = Image.new('RGBA', (width, height), bg_rgba)
        for i, s in enumerate(styled):
            if diagonal_direction == 'down-left':
                x = width - target_side - i * step
            else:
                x = i * step
            y = i * step
            canvas.paste(s, (x, y), s)

    elif layout == 'hex':
        # Hex (honeycomb) layout (pointy-top orientation). We treat images as circularly masked hexes.
        n = len(images)
        if n == 0:
            raise CollageError("No images for hex layout")
        cell_w = max(20, min(1200, hex_cell_size))
        cell_h = int(cell_w * math.sqrt(3)/2)
        gap = max(0, min(400, hex_gap))
        # Determine cols ~ sqrt ratio
        cols = max(1, int(math.sqrt(n)))
        rows = math.ceil(n / cols)
        # Adjust to better fill near square
        while (cols-1) * rows >= n:
            cols -= 1
        # Prepare hex mask
        def hex_mask(w: int, h: int) -> Image.Image:
            m = Image.new('L', (w, h), 0)
            draw = ImageDraw.Draw(m)
            # Pointy top hex points
            hw = w/2
            hh = h/2
            r = hw
            # scaled for height mismatch
            pts = []
            for k in range(6):
                ang = math.radians(60 * k - 30)
                x = hw + r * math.cos(ang)
                y = hh + r * math.sin(ang) * (h/(w*math.sqrt(3)/2))
                pts.append((x,y))
            draw.polygon(pts, fill=255)
            return m
        hmask = hex_mask(cell_w, cell_h)
        hex_images: list[Image.Image] = []
        for im in images:
            # scale to cover hex bounding box while preserving aspect
            ratio = max(cell_w / im.width, cell_h / im.height)
            new_size = (max(1,int(im.width*ratio)), max(1,int(im.height*ratio)))
            rim = im.resize(new_size)
            # center crop to hex bounding box
            left = (rim.width - cell_w)//2
            top = (rim.height - cell_h)//2
            rim = rim.crop((left, top, left+cell_w, top+cell_h))
            # apply mask
            hex_img = Image.new('RGBA', (cell_w, cell_h), (0,0,0,0))
            hex_img.paste(rim, (0,0), rim.convert('RGBA'))
            alpha = hmask
            hex_img.putalpha(alpha)
            # Optional simple border using dilation of mask if border_size
            if border_size > 0:
                b = min(border_size, 20)
                border_layer = Image.new('RGBA', (cell_w+2*b, cell_h+2*b), (0,0,0,0))
                # expand mask onto larger canvas
                mask_big = Image.new('L', (cell_w+2*b, cell_h+2*b), 0)
                mask_big.paste(hmask, (b,b))
                # crude expansion by drawing outline
                draw = ImageDraw.Draw(mask_big)
                draw.bitmap((b,b), hmask, fill=255)
                try:
                    bc = ImageColor.getcolor(border_color, 'RGBA')
                except Exception:
                    bc = (0,0,0,255)
                border_img = Image.new('RGBA', mask_big.size, bc)
                border_img.putalpha(mask_big)
                # paste inner hex on top
                border_img.paste(hex_img, (b,b), hex_img)
                hex_img = border_img
            hex_images.append(hex_img)
        # Compute placement coordinates
        x_spacing = cell_w * 0.75 + gap
        y_spacing = cell_h + gap
        coords: list[tuple[int,int,Image.Image]] = []
        for idx, h_im in enumerate(hex_images):
            r = idx // cols
            c = idx % cols
            x = int(c * x_spacing)
            y = int(r * y_spacing + (cell_h/2 if c % 2 == 1 else 0))
            coords.append((x,y,h_im))
        # Determine canvas size
        max_x = max(x + im.width for x,y,im in coords)
        max_y = max(y + im.height for x,y,im in coords)
        canvas = Image.new('RGBA', (int(max_x), int(max_y)), bg_rgba)
        for x,y,im in coords:
            canvas.paste(im, (int(x), int(y)), im)
        width, height = canvas.size

    elif layout == 'spiral':
        n = len(images)
        if n == 0:
            raise CollageError("No images for spiral layout")
        spiral_spacing = max(0.2, min(10.0, spiral_spacing))
        spiral_scale_decay = max(0.0, min(0.9, spiral_scale_decay))
        angle_step = math.radians(spiral_angle_step if spiral_angle_step else 42.0)
        base_canvas = Image.new('RGBA', (max_width, max_width), (0,0,0,0))
        cx = cy = max_width/2
        theta = math.radians(spiral_start_angle)
        # Choose initial radius approx largest min dimension /4
        avg_side = sum(min(im.width, im.height) for im in images)/n
        r = avg_side/4
        placed = []
        for i, im in enumerate(images):
            # progressive scaling
            decay_factor = (1 - spiral_scale_decay)**i
            # target size so largest dimension ~ avg_side * decay_factor
            scale = (avg_side * decay_factor) / max(im.width, im.height)
            scale = min(2.5, max(0.05, scale))
            new_size = (max(1,int(im.width*scale)), max(1,int(im.height*scale)))
            rim = im.resize(new_size)
            x = int(cx + r * math.cos(theta) - rim.width/2)
            y = int(cy + r * math.sin(theta) - rim.height/2)
            placed.append((rim, x, y))
            # update radius & angle
            if spiral_direction == 'ccw':
                theta -= angle_step
            else:
                theta += angle_step
            r += (max(rim.width, rim.height)/2) * spiral_spacing
        # Compute bounding box
        min_x = min(x for _,x,_y in [(im,x,y) for im,x,y in placed])
        min_y = min(y for _,_x,y in [(im,x,y) for im,x,y in placed])
        max_x = max(x + im.width for im,x,y in placed)
        max_y = max(y + im.height for im,x,y in placed)
        width = max_x - min_x
        height = max_y - min_y
        canvas = Image.new('RGBA', (width, height), bg_rgba)
        for rim, x, y in placed:
            nx = x - min_x
            ny = y - min_y
            canvas.paste(rim, (nx, ny), rim)

    else:  # grid
        n = len(images)
        if grid_cols and grid_cols > 0:
            cols = min(grid_cols, n)
            rows = math.ceil(n / cols)
        else:
            rows, cols = compute_grid_dims(n)
        # scale each image to uniform cell size
        # First find avg aspect to choose cell dims
        cell_w = int(max_width / cols)
        if cols > 1:
            cell_w -= padding * (cols - 1) // cols
        # Determine cell height as median aspect ratio applied
        aspects = [img.width / img.height for img in images]
        median_aspect = sorted(aspects)[len(aspects)//2]
        cell_h = int(cell_w / median_aspect)
        # Resize preserving aspect inside cell, then center
        resized = []
        for img in images:
            ratio = min(cell_w / img.width, cell_h / img.height)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            resized_img = img.resize(new_size)
            padded = Image.new('RGBA', (cell_w, cell_h), (0,0,0,0))
            off_x = (cell_w - new_size[0]) // 2
            off_y = (cell_h - new_size[1]) // 2
            padded.paste(resized_img, (off_x, off_y), resized_img)
            resized.append(padded)
        width = cols * cell_w + padding * (cols - 1)
        height = rows * cell_h + padding * (rows - 1)
        canvas = Image.new('RGBA', (width, height), bg_rgba)
        for idx, im in enumerate(resized):
            r = idx // cols
            c = idx % cols
            x = c * (cell_w + padding)
            y = r * (cell_h + padding)
            styled_im = style_image(im)
            placements.append((styled_im, idx, x, y))
            canvas.paste(styled_im, (x, y), styled_im)
    # Apply styling to non-grid layouts (images already pasted for those that handled styling inline)
    if layout in {'horizontal', 'vertical', 'masonry'} and (border_size>0 or corner_radius>0):
        # Rebuild applying style_image (second pass) for those not yet styled
        new_canvas = Image.new('RGBA', canvas.size, (0,0,0,0))
        new_places = []
        for im, idx, x, y in placements:
            styled = style_image(im)
            new_canvas.paste(styled, (x, y), styled)
            new_places.append((styled, idx, x, y))
        canvas = new_canvas
        placements = new_places

    # Captions (grid only for now)
    if captions and layout == 'grid':
        try:
            draw = ImageDraw.Draw(canvas)
            font = None
            try:
                font = ImageFont.truetype('DejaVuSans.ttf', 16)
            except Exception:
                font = ImageFont.load_default()
            for im, idx, x, y in placements:
                if idx < len(captions) and captions[idx]:
                    text = captions[idx]
                    tw, th = draw.textbbox((0,0), text, font=font)[2:]
                    pad = 4
                    box_y = y + im.height - th - pad
                    box_x = x + pad
                    # semi-transparent box
                    overlay = Image.new('RGBA', (tw+pad*2, th+pad*2), (0,0,0,120))
                    canvas.paste(overlay, (box_x-pad, box_y-pad), overlay)
                    draw.text((box_x, box_y), text, font=font, fill=(255,255,255,230))
        except Exception:
            pass

    # Outer margin (expand canvas)
    if outer_margin > 0:
        expanded_bg = bg_rgba
        expanded = Image.new('RGBA', (canvas.width + outer_margin*2, canvas.height + outer_margin*2), expanded_bg)
        expanded.paste(canvas, (outer_margin, outer_margin), canvas)
        canvas = expanded

    # Gradient background overlay (post-build if requested)
    if gradient_start and gradient_end:
        try:
            gs = ImageColor.getcolor(gradient_start, 'RGBA')
            ge = ImageColor.getcolor(gradient_end, 'RGBA')
            grad = Image.new('RGBA', canvas.size, (0,0,0,0))
            if gradient_direction == 'horizontal':
                for xi in range(canvas.width):
                    t = xi / max(1, canvas.width-1)
                    col = tuple(int(gs[i] + (ge[i]-gs[i])*t) for i in range(4))
                    ImageDraw.Draw(grad).line([(xi,0),(xi,canvas.height)], fill=col)
            else:  # vertical
                for yi in range(canvas.height):
                    t = yi / max(1, canvas.height-1)
                    col = tuple(int(gs[i] + (ge[i]-gs[i])*t) for i in range(4))
                    ImageDraw.Draw(grad).line([(0,yi),(canvas.width,yi)], fill=col)
            # Composite: place canvas over grad; assume canvas already includes background; we blend using alpha
            base = grad
            base.alpha_composite(canvas)
            canvas = base
        except Exception:
            pass

    # Drop shadow (simple, applied after gradient)
    if drop_shadow and drop_shadow_radius>0:
        try:
            blur_r = max(1, min(100, drop_shadow_radius))
            ox = drop_shadow_offset_x
            oy = drop_shadow_offset_y
            shadow = Image.new('RGBA', (canvas.width + abs(ox)+blur_r*2, canvas.height + abs(oy)+blur_r*2), (0,0,0,0))
            alpha = canvas.split()[-1]
            shadow_mask = Image.new('RGBA', canvas.size, (0,0,0,180))
            shadow_mask.putalpha(alpha)
            shadow.paste(shadow_mask, (blur_r + max(0,ox), blur_r + max(0,oy)), shadow_mask)
            shadow = shadow.filter(ImageFilter.GaussianBlur(blur_r))
            composite = Image.new('RGBA', shadow.size, (0,0,0,0))
            composite.paste(shadow, (0,0), shadow)
            composite.paste(canvas, (blur_r + max(0,-ox), blur_r + max(0,-oy)), canvas)
            canvas = composite
        except Exception:
            pass

    # Final scaling step (before watermark so watermark size refers to final scale)
    if (final_width and final_width > 0) or (final_height and final_height > 0):
        if final_fill_mode not in {'contain','cover','stretch-grid','auto'}:
            final_fill_mode = 'contain'
        if final_width is not None:
            final_width = max(1, min(20000, final_width))
        if final_height is not None:
            final_height = max(1, min(20000, final_height))
        target_w = final_width if final_width else None
        target_h = final_height if final_height else None
        try:
            resample = getattr(Image, 'Resampling', Image).LANCZOS
        except Exception:  # noqa: BLE001
            resample = Image.LANCZOS  # type: ignore[attr-defined]
        # Resolve auto mode to an effective mode
        effective_mode = final_fill_mode
        if final_fill_mode == 'auto':
            # If both target dimensions provided choose cover (fill completely), else behave like contain
            if final_width and final_height:
                effective_mode = 'cover'
            else:
                effective_mode = 'contain'
        if effective_mode == 'stretch-grid' and layout == 'grid' and final_width and final_height:
            canvas = canvas.resize((final_width, final_height), resample)
        else:
            if target_w and target_h:
                if effective_mode == 'cover':
                    scale = max(target_w / canvas.width, target_h / canvas.height)
                else:
                    scale = min(target_w / canvas.width, target_h / canvas.height)
            elif target_w:
                scale = target_w / canvas.width
            else:
                scale = target_h / canvas.height  # type: ignore[arg-type]
            if scale <= 0:
                scale = 1.0
            new_w = max(1, int(round(canvas.width * scale)))
            new_h = max(1, int(round(canvas.height * scale)))
            if new_w != canvas.width or new_h != canvas.height:
                canvas = canvas.resize((new_w, new_h), resample)
            if final_width and final_height:
                if effective_mode == 'contain' and final_exact:
                    if canvas.width != final_width or canvas.height != final_height:
                        pad_img = Image.new('RGBA', (final_width, final_height), bg_rgba)
                        off_x = (final_width - canvas.width)//2
                        off_y = (final_height - canvas.height)//2
                        pad_img.paste(canvas, (off_x, off_y), canvas)
                        canvas = pad_img
                elif effective_mode == 'cover':
                    if canvas.width >= final_width and canvas.height >= final_height:
                        left = (canvas.width - final_width)//2
                        top = (canvas.height - final_height)//2
                        canvas = canvas.crop((left, top, left+final_width, top+final_height))
                    else:
                        pad_img = Image.new('RGBA', (final_width, final_height), bg_rgba)
                        off_x = (final_width - canvas.width)//2
                        off_y = (final_height - canvas.height)//2
                        pad_img.paste(canvas, (off_x, off_y), canvas)
                        canvas = pad_img

    # Prepare output
    fmt = output_format.lower()
    if fmt not in {"png", "jpeg", "jpg", "webp"}:
        raise CollageError("Unsupported output format")
    pil_format = 'PNG' if fmt == 'png' else ('JPEG' if fmt in {'jpeg', 'jpg'} else 'WEBP')
    mime = 'image/png' if pil_format == 'PNG' else ('image/jpeg' if pil_format == 'JPEG' else 'image/webp')
    out = io.BytesIO()
    save_img = canvas
    if pil_format in {'JPEG', 'WEBP'}:
        # Need no alpha for JPEG; flatten onto background
        if pil_format == 'JPEG':
            flat = Image.new('RGB', canvas.size, bg_rgba[:3])
            flat.paste(canvas, mask=canvas.split()[-1])
            save_img = flat
        else:
            # WEBP can keep alpha
            pass
    save_params = {}
    if pil_format in {'JPEG', 'WEBP'}:
        q = max(10, min(100, quality))
        save_params['quality'] = q
        if pil_format == 'WEBP':
            save_params['method'] = 6
    # Apply watermark if requested
    if watermark_text:
        try:
            wm = Image.new('RGBA', save_img.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(wm)
            try:
                font = ImageFont.truetype('Arial.ttf', watermark_size)
            except Exception:  # noqa: BLE001
                try:
                    font = ImageFont.truetype('DejaVuSans.ttf', watermark_size)
                except Exception:  # noqa: BLE001
                    font = ImageFont.load_default()
            text = watermark_text
            # textbbox returns (x0,y0,x1,y1)
            bbox = draw.textbbox((0, 0), text, font=font)
            tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
            pad = max(8, watermark_size // 4)
            pos_map = {
                'top-left': (pad, pad),
                'top-right': (save_img.width - tw - pad, pad),
                'bottom-left': (pad, save_img.height - th - pad),
                'bottom-right': (save_img.width - tw - pad, save_img.height - th - pad),
                'center': ((save_img.width - tw)//2, (save_img.height - th)//2),
            }
            x, y = pos_map.get(watermark_position, pos_map['bottom-right'])
            try:
                rgba_color = ImageColor.getcolor(watermark_color, 'RGBA')
            except Exception:  # noqa: BLE001
                rgba_color = (0, 0, 0, 255)
            alpha = max(0, min(100, watermark_opacity)) * 255 // 100
            rgba_color = (*rgba_color[:3], alpha)
            shadow_offset = max(1, watermark_size // 24)
            shadow_color = (0, 0, 0, int(alpha * 0.6))
            # Stroke (outline) first
            if watermark_stroke_size > 0:
                s = max(1, min(20, watermark_stroke_size))
                try:
                    stroke_col = ImageColor.getcolor(watermark_stroke_color, 'RGBA')
                except Exception:
                    stroke_col = (0,0,0,255)
                for dx in range(-s, s+1):
                    for dy in range(-s, s+1):
                        if dx*dx+dy*dy <= s*s:
                            draw.text((x+dx, y+dy), text, font=font, fill=(*stroke_col[:3], alpha))
            draw.text((x + shadow_offset, y + shadow_offset), text, font=font, fill=shadow_color)
            draw.text((x, y), text, font=font, fill=rgba_color)
            if save_img.mode != 'RGBA':
                save_img = save_img.convert('RGBA')
            save_img = Image.alpha_composite(save_img, wm)
        except Exception:  # noqa: BLE001
            pass  # ignore watermark failures silently

    _progress('saving')
    save_img.save(out, format=pil_format, **save_params)
    if progress_callback:
        try:
            progress_callback(1.0, 'done')
        except Exception:  # noqa: BLE001
            pass
    return out.getvalue(), mime

if __name__ == '__main__':  # simple manual test
    # Create a simple 2-image collage from placeholders
    red = Image.new('RGB', (400,300), 'red')
    blue = Image.new('RGB', (300,400), 'blue')
    b1 = io.BytesIO(); red.save(b1, 'PNG')
    b2 = io.BytesIO(); blue.save(b2, 'PNG')
    data, mime = build_collage([b1.getvalue(), b2.getvalue()], layout='grid')
    with open('sample.png', 'wb') as f:
        f.write(data)
