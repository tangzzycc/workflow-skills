'use strict';
// Sources of the bundled exemplars. Rebuild with:
//   python3 scripts/build_figures.py assets/examples/figures.cjs --out assets/examples
// A module elsewhere does not need this require: draw(k, {C, INK, MUTE, LINE}) receives the palette.
const {C, INK} = require('../../scripts/kit.cjs');
const {flow} = require('../../scripts/kernel_flow.cjs');

const AXIS = {stroke: '#9aa4ad', strokeWidth: 0.9, roughness: 0.2, disableMultiStroke: true};

// AIE2P array: row 0 shim at the bottom, row 1 MemTile, rows 2-5 compute. color(row, col) -> tone.
function array(k, x, y, s, color, label) {
  for (let r = 5; r >= 0; r--) for (let c = 0; c < 8; c++) {
    k.cell(x + c * s, y + (5 - r) * s, s - 2, s - 2, color(r, c), label ? label(r, c) : '', {size: 12});
  }
}
// A document-like sheet for a build artifact.
function sheet(k, x, y, w, h, tone, label) {
  const c = C[tone], f = 12;
  k.shape(k.generator.polygon([[x, y], [x + w - f, y], [x + w, y + f], [x + w, y + h], [x, y + h]], k.options({fill: c.l, stroke: c.b, roughness: 0.4})));
  k.polyline([[x + w - f, y], [x + w - f, y + f], [x + w, y + f]], {stroke: c.b, strokeWidth: 1, roughness: 0.2, disableMultiStroke: true});
  k.t(x + w / 2, y + h / 2 + 5, label, {color: c.t});
}
// A bar on a time lane.
const bar = (k, x, y, w, h, tone, label, o = {}) => k.box(x, y, w, h, label, {tone, solid: true, size: 13.5, rough: {roughness: 0.35}, ...o});
const FLAT = {rough: {roughness: 0.3}};

module.exports = {
  'whole-network': {
    h: 720, seed: 1103,
    title: 'Qwen3-32B 整网架构',
    desc: '左侧为 64 层同构堆叠；右侧展开单层：Pre-RMSNorm、64 个 Q 头与 8 个 KV 头、逐头 QK-Norm、RoPE、KV Cache、因果注意力、W_O 与 SwiGLU。第一条残差从层输入接到第一个加号，第二条残差从第一个加号的输出接到第二个加号。',
    draw(k) {
      k.title('Qwen3-32B 整网');
      // whole network: 64 identical slabs, one opened
      const X = 60, W = 120;
      k.box(X, 58, W, 32, 'Embedding');
      k.go([[X + W / 2, 92], [X + W / 2, 110]]);
      k.cells(X, 114, 64, W, 7, {vertical: true, color: i => i === 22 ? 'out' : 'full'});
      k.note(X - 10, 124, '0', {anchor: 'end'}); k.note(X - 10, 561, '63', {anchor: 'end'});
      k.go([[X + W / 2, 566], [X + W / 2, 584]]);
      k.strip(X, 588, W, 'Final RMSNorm');
      k.go([[X + W / 2, 611], [X + W / 2, 628]]);
      k.box(X, 632, W, 34, 'LM Head', {tone: 'out', solid: true});
      k.zoom(X + W, 268, 275, 232, 52, 700);
      k.frame(232, 52, 700, 648, {label: 'Decoder Layer × 64', tone: 'full'});

      // attention sub-layer
      const m = 520, rail = 268;
      k.go([[m, 60], [m, 90]]);
      k.go([[m, 74], [rail, 74], [rail, 436], [m - 14, 436]]);
      k.t(810, 83, 'GQA 分组查询注意力', {anchor: 'end', color: C.full.t});
      k.strip(320, 92, 490, 'Input RMSNorm');
      k.go([[456, 114], [456, 134]]); k.go([[656, 114], [656, 134]]); k.go([[766, 114], [766, 134]]);
      k.cells(320, 138, 64, 4.25, 28, {tone: 'full', stroke: '#ffffff'});
      k.cells(639, 138, 8, 4.25, 28, {tone: 'lin'});
      k.cells(749, 138, 8, 4.25, 28, {tone: 'ffn'});
      k.t(312, 157, '64 Q', {anchor: 'end'}); k.t(631, 157, '8 K', {anchor: 'end'}); k.t(741, 157, '8 V', {anchor: 'end'});
      k.go([[456, 168], [456, 182]]); k.go([[656, 168], [656, 182]]);
      k.strip(320, 184, 272, 'Q-RMSNorm'); k.strip(620, 184, 72, 'K-Norm');
      k.go([[456, 206], [456, 216]]); k.go([[656, 206], [656, 216]]);
      k.strip(320, 218, 272, 'RoPE', {tone: 'pos'}); k.strip(620, 218, 72, 'RoPE', {tone: 'pos'});
      // KV cache: history tokens plus the one appended now
      k.go([[656, 240], [656, 256]]); k.go([[766, 168], [766, 256]]);
      k.cells(616, 258, 8, 10, 24, {color: i => i === 7 ? 'out' : 'lin-'});
      k.cells(726, 258, 8, 10, 24, {color: i => i === 7 ? 'out' : 'ffn-'});
      k.t(822, 275, 'KV Cache', {anchor: 'start', color: C.lin.t});
      k.go([[656, 284], [656, 296]]); k.go([[766, 284], [766, 328]]);
      k.grid(612, 298, 8, 8, 11, (r, c) => c <= r ? 'full' : null);
      k.go([[456, 240], [456, 342], [608, 342]]);
      k.note(604, 333, 'Causal Mask', {anchor: 'end'}); k.note(604, 361, 'Softmax', {anchor: 'end'});
      k.go([[702, 342], [752, 342]]);
      k.op(766, 342, 'x');
      k.go([[766, 356], [766, 400], [604, 400]]);
      k.trapH(440, 400, 22, 32, 160, '', {tone: 'full'}); k.m(m, 405, 'W', {sub: 'O', color: '#ffffff'});
      k.go([[m, 415], [m, 422]], {headSize: 5});
      k.op(m, 436, '+');

      // FFN sub-layer: residual restarts from the first sum
      k.go([[m, 450], [m, 484]]);
      k.go([[m, 464], [rail, 464], [rail, 672], [m - 14, 672]]);
      k.t(720, 477, 'SwiGLU FFN', {anchor: 'end', color: C.ffn.t});
      k.strip(320, 486, 400, 'Post-Attention RMSNorm');
      k.go([[410, 508], [410, 522]]); k.go([[630, 508], [630, 522]]);
      k.trapV(410, 524, 40, 200, 40, 'Gate · SiLU'); k.trapV(630, 524, 40, 200, 40, 'Up');
      k.go([[410, 566], [410, 586], [m - 14, 586]]); k.go([[630, 566], [630, 586], [m + 14, 586]]);
      k.op(m, 586, '.');
      k.go([[m, 600], [m, 610]], {headSize: 5});
      k.trapV(m, 612, 200, 40, 38, 'Down');
      k.go([[m, 651], [m, 658]], {headSize: 5});
      k.op(m, 672, '+');
      k.go([[m, 686], [m, 712]]);
      k.note(745, 536, 'H = 5120', {anchor: 'start'}); k.note(745, 564, 'I = 25600', {anchor: 'start'});
      k.tag(rail, 262, '残差'); k.tag(rail, 572, '残差');
    },
  },
  'system-architecture': {
    h: 520, seed: 3101,
    title: 'FastFlowLM 的分层与三件产物',
    desc: '请求从三种协议进入，经过容量为 10 的协调器队列、一次 run_chat_turn、两个模型驻留槽和默认 8 个前缀快照，再跨过 causal_lm 虚表与 flm_state_api 两种接口进入引擎库；引擎持有 KV、权重和激活 BO，通过 XRT 或 HRX 提交到 8 列 NPU 阵列。model.q4nx、engine .so 和 xclbin 分别进入 BO、引擎和阵列。',
    draw(k) {
      k.title('分层与三件产物');
      k.frame(28, 58, 944, 128, {label: 'flm 进程', tone: 'full'});
      ['Chat', 'Responses', 'Messages'].forEach((s, i) => {
        k.box(46, 76 + i * 34, 96, 27, s, {tone: 'full', size: 13.5});
        k.go([[144, 90 + i * 34], [168, 90 + i * 34], [168, 123], [190, 123]], {head: i === 1});
      });
      k.cells(194, 110, 10, 15, 26, {color: i => i > 6 ? 'pos' : null});
      k.t(269, 99, '协调器队列', {color: C.pos.t}); k.note(269, 157, 'q = 10');
      k.go([[348, 123], [372, 123]]);
      k.box(376, 104, 128, 38, 'run_chat_turn', {tone: 'full', solid: true});
      k.go([[508, 123], [534, 123]]);
      k.box(538, 82, 110, 34, '槽 0 · NPU', {tone: 'lin', solid: true}); k.box(538, 130, 110, 34, '槽 1 · GPU', {tone: 'lin', dash: [5, 4]});
      k.go([[652, 99], [716, 99], [716, 116], [752, 116]]);
      k.cells(756, 104, 8, 22, 28, {color: i => i === 0 ? 'lin' : i < 4 ? 'lin-' : null});
      k.t(844, 93, '前缀快照 × 8', {color: C.lin.t});
      // the two interfaces crossing the library boundary
      k.line(290, 214, 972, 214, {stroke: C.out.b, strokeWidth: 1.2, strokeLineDash: [7, 6], disableMultiStroke: true, roughness: 0.2});
      k.go([[593, 188], [593, 246]], {tone: 'out'}); k.go([[844, 136], [844, 246]], {tone: 'out'});
      k.tag(593, 219, 'causal_lm 虚表', {color: C.out.t, size: 14}); k.tag(844, 219, 'flm_state_api', {color: C.out.t, size: 14});
      k.frame(290, 250, 682, 98, {label: 'libgemma4e_npu.so', tone: 'ffn'});
      k.box(312, 280, 132, 44, 'npu_sequence', {tone: 'pos'});
      k.box(478, 276, 210, 52, '权重 BO', {tone: 'ffn', solid: true});
      k.box(700, 276, 176, 52, 'KV BO', {tone: 'lin', solid: true}); k.box(888, 276, 34, 52, 'x', {tone: 'full', solid: true});
      k.go([[378, 326], [378, 400]]); k.go([[760, 330], [760, 368]]); k.go([[790, 368], [790, 330]]);
      k.box(312, 404, 132, 38, 'XRT / HRX', {tone: 'gray', solid: true});
      k.go([[448, 423], [654, 423]]); k.tag(550, 428, 'TXN', {size: 14});
      array(k, 660, 372, 22, r => r === 0 ? 'gray' : r === 1 ? 'norm' : 'full');
      k.note(850, 418, 'Compute', {anchor: 'start'}); k.note(850, 475, 'MemTile', {anchor: 'start'}); k.note(850, 497, 'Shim', {anchor: 'start'});
      // artifacts
      sheet(k, 46, 236, 126, 46, 'ffn', 'model.q4nx'); sheet(k, 46, 318, 126, 46, 'pos', 'engine .so'); sheet(k, 46, 452, 126, 46, 'full', '*.xclbin');
      k.go([[176, 259], [240, 259], [240, 240], [560, 240], [560, 272]], {tone: 'ffn', dash: true});
      k.go([[176, 341], [240, 341], [240, 302], [286, 302]], {tone: 'pos', dash: true});
      k.go([[176, 475], [654, 475]], {tone: 'full', dash: true});
    },
  },
  'lock-order-timeline': {
    h: 412, seed: 3257,
    title: 'RTP 写入与锁置位的次序',
    desc: '上：TXN 先写本层参数再把锁 6 置为 1，核心取得锁后读到第 n 层参数；下一次写入在第 n 层输出完成之后。下：先置锁后写参数，核心可能在两次写入之间读到第 n-1 层的参数。',
    draw(k) {
      k.title('先写参数，后置锁');
      const X = 128;
      const part = (y, ok) => {
        ['TXN', '锁 6', '核心'].forEach((s, i) => { k.t(X - 16, y + 20 + i * 44, s, {anchor: 'end'}); k.line(X, y + 32 + i * 44, 964, y + 32 + i * 44, AXIS); });
        const w1 = X + 60, w2 = X + 150;
        bar(k, ok ? w1 : w2, y + 4, 74, 26, 'full', 'RTP n'); bar(k, ok ? w2 : w1, y + 4, 74, 26, 'pos', '锁 = 1');
        const up = (ok ? w2 : w1) + 74, ac = up + 44;
        k.polyline([[X, y + 74], [up, y + 74], [up, y + 54], [ac, y + 54], [ac, y + 74], [964, y + 74]], {stroke: C.pos.b, strokeWidth: 1.8, roughness: 0.2, disableMultiStroke: true});
        k.note(up - 6, y + 61, '1', {anchor: 'end'});
        k.hatch(X, y + 94, ac - X, 24);
        return ac;
      };
      let y = 62, a = part(y, true);
      bar(k, a, y + 92, 58, 26, 'full', '读 n'); bar(k, a + 60, y + 92, 300, 26, 'swa', '第 n 层');
      k.go([[a + 362, y + 90], [a + 362, y + 32]], {tone: 'lin'}); k.t(a + 354, y + 66, '输出令牌', {anchor: 'end', color: C.lin.t});
      bar(k, a + 368, y + 4, 90, 26, 'ffn', 'RTP n + 1');
      y = 240; a = part(y, false);
      bar(k, a, y + 92, 78, 26, 'out', '读 n - 1'); bar(k, a + 80, y + 92, 280, 26, 'out', '用旧参数计算');
      k.t(a + 240, y + 23, '写入已晚', {anchor: 'start', color: C.out.t}); k.go([[a + 232, y + 18], [X + 232, y + 18]], {tone: 'out'});
      k.note(964, 392, '斜线：阻塞在 acquire', {anchor: 'end'});
    },
  },
  'memory-layout': {
    h: 452, seed: 3217,
    title: 'Octave slot 的字节布局',
    desc: '上部按同一比例比较头维 256 时每个 token、每个 KV 头的字节数：FP16 为 1024，FP8 为 512，k3v4 为 248，k3v3 为 216，compact 为 196。下部放大三种 slot：块布局的 K 含 32 字节 4 bit 码和 72 字节 3 bit 码，compact 的 K 为 96 字节 3 bit 码，V 为 96 或 128 字节，末尾是 FP16 缩放系数和对齐填充。',
    draw(k) {
      k.title('一个 slot 有多少字节');
      const x = 150, s0 = 0.78;
      [['FP16', 1024, 'gray'], ['FP8', 512, 'gray'], ['octave_k3v3', 216, 'out']].forEach(([n, b, t], i) => {
        const y = 66 + i * 34; k.t(x - 12, y + 18, n, {anchor: 'end', size: 13.5}); k.box(x, y, b * s0, 26, '', {tone: t, solid: true, ...FLAT}); k.t(x + b * s0 + (b > 1000 ? -34 : 30), y + 18, `${b} B`, {size: 13.5, color: b > 1000 ? '#ffffff' : INK});
      });
      const s = 3.2, slot = (y, name, parts, total) => {
        k.t(x - 12, y + 25, name, {anchor: 'end', size: 13.5}); let px = x;
        for (const [n, tone, label, solid] of parts) {
          if (tone === 'pad') k.hatch(px, y, n * s, 40); else k.box(px, y, n * s, 40, label, {tone, solid, size: 13, ...FLAT});
          px += n * s;
        }
        k.t(px + 12, y + 25, `${total}`, {anchor: 'start', size: 13.5});
      };
      const y0 = 206;
      slot(y0, 'k3v4', [[32, 'full', 'K 4 bit', true], [72, 'lin', 'K 3 bit：3 × 64 维', true], [128, 'ffn', 'V 4 bit：256 维', true], [10, 'pos', '', true], [6, 'pad']], 248);
      slot(y0 + 64, 'k3v3', [[32, 'full', 'K 4 bit', true], [72, 'lin', 'K 3 bit：3 × 64 维', true], [96, 'ffn', 'V 3 bit：256 维', true], [10, 'pos', '', true], [6, 'pad']], 216);
      slot(y0 + 128, 'k3v3_compact', [[96, 'lin', 'K 3 bit', true], [96, 'ffn', 'V 3 bit', true], [4, 'pos', '', true]], 196);
      const marks = (y, list) => list.forEach(b => k.note(x + b * s, y, String(b), {size: 12}));
      marks(y0 - 6, [0, 32, 104, 232]); marks(y0 + 58, [0, 32, 104, 200]); marks(y0 + 122, [0, 96, 192]);
      k.legend(x, y0 + 210, [['full', 'RoPE 维，4 bit'], ['lin', '3 bit 码'], ['ffn', 'V'], ['pos', '缩放系数']]); k.hatch(x + 392, y0 + 199, 15, 13); k.note(x + 413, y0 + 210, '对齐填充', {anchor: 'start'});
    },
  },

  'kernel-flow': {
    h: 456, seed: 8560,
    title: '一次 GDN Decode 调用的计算流',
    desc: '以 4 个序列、每条 32 列为例。左侧：每个头的 128×128 状态沿 V 方向切成 4 条，4 个序列乘 32 个头乘 4 条得到 512 个 Program。右侧：一个 Program 先读自己那条状态，循环内读 q、k、v，依次衰减、检索、更新并写输出，循环结束后写回状态。',
    draw(k) {
      flow(k, {
        title: '512 个 Program，各管一条状态',
        cut(q) {
          for (let d = 2; d > 0; d--) q.box(74 + d * 12, 124 - d * 12, 136, 136, '', {tone: 'full'});
          q.cells(74, 124, 4, 34, 136, {color: i => i === 1 ? 'full' : 'full-'});
          q.dim(124, 260, 66, 'K', {side: 'l'}); q.dim(74, 210, 270, 'V = 128，切 4 条'); q.note(155, 322, '每个头一张 H');
          return [142, 200];
        },
        count: ['4 序列 × 32 头 × 4 条', '= 512 个'],
        before: [['r', '读状态 H', '128 × 32']],
        loop: ['循环 T 步，Decode 只有 1 步', [['r', '读 q k v', 'g β'], ['c', '衰减 H', '128 × 32'], ['c', '检索 δ', '32'], ['c', '更新 H', '128 × 32'], ['w', '读出 o', '32']]],
        after: [['w', '写回 H', '128 × 32']],
      });
    },
  },
};
