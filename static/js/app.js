const input = document.getElementById('images');
const preview = document.getElementById('preview');
const orderField = document.getElementById('order');
const previewBtn = document.getElementById('preview-btn');
const inlineResult = document.getElementById('inline-result');
const inlineImg = document.getElementById('inline-img');
const asyncBtn = document.getElementById('async-btn');
const asyncProgress = document.getElementById('async-progress');
const darkToggle = document.getElementById('dark-toggle');
const form = document.getElementById('collage-form');
const transformsField = document.getElementById('transforms');
const transformPanel = document.getElementById('transform-panel');
const clientResizeStatus = document.getElementById('client-resize-status');
let activeThumb = null; // currently selected thumbnail div
let transforms = []; // {index, rotate, crop}

function refreshOrder() {
  const indices = Array.from(preview.children).map(ch => ch.dataset.index);
  orderField.value = indices.join(',');
}

function buildPreview() {
  preview.innerHTML = '';
  const MAX_CLIENT_PREVIEW = 150; // hard cap on thumbs rendered
  Array.from(input.files).slice(0, MAX_CLIENT_PREVIEW).forEach((file, idx) => {
    if (!file.type.startsWith('image/')) return;
    const wrapper = document.createElement('div');
    wrapper.className = 'thumb';
    wrapper.draggable = true;
    wrapper.dataset.index = idx.toString();
    const img = document.createElement('img');
    img.alt = file.name;
    img.src = URL.createObjectURL(file);
    wrapper.appendChild(img);
    preview.appendChild(wrapper);
  });
  refreshOrder();
  activeThumb = null;
  transformPanel.style.display = 'none';
  transforms = [];
  updateTransformsField();
}

if (input) {
  input.addEventListener('change', e => {
    buildPreview();
    updateTotalSize();
  });
}

let dragEl = null;
preview.addEventListener('dragstart', e => {
  const t = e.target.closest('.thumb');
  if (!t) return;
  dragEl = t;
  e.dataTransfer.effectAllowed = 'move';
});

preview.addEventListener('dragover', e => {
  e.preventDefault();
  const over = e.target.closest('.thumb');
  if (!dragEl || !over || over === dragEl) return;
  const children = Array.from(preview.children);
  const dragIndex = children.indexOf(dragEl);
  const overIndex = children.indexOf(over);
  if (dragIndex < overIndex) {
    preview.insertBefore(dragEl, over.nextSibling);
  } else {
    preview.insertBefore(dragEl, over);
  }
  refreshOrder();
});

preview.addEventListener('dragend', () => {
  dragEl = null;
  refreshOrder();
});

// Thumbnail click selection
preview.addEventListener('click', e => {
  const t = e.target.closest('.thumb');
  if (!t) return;
  if (activeThumb) activeThumb.style.outline='';
  activeThumb = t;
  activeThumb.style.outline='2px solid #2563eb';
  transformPanel.style.display = 'flex';
});

function updateTransformsField() {
  transformsField.value = JSON.stringify(transforms);
}

function upsertTransform(mod) {
  if (!activeThumb) return;
  const idx = Number(activeThumb.dataset.index);
  let existing = transforms.find(t => t.index === idx);
  if (!existing) { existing = { index: idx }; transforms.push(existing); }
  Object.assign(existing, mod);
  // Clean empty
  for (let i = transforms.length -1; i>=0; i--) {
    const t = transforms[i];
    if (!t.rotate && !t.crop) transforms.splice(i,1);
  }
  updateTransformsField();
}

transformPanel?.addEventListener('click', e => {
  const btn = e.target.closest('button[data-act]');
  if (!btn) return;
  const act = btn.dataset.act;
  if (act === 'rot90') upsertTransform({ rotate: 90 });
  else if (act === 'rot180') upsertTransform({ rotate: 180 });
  else if (act === 'rot270') upsertTransform({ rotate: 270 });
  else if (act === 'cropSquare') upsertTransform({ crop: 'square' });
  else if (act === 'clear') {
    if (!activeThumb) return;
    transforms = transforms.filter(t => t.index !== Number(activeThumb.dataset.index));
    updateTransformsField();
  }
});

// Persist form settings (except files) in localStorage
const PERSIST_FIELDS = ['layout','background','max_width','final_width','final_height','final_fill_mode','source_max_side','padding','grid_cols','output_format','quality','watermark_text','watermark_size','watermark_color','watermark_opacity','watermark_position','watermark_stroke_size','watermark_stroke_color','border_size','border_color','corner_radius','outer_margin','justified_row_height','justified_tolerance','gradient_start','gradient_end','gradient_direction','drop_shadow_radius','drop_shadow_offset_x','drop_shadow_offset_y','client_max_side','client_quality','circle_start_angle','circle_direction','circle_radius','circle_center_index','circle_center_scale','diagonal_direction','diagonal_overlap','hex_cell_size','hex_gap','spiral_start_angle','spiral_direction','spiral_spacing','spiral_angle_step','spiral_scale_decay'];
const PERSIST_CHECKBOXES = ['transparent','shuffle','drop_shadow','client_resize_enable','client_auto_fit','final_exact','circle_mask','circle_center_image'];
function loadPersisted() {
  PERSIST_FIELDS.forEach(name => {
    const el = form.elements[name];
    if (el && localStorage.getItem('cf_'+name) !== null) {
      el.value = localStorage.getItem('cf_'+name);
    }
  });
  PERSIST_CHECKBOXES.forEach(name => {
    const el = form.elements[name];
    if (el && localStorage.getItem('cf_'+name) === '1') el.checked = true;
  });
}
function persist() {
  PERSIST_FIELDS.forEach(name => {
    const el = form.elements[name];
    if (el) localStorage.setItem('cf_'+name, el.value);
  });
  PERSIST_CHECKBOXES.forEach(name => {
    const el = form.elements[name];
    if (el) localStorage.setItem('cf_'+name, el.checked ? '1':'0');
  });
}
form.addEventListener('change', persist);
window.addEventListener('load', loadPersisted);
// Show/hide advanced panels per layout
function layoutPanels() {
  const layout = form.elements['layout']?.value;
  const circle = document.getElementById('circle-opts');
  const diag = document.getElementById('diagonal-opts');
  const hex = document.getElementById('hex-opts');
  const spiral = document.getElementById('spiral-opts');
  if (circle) circle.style.display = layout === 'circle' ? '' : 'none';
  if (diag) diag.style.display = layout === 'diagonal' ? '' : 'none';
  if (hex) hex.style.display = layout === 'hex' ? '' : 'none';
  if (spiral) spiral.style.display = layout === 'spiral' ? '' : 'none';
}
form.elements['layout']?.addEventListener('change', layoutPanels);
window.addEventListener('load', layoutPanels);
// Display cumulative selected file size vs limit (from template text parse)
function parseLimitMB() {
  const hint = document.querySelector('p.hint');
  if (!hint) return 0;
  const m = hint.textContent.match(/(\d+)MB/);
  return m ? parseInt(m[1],10) : 0;
}
function updateTotalSize() {
  const msgEl = document.getElementById('upload-size-msg');
  if (!msgEl || !input.files.length) { if(msgEl) msgEl.textContent=''; return; }
  let total = 0; for (const f of input.files) total += f.size;
  const mb = (total / (1024*1024));
  const limit = parseLimitMB();
  let txt = `Selected total ~ ${mb.toFixed(2)} MB`;
  if (limit && mb > limit) {
    txt += ` (OVER limit ${limit}MB) - set Source Max Side or raise MAX_UPLOAD_MB env var before starting server.`;
    msgEl.style.color = '#dc2626';
  } else if (limit && mb > limit * 0.8) {
    txt += ' (near limit)';
    msgEl.style.color = '#b45309';
  } else {
    msgEl.style.color = '';
  }
  msgEl.textContent = txt;
}
input?.addEventListener('change', updateTotalSize);

// Dark mode immediate apply from cookie (simple detection via server not exposing value directly here)
try {
  if (document.cookie.split('; ').find(x=>x.startsWith('dark='))?.split('=')[1] === '1') {
    document.body.classList.add('dark');
  }
} catch(e) {}

// Inline preview (AJAX)
async function doPreview() {
  if (!input.files.length) {
    alert('Select images first.');
    return;
  }
  const MAX_PREVIEW_UPLOAD = 125; // reduce data to server
  if (input.files.length > MAX_PREVIEW_UPLOAD) {
    if (!confirm(`You selected ${input.files.length} images. Preview will sample the first ${MAX_PREVIEW_UPLOAD}. Continue?`)) return;
  }
  const fd = new FormData(form);
  await maybeClientResize(fd);
  // Limit preview max width to 1000 for performance
  fd.set('max_width', Math.min(Number(fd.get('max_width'))||1000, 1000));
  try {
    previewBtn.disabled = true;
    previewBtn.textContent = 'Generating…';
    const res = await fetch('/api/preview', { method:'POST', body: fd });
    // Robust JSON parse with fallback to text to surface server-side errors/HTML
    let data;
    {
      const text = await res.text();
      try {
        data = JSON.parse(text);
      } catch(parseErr) {
        throw new Error('Non-JSON response ('+res.status+'): '+ text.slice(0,180));
      }
    }
    if (!res.ok) {
      alert(data.error || 'Preview failed');
      return;
    }
    inlineImg.src = data.image;
    if (data.truncated) {
      const note = document.createElement('div');
      note.className='hint';
      note.textContent='Preview truncated to fewer images for performance. Full download will use all selected images.';
      inlineResult.appendChild(note);
    }
    inlineResult.style.display = 'block';
  } catch (e) {
    alert('Preview error: '+e);
  } finally {
    previewBtn.disabled = false;
    previewBtn.textContent = 'Preview Inline';
  }
}
if (previewBtn) previewBtn.addEventListener('click', doPreview);
window.__APP_JS_LOADED = true;

// Async generation
async function startAsyncJob() {
  if (!input.files.length) { alert('Select images first.'); return; }
  const fd = new FormData(form);
  await maybeClientResize(fd);
  try {
    asyncBtn.disabled = true; asyncBtn.textContent='Starting…';
    const res = await fetch('/api/start', { method:'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error||res.statusText);
    inlineResult.style.display='block';
    asyncProgress.textContent='Queued…';
    pollAsync(data.job_id);
  } catch(e) {
    alert('Async start failed: '+e);
  } finally {
    asyncBtn.disabled = false; asyncBtn.textContent='Async Generate';
  }
}
async function pollAsync(id) {
  let done=false; let attempts=0;
  while(!done && attempts<600) { // up to ~5 min at 500ms
    attempts++;
    await new Promise(r=>setTimeout(r,500));
    try {
      const res = await fetch('/api/progress/'+id);
      if (!res.ok) { asyncProgress.textContent='Progress error'; break; }
      const js = await res.json();
      if (js.error && js.status==='error') { asyncProgress.textContent='Error: '+js.error; break; }
      const pct = Math.round((js.progress||0)*100);
      asyncProgress.textContent = `Status: ${js.status} ${pct}% ${js.message||''}`;
      if (js.status==='done' && js.image) { inlineImg.src = js.image; done=true; }
    } catch(e) { asyncProgress.textContent='Poll failed'; }
  }
}
asyncBtn?.addEventListener('click', startAsyncJob);

// Dark toggle via fetch (no form submit)
darkToggle?.addEventListener('click', async () => {
  try {
    darkToggle.disabled = true; darkToggle.textContent='Toggling…';
    const res = await fetch('/toggle-dark', { method:'POST' });
    if (!res.ok) throw new Error('toggle failed');
    const js = await res.json();
    document.body.classList.toggle('dark', js.dark);
  } catch(e) {
    alert('Dark toggle failed');
  } finally {
    darkToggle.disabled=false; darkToggle.textContent='Toggle Dark';
  }
});

// Client-side resize/compress before upload
async function maybeClientResize(fd) {
  const enable = form.elements['client_resize_enable']?.checked;
  if (!enable) return;
  const maxSide = parseInt(form.elements['client_max_side']?.value||'0',10) || 0;
  const quality = parseFloat(form.elements['client_quality']?.value||'0.85');
  if (!maxSide || maxSide < 50) return;
  const origFiles = Array.from(input.files);
  const autoFit = form.elements['client_auto_fit']?.checked;
  let targetSide = maxSide;
  let q = quality;
  let result = await compressFiles(origFiles, targetSide, q);
  const limit = parseLimitMB();
  let attempts = 0;
  const maxAttempts = 6;
  const minSide = 300;
  const minQuality = 0.6;
  while (autoFit && limit && result.totalAfterMB > limit && attempts < maxAttempts && targetSide > minSide) {
    attempts++;
    targetSide = Math.max(minSide, Math.floor(targetSide * 0.85));
    if (q > minQuality) q = Math.max(minQuality, +(q - 0.05).toFixed(2));
    result = await compressFiles(origFiles, targetSide, q);
  }
  // Replace images in FormData
  for (const [k] of fd.entries()) { if (k === 'images') fd.delete(k); }
  result.files.forEach(f => fd.append('images', f, f.name));
  if (clientResizeStatus) {
    let extra = '';
    if (autoFit && limit) {
      extra = result.totalAfterMB > limit ? ' (still over limit, consider raising MAX_UPLOAD_MB)' : ' (fit under limit)';
    }
    clientResizeStatus.textContent = `Client resize: ${result.changed} optimized, before ${result.totalBeforeMB.toFixed(2)}MB -> after ${result.totalAfterMB.toFixed(2)}MB at side≈${targetSide}px q=${q}${extra}`;
  }
}

async function compressFiles(files, maxSide, quality) {
  const out = [];
  let totalBefore=0,totalAfter=0,changed=0;
  for (const f of files) {
    totalBefore += f.size;
    if (!f.type.startsWith('image/')) { out.push(f); totalAfter+=f.size; continue; }
    try {
      const blob = await resizeOne(f, maxSide, quality);
      totalAfter += blob.size;
      if (blob.size < f.size) changed++;
      out.push(new File([blob], f.name.replace(/\.(png|jpg|jpeg|webp)$/i, '.jpg'), { type: 'image/jpeg' }));
    } catch(e) {
      totalAfter += f.size;
      out.push(f);
    }
  }
  return { files: out, totalBeforeMB: totalBefore/(1024*1024), totalAfterMB: totalAfter/(1024*1024), changed };
}
function resizeOne(file, maxSide, quality) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      let { width, height } = img;
      if (width > maxSide || height > maxSide) {
        const scale = Math.min(maxSide/width, maxSide/height);
        width = Math.max(1, Math.round(width*scale));
        height = Math.max(1, Math.round(height*scale));
      }
      const canvas = document.createElement('canvas');
      canvas.width = width; canvas.height = height;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(img, 0, 0, width, height);
      canvas.toBlob(blob => {
        if (!blob) return reject(new Error('canvas toBlob failed'));
        resolve(blob);
        URL.revokeObjectURL(url);
      }, 'image/jpeg', Math.min(1, Math.max(0.3, quality)));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('image load failed')); };
    img.src = url;
  });
}
