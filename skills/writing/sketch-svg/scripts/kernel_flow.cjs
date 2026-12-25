'use strict';
const {C} = require('./kit.cjs');
// Shared layout for "one kernel call" figures (canvas height 456): how the work is cut (left), what one
// program does from its first read to its last write (right). Spec passed to flow(k, spec):
//   title, count: [formula, result]
//   cut(k)          draws the cut inside x 34-276, y 96-345; returns the [x, y] of the highlighted piece
//   before, after   steps outside the loop: [kind, name, shape]
//   loop            [loop label, steps]
// kind: r = read memory, c = compute in registers, w = write memory. Up to 5 loop steps fit.
const TONE = {r: 'out', c: 'full', w: 'lin'};

function chain(k, x0, x1, y, h, items, o = {}) {
  const gap = o.gap ?? 16, w = Math.min(o.maxW || 128, (x1 - x0 - gap * (items.length - 1)) / items.length);
  const pos = [];
  items.forEach(([kind, name, shape], i) => {
    const x = x0 + i * (w + gap);
    k.box(x, y, w, h, shape ? [name, shape] : name, {tone: TONE[kind], size: 14, size2: 12.5});
    if (i) k.go([[x - gap + 1, y + h / 2], [x - 2, y + h / 2]], {headSize: 5});
    pos.push(x + w / 2);
  });
  return pos;
}

function flow(k, s) {
  k.title(s.title);
  k.frame(24, 62, 262, 344, {label: '怎样切任务', tone: 'pos'});
  const [hx, hy] = s.cut(k);
  k.t(155, 366, s.count[0], {size: 13.5}); k.t(155, 390, s.count[1], {size: 16, color: '#4a3a6b'});
  k.frame(316, 62, 660, 344, {label: '一个 Program 的全过程', tone: 'gray'});
  k.go([[hx, hy], [300, hy], [300, 116], [332, 116]], {tone: 'pos', dash: true});
  const a = chain(k, 336, 956, 92, 48, s.before);
  k.frame(330, 178, 632, 104, {tone: 'ffn'}); k.tag(948, 183, s.loop[0], {anchor: 'end', size: 14, color: C.ffn.t});
  const b = chain(k, 342, 950, 206, 56, s.loop[1], {gap: 14});
  const from = a[a.length - 1];
  k.go(from === a[0] ? [[a[0], 142], [a[0], 204]] : [[from, 142], [from, 160], [b[0], 160], [b[0], 204]]);
  const c = chain(k, 336, 956, 326, 48, s.after);
  const last = b[b.length - 1];
  k.go([[last, 264], [last, 304], [c[0], 304], [c[0], 324]]);
  k.legend(330, 436, [['out-', '读内存'], ['full-', '寄存器内计算'], ['lin-', '写内存']]);
}

module.exports = {flow};
