'use strict';
// Shared drawing kit for note figures: visual objects first, short labels only.
const path = require('node:path');
const {SketchSvg} = require('./sketch_svg.cjs');

// One meaning per colour across every figure. d = solid, l = light tint, t = text on tint.
const C = {
  full: {d: '#6584b0', b: '#5878a3', l: '#e3ecf7', t: '#26466d'},   // full / global attention, main input
  swa: {d: '#65a7b4', b: '#4d8b94', l: '#dff1f2', t: '#1d565e'},    // sliding window attention
  lin: {d: '#83a86c', b: '#6a9156', l: '#e5f2df', t: '#2b5420'},    // linear attention, conv, recurrent state
  ffn: {d: '#d99b6b', b: '#c9824c', l: '#fae8d7', t: '#804114'},    // FFN, MoE experts
  pos: {d: '#8872aa', b: '#7b669c', l: '#ede6f7', t: '#4a356e'},    // position, gate, router, control
  out: {d: '#c95d65', b: '#b7555d', l: '#fbe6e7', t: '#8d343b'},    // output, selected item, conflict
  norm: {d: '#e9cf8a', b: '#c9a957', l: '#fff6df', t: '#7a5c14'},   // normalisation strips
  gray: {d: '#aab3bb', b: '#929da7', l: '#f2f4f6', t: '#4d565e'},   // neutral, frozen, padding
};
const INK = '#343a40', MUTE = '#737b83', LINE = '#5b656e';

class Kit extends SketchSvg {
  constructor(opts) {
    super(opts);
    this.record = opts.record || null;
    this.labels = [];
    this.warnings = [];
  }

  checkCoverage(value) {
    this.labels.push(String(value));
    if (!this.record) super.checkCoverage(value);
  }

  // Greek and other fallback glyphs have no Comic Shanns metrics; approximate their ink box.
  measure(value, size, spacing = 0) {
    const {em, glyphs} = this.fonts.metrics;
    let advance = 0, left = Infinity, right = -Infinity;
    for (const ch of String(value)) {
      const g = glyphs[ch];
      const wide = /[\u2e80-\u9fff\uff00-\uffef]/.test(ch);
      const adv = g ? g.advance * size / em : (wide ? 1 : 0.6) * size;
      const l = g ? g.left * size / em : 0.05 * size, r = g ? g.right * size / em : adv - 0.05 * size;
      if (!g || g.hasInk) { left = Math.min(left, advance + l); right = Math.max(right, advance + r); }
      advance += adv + spacing;
    }
    return {left: Number.isFinite(left) ? left : 0, right: Number.isFinite(right) ? right : 0};
  }

  width_(value, size) { return this.measure(value, size).right; }

  // --- text -------------------------------------------------------------
  title(value) { return this.text(28, 34, value, {size: 19, color: '#26364a'}); }
  t(x, y, value, o = {}) { return this.text(x, y, value, {size: 14, anchor: 'middle', color: INK, ...o}); }
  note(x, y, value, o = {}) { return this.t(x, y, value, {size: 13, color: MUTE, ...o}); }
  // Label sitting on a line: paints an opaque patch first.
  tag(x, y, value, o = {}) {
    const size = o.size || 13, w = this.width_(value, size) + 10;
    const x0 = o.anchor === 'start' ? x - 5 : o.anchor === 'end' ? x - w + 5 : x - w / 2;
    this.rectangle(x0, y - size, w, size + 6, {fill: o.bg || '#ffffff', stroke: 'none', roughness: 0});
    return this.t(x, y, value, {size, color: o.color || MUTE, anchor: o.anchor || 'middle'});
  }
  // m('Q', {sub:'h'}) real sub/superscript label.
  m(x, y, base, o = {}) { return this.math(x, y, base, {size: 15, color: INK, ...o}); }

  // --- blocks -----------------------------------------------------------
  // tone: key of C; solid: dark fill with white text; label: string | [line1, line2].
  box(x, y, w, h, label = '', o = {}) {
    const c = C[o.tone || 'gray'];
    const solid = !!o.solid;
    this.rectangle(x, y, w, h, {fill: o.fill || (solid ? c.d : c.l), stroke: o.stroke || c.b,
      strokeWidth: o.sw || 1.15, strokeLineDash: o.dash, disableMultiStroke: !!o.dash, ...o.rough});
    const lines = (Array.isArray(label) ? label : [label]).filter(Boolean);
    const size = o.size || 14.5, size2 = o.size2 || Math.min(size - 1.5, 13);
    const color = o.color || (solid ? '#ffffff' : c.t);
    const gap = 18, y0 = y + h / 2 + size * 0.34 - (lines.length - 1) * gap / 2;
    lines.forEach((s, i) => {
      const fs = i ? size2 : size;
      if (this.width_(s, fs) > w - 8) this.warnings.push(`label wider than box: ${s}`);
      this.t(x + w / 2, y0 + i * gap, s, {size: fs, color});
    });
    return this;
  }

  strip(x, y, w, label = '', o = {}) { return this.box(x, y, w, o.h || 20, label, {tone: 'norm', size: 13, ...o}); }

  // Trapezoid whose top/bottom (or left/right) widths follow tensor dimensions.
  trapV(cx, y, wTop, wBot, h, label = '', o = {}) {
    const c = C[o.tone || 'ffn'], solid = o.solid !== false;
    this.shape(this.generator.polygon([[cx - wTop / 2, y], [cx + wTop / 2, y], [cx + wBot / 2, y + h], [cx - wBot / 2, y + h]],
      this.options({fill: solid ? c.d : c.l, stroke: c.b})));
    if (label) this.t(cx, y + h / 2 + 5, label, {size: o.size || 14, color: solid ? '#ffffff' : c.t});
    return this;
  }
  trapH(x, cy, hL, hR, w, label = '', o = {}) {
    const c = C[o.tone || 'ffn'], solid = o.solid !== false;
    this.shape(this.generator.polygon([[x, cy - hL / 2], [x + w, cy - hR / 2], [x + w, cy + hR / 2], [x, cy + hL / 2]],
      this.options({fill: solid ? c.d : c.l, stroke: c.b})));
    if (label) this.t(x + w / 2, cy + 5, label, {size: o.size || 14, color: solid ? '#ffffff' : c.t});
    return this;
  }

  // Row (or column with vertical:true) of n equal cells. color(i) -> tone key | {fill, stroke} | null (empty).
  cells(x, y, n, w, h, o = {}) {
    for (let i = 0; i < n; i++) {
      const px = o.vertical ? x : x + i * (w + (o.gap || 0));
      const py = o.vertical ? y + i * (h + (o.gap || 0)) : y;
      this.cell(px, py, w, h, o.color ? o.color(i) : (o.tone || 'full'), o.label ? o.label(i) : '', o);
    }
    return this;
  }
  cell(x, y, w, h, tone, label = '', o = {}) {
    let fill = '#ffffff', stroke = '#c3cad0', color = MUTE;
    if (tone && typeof tone === 'object') ({fill, stroke = '#c3cad0', color = '#ffffff'} = tone);
    else if (tone && tone.endsWith('-')) { const c = C[tone.slice(0, -1)]; fill = c.l; stroke = c.b; color = c.t; }
    else if (tone) { const c = C[tone]; fill = c.d; stroke = o.stroke || (Math.min(w, h) < 9 ? '#ffffff' : c.b); color = '#ffffff'; }
    this.rectangle(x, y, w, h, {fill, stroke, strokeWidth: o.sw || 0.8, roughness: 0.3, disableMultiStroke: true});
    if (label !== '' && label != null) this.t(x + w / 2, y + h / 2 + (o.size || 12.5) * 0.35, String(label), {size: o.size || 12.5, color});
    return this;
  }
  // Matrix of square cells. color(r, c) as in cells().
  grid(x, y, rows, cols, s, color, o = {}) {
    const h = o.h || s;
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) this.cell(x + c * s, y + r * h, s, h, color(r, c), o.label ? o.label(r, c) : '', o);
    return this;
  }
  // Empty slot with diagonal hatching: padding, skipped or released storage.
  hatch(x, y, w, h, o = {}) {
    return this.rectangle(x, y, w, h, {fill: o.color || '#c3cad0', fillStyle: 'hachure', hachureGap: o.gap || 6, fillWeight: 0.7,
      hachureAngle: -45, stroke: o.stroke || '#aab3bb', strokeWidth: 0.9, roughness: 0.4});
  }
  // Offset sheets: a stack of heads, channels or codebooks.
  stack(x, y, w, h, n, o = {}) {
    const d = o.d || 6;
    for (let i = n - 1; i >= 0; i--) this.box(x + i * d, y - i * d, w, h, i ? '' : (o.label || ''), o);
    return this;
  }
  frame(x, y, w, h, o = {}) {
    const c = C[o.tone || 'gray'];
    this.rectangle(x, y, w, h, {stroke: c.b, strokeWidth: 1, strokeLineDash: o.dash === null ? undefined : (o.dash || [7, 6]), disableMultiStroke: true, roughness: 0.4, fill: o.fill});
    if (o.label) this.tag(x + 14, y + 5, o.label, {anchor: 'start', color: c.t, size: o.size || 14, bg: o.bg});
    return this;
  }

  // --- operators and connectors -----------------------------------------
  op(cx, cy, kind = '+', o = {}) {
    const r = o.r || 12, c = o.tone ? C[o.tone].b : INK;
    this.ellipse(cx, cy, 2 * r, 2 * r, {fill: '#ffffff', stroke: c, strokeWidth: 1.3, roughness: 0.4});
    const q = r * 0.5, s = {stroke: c, strokeWidth: 1.5, roughness: 0.2, disableMultiStroke: true};
    if (kind === '+') { this.line(cx - q, cy, cx + q, cy, s); this.line(cx, cy - q, cx, cy + q, s); }
    if (kind === 'x') { this.line(cx - q * 0.8, cy - q * 0.8, cx + q * 0.8, cy + q * 0.8, s); this.line(cx - q * 0.8, cy + q * 0.8, cx + q * 0.8, cy - q * 0.8, s); }
    if (kind === '.') this.ellipse(cx, cy, 5, 5, {fill: c, stroke: c, roughness: 0.2});
    return this;
  }
  // go([[x,y],...]) arrow; o.dash, o.tone, o.head === false for a plain line.
  go(points, o = {}) {
    const s = {stroke: o.tone ? C[o.tone].b : LINE, strokeWidth: o.sw || 1.3, roughness: 0.35, disableMultiStroke: true, strokeLineDash: o.dash ? (o.dash === true ? [5, 5] : o.dash) : undefined};
    return o.head === false ? this.polyline(points, s) : this.arrow(points, {...s, headSize: o.headSize || 7});
  }
  // Mutually exclusive branches: a diamond "switch", never a plus sign.
  sw(cx, cy, o = {}) {
    const r = o.r || 11, c = C[o.tone || 'pos'];
    this.shape(this.generator.polygon([[cx, cy - r], [cx + r, cy], [cx, cy + r], [cx - r, cy]], this.options({fill: c.l, stroke: c.b, roughness: 0.35})));
    return this;
  }
  // Dimension bracket below (side:'b'), above ('t'), left ('l') or right ('r').
  dim(a, b, at, label, o = {}) {
    const side = o.side || 'b', s = {stroke: '#9aa4ad', strokeWidth: 0.9, roughness: 0.2, disableMultiStroke: true}, k = 5;
    if (side === 'b' || side === 't') {
      const d = side === 'b' ? -k : k;
      this.polyline([[a, at + d], [a, at], [b, at], [b, at + d]], s);
      if (label) this.note((a + b) / 2, side === 'b' ? at + 16 : at - 7, label, o.text);
    } else {
      const d = side === 'l' ? k : -k;
      this.polyline([[at + d, a], [at, a], [at, b], [at + d, b]], s);
      if (label) this.note(side === 'l' ? at - 7 : at + 7, (a + b) / 2 + 4, label, {anchor: side === 'l' ? 'end' : 'start', ...o.text});
    }
    return this;
  }
  // Dashed guide lines from a small source edge to an enlarged panel edge.
  zoom(x1, yTop1, yBot1, x2, yTop2, yBot2, o = {}) {
    const s = {stroke: o.tone ? C[o.tone].b : '#9aa4ad', strokeWidth: 0.9, strokeLineDash: [4, 5], disableMultiStroke: true, roughness: 0.2};
    this.line(x1, yTop1, x2, yTop2, s); this.line(x1, yBot1, x2, yBot2, s);
    return this;
  }

  // --- modality glyphs --------------------------------------------------
  wave(x, cy, w, amp, o = {}) {
    const n = o.n || 26, pts = [], c = C[o.tone || 'full'].b;
    for (let i = 0; i <= n; i++) pts.push([x + w * i / n, cy + (i % 2 ? 1 : -1) * amp * (0.25 + 0.75 * Math.abs(Math.sin(i * 0.9 + (o.phase || 0)) * Math.cos(i * 0.31)))]);
    return this.polyline(pts, {stroke: c, strokeWidth: 1.3, roughness: 0.2, disableMultiStroke: true});
  }
  // Tiny landscape picture split into patches.
  image(x, y, w, h, o = {}) {
    this.rectangle(x, y, w, h, {fill: '#dbe8f4', stroke: C.full.b, strokeWidth: 1, roughness: 0.3});
    this.shape(this.generator.polygon([[x + w * .05, y + h * .95], [x + w * .38, y + h * .42], [x + w * .6, y + h * .74], [x + w * .74, y + h * .55], [x + w * .95, y + h * .95]],
      this.options({fill: C.lin.d, stroke: C.lin.b, roughness: 0.3})));
    this.ellipse(x + w * .76, y + h * .26, w * .16, w * .16, {fill: C.norm.d, stroke: C.norm.b, roughness: 0.3});
    const s = {stroke: '#ffffff', strokeWidth: 1, roughness: 0.1, disableMultiStroke: true}, n = o.patches || 0;
    for (let i = 1; i < n; i++) { this.line(x + w * i / n, y, x + w * i / n, y + h, s); this.line(x, y + h * i / n, x + w, y + h * i / n, s); }
    return this;
  }
  // Swatch legend: items = [[tone, label], ...].
  legend(x, y, items, o = {}) {
    for (const [tone, label] of items) {
      this.cell(x, y - 11, 15, 13, tone); this.note(x + 21, y, label, {anchor: 'start'});
      x += 21 + this.width_(label, 13) + (o.gap || 22);
    }
    return this;
  }
}

module.exports = {Kit, C, INK, MUTE, LINE};

// CLI: node kit.cjs <module> <fonts.json> <outDir> <record|write> [name filter]
if (require.main === module) {
  const fs = require('node:fs');
  const [mod, fontFile, outDir, mode, only] = process.argv.slice(2);
  const figures = require(path.resolve(mod));
  const bundle = JSON.parse(fs.readFileSync(fontFile, 'utf8'));
  const report = {};
  for (const [name, f] of Object.entries(figures)) {
    if (only && !name.includes(only)) continue;
    const fonts = mode === 'record' ? bundle : JSON.parse(fs.readFileSync(path.join(outDir, name.replaceAll('/', '__') + '.fonts.json'), 'utf8'));
    const k = new Kit({width: f.w || 1000, height: f.h, fonts, seed: f.seed || 801, record: mode === 'record'});
    f.draw(k, {C, INK, MUTE, LINE});
    const visible = k.labels.join('');
    report[name] = {chars: visible.replace(/\s/g, '').length, labels: k.labels.length, warnings: k.warnings,
      text: k.labels.join('\n') + '\n' + f.title + '\n' + f.desc};
    if (mode === 'write') {
      const svg = k.render({title: f.title, description: f.desc}).replace(/(<\/defs>\n<rect )/, '$1rx="12" ');
      fs.writeFileSync(path.join(outDir, name.replaceAll('/', '__') + '.svg'), svg);
    }
  }
  process.stdout.write(JSON.stringify(report));
}
