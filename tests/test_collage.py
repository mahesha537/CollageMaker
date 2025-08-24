import io
from PIL import Image
from collage import build_collage
from app import app
import uuid


def gen_img(color: str, size=(120, 80)):
    img = Image.new('RGB', size, color)
    b = io.BytesIO()
    img.save(b, 'PNG')
    return b.getvalue()


def test_grid_collage_basic():
    data = [gen_img('red'), gen_img('green'), gen_img('blue')]
    out, mime = build_collage(data, layout='grid')
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_horizontal_collage():
    data = [gen_img('red', (160,120)), gen_img('blue', (100,120))]
    out, _ = build_collage(data, layout='horizontal')
    assert out.startswith(b'\x89PNG')


def test_vertical_collage():
    data = [gen_img('red', (120,160)), gen_img('blue', (120,100))]
    out, _ = build_collage(data, layout='vertical')
    assert out.startswith(b'\x89PNG')


def test_upload_route_make(tmp_path):
    client = app.test_client()
    # Build two small images in-memory
    img1 = gen_img('purple')
    img2 = gen_img('orange')
    data = {
        'layout': 'grid',
        'background': '#ffffff',
        'max_width': '800',
        'padding': '4'
    }
    # Use tuple form (fileobj, filename)
    data['images'] = [
        (io.BytesIO(img1), f"a_{uuid.uuid4().hex}.png"),
        (io.BytesIO(img2), f"b_{uuid.uuid4().hex}.png"),
    ]
    resp = client.post('/make', data=data, content_type='multipart/form-data')
    assert resp.status_code == 200
    assert resp.mimetype == 'image/png'
    assert resp.data.startswith(b'\x89PNG')


def test_home_index_renders():
    client = app.test_client()
    resp = client.get('/')
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert 'Collage Maker' in body
    assert '<form' in body


def test_output_format_jpeg():
    data = [gen_img('red'), gen_img('green')]
    out, mime = build_collage(data, output_format='jpeg')
    assert mime == 'image/jpeg'
    assert out[6:10] == b'JFIF'  # within JPEG header region


def test_output_format_webp():
    data = [gen_img('red'), gen_img('green')]
    out, mime = build_collage(data, output_format='webp')
    assert mime == 'image/webp'
    assert out.startswith(b'RIFF') and b'WEBP' in out[:16]


def test_grid_columns_and_order():
    data = [gen_img('red'), gen_img('green'), gen_img('blue'), gen_img('yellow')]
    # Reverse order indices
    out, mime = build_collage(data, layout='grid', grid_cols=2, order=[3,2,1,0])
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_quality_bounds():
    data = [gen_img('red'), gen_img('green')]
    # quality below 10 should clamp
    out_low, _ = build_collage(data, output_format='jpeg', quality=1)
    out_high, _ = build_collage(data, output_format='jpeg', quality=500)
    assert len(out_low) > 0 and len(out_high) > 0


def test_masonry_layout():
    data = [gen_img('red', (100,150)), gen_img('green', (200,120)), gen_img('blue', (180,260)), gen_img('yellow', (90,90))]
    out, mime = build_collage(data, layout='masonry', grid_cols=3)
    assert mime.startswith('image/')
    assert out.startswith(b'\x89PNG')


def test_circle_layout():
    data = [gen_img('red'), gen_img('green'), gen_img('blue'), gen_img('yellow'), gen_img('purple')]
    out, mime = build_collage(data, layout='circle')
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_circle_layout_center_and_params():
    data = [gen_img('red'), gen_img('green'), gen_img('blue'), gen_img('yellow')]
    out, mime = build_collage(data, layout='circle', circle_center_image=True, circle_center_index=2, circle_start_angle=0, circle_direction='ccw', circle_center_scale=0.4)
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_diagonal_layout():
    data = [gen_img('red',(160,120)), gen_img('green',(120,160)), gen_img('blue',(140,140))]
    out, mime = build_collage(data, layout='diagonal')
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_diagonal_layout_overlap_and_direction():
    data = [gen_img('red'), gen_img('green'), gen_img('blue')]
    out, mime = build_collage(data, layout='diagonal', diagonal_overlap=30, diagonal_direction='down-left')
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_hex_layout_basic():
    data = [gen_img('red'), gen_img('green'), gen_img('blue'), gen_img('yellow'), gen_img('purple'), gen_img('orange')]
    out, mime = build_collage(data, layout='hex', hex_cell_size=120, hex_gap=4)
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_spiral_layout_with_decay():
    data = [gen_img('red'), gen_img('green'), gen_img('blue'), gen_img('yellow'), gen_img('purple'), gen_img('orange')]
    out, mime = build_collage(data, layout='spiral', spiral_scale_decay=0.2, spiral_spacing=1.05, spiral_angle_step=36)
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_final_dimensions_cover():
    data = [gen_img('red',(400,300)), gen_img('green',(300,400)), gen_img('blue',(350,350))]
    out, mime = build_collage(data, layout='grid', final_width=800, final_height=600, final_fill_mode='cover')
    from PIL import Image as _Image, ImageFile as _ImageFile; _ImageFile.LOAD_TRUNCATED_IMAGES=True
    img = _Image.open(io.BytesIO(out))
    assert img.size == (800,600)


def test_final_dimensions_contain_no_exact():
    data = [gen_img('red',(400,300)), gen_img('green',(300,400))]
    out, _ = build_collage(data, layout='horizontal', final_width=1000, final_height=500, final_fill_mode='contain', final_exact=False)
    from PIL import Image as _Image
    img = _Image.open(io.BytesIO(out))
    # Should be <= requested dims
    assert img.width <= 1000 and img.height <= 500
    assert (img.width, img.height) != (1000,500)  # likely not exact without padding


def test_final_dimensions_contain_exact():
    data = [gen_img('red',(400,300)), gen_img('green',(300,400))]
    out, _ = build_collage(data, layout='horizontal', final_width=1000, final_height=500, final_fill_mode='contain', final_exact=True)
    from PIL import Image as _Image
    img = _Image.open(io.BytesIO(out))
    assert img.size == (1000,500)


def test_api_preview():
    client = app.test_client()
    img1 = gen_img('red')
    img2 = gen_img('blue')
    data = {
        'layout': 'masonry',
        'background': '#ffffff',
        'padding': '4'
    }
    data['images'] = [
        (io.BytesIO(img1), 'r.png'),
        (io.BytesIO(img2), 'b.png'),
    ]
    resp = client.post('/api/preview', data=data, content_type='multipart/form-data')
    assert resp.status_code == 200, resp.get_data(as_text=True)
    js = resp.get_json()
    assert 'image' in js and js['image'].startswith('data:image/')


def test_watermark_generation():
    data = [gen_img('red'), gen_img('green')]
    out, mime = build_collage(data, watermark_text='Test', watermark_size=24, watermark_opacity=70)
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')


def test_transforms_rotation_and_crop():
    # Create a rectangular image so crop changes size
    import io as _io
    from PIL import Image as _Image
    img = _Image.new('RGB', (200, 100), 'purple')
    b = _io.BytesIO(); img.save(b, 'PNG')
    base = b.getvalue()
    out_bytes, mime = build_collage([base], transforms=[{'index':0, 'rotate':90, 'crop':'square'}])
    assert mime == 'image/png'
    assert out_bytes.startswith(b'\x89PNG')


def test_justified_layout_with_styles():
    # Generate several differently sized images
    imgs = [gen_img('red',(400,300)), gen_img('green',(500,300)), gen_img('blue',(250,300)), gen_img('yellow',(600,300))]
    out, mime = build_collage(imgs, layout='justified', justified_row_height=150, border_size=4, corner_radius=12, outer_margin=10)
    assert mime == 'image/png'
    assert out.startswith(b'\x89PNG')
