// 言葉のイメージを3Dの模型にする（クイズのスタジオで主人公の横に浮かぶ）。
// makeProp(key, word) → { g: THREE.Group（高さ約0.8・底が y=0）, anim(t) }
// key は Python 側（shorts/render3d.py の PROP_OF_EMOJI）が問題文から選ぶ。word は巻物や画面に書く言葉。
import * as THREE from './three.module.min.js';

const JP = '"Noto Sans CJK JP","Noto Sans JP",sans-serif';
const M = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.45, ...o });
const GOLD = () => M(0xffc83d, { metalness: 0.85, roughness: 0.25 });
const GLOW = (c, k = 1.6) => M(c, { emissive: c, emissiveIntensity: k });

function part(g, geo, mat, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) {
  const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.rotation.set(rx, ry, rz);
  m.castShadow = true; m.receiveShadow = true; g.add(m); return m;
}
function tex(w, h, draw) {
  const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
// 言葉を大きく書く（長さに合わせて文字を小さく）
function writeWord(g, word, w, h, color = '#222', vertical = false, maxPx = 200) {
  if (!word) return;
  g.fillStyle = color; g.textAlign = 'center'; g.textBaseline = 'middle';
  if (vertical) {
    const n = [...word].length, size = Math.min(maxPx, (h * 0.85) / n, w * 0.6);
    g.font = `900 ${size}px ${JP}`;
    [...word].forEach((ch, i) => g.fillText(ch, w / 2, h / 2 + (i - (n - 1) / 2) * size));
  } else {
    let size = maxPx; g.font = `900 ${size}px ${JP}`;
    while (g.measureText(word).width > w * 0.86 && size > 20) { size -= 4; g.font = `900 ${size}px ${JP}`; }
    g.fillText(word, w / 2, h / 2);
  }
}
function sprite(char, color, size = 0.22) {
  const t = tex(128, 128, (g, w, h) => { g.font = `900 110px ${JP}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = color; g.fillText(char, w / 2, h / 2 + 6); });
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false })); s.scale.set(size, size, size); return s;
}
function lathe(points, mat, seg = 48) {
  return new THREE.Mesh(new THREE.LatheGeometry(points.map(([x, y]) => new THREE.Vector2(x, y)), seg), mat);
}
function steam(g, n, x, y, z, r = 0.12) {
  const st = [];
  const t = tex(64, 64, (c, w, h) => { const gr = c.createRadialGradient(32, 32, 2, 32, 32, 30); gr.addColorStop(0, 'rgba(255,255,255,0.8)'); gr.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = gr; c.fillRect(0, 0, w, h); });
  for (let i = 0; i < n; i++) { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false })); g.add(s); st.push(s); }
  return (time) => st.forEach((s, i) => {
    const k = ((time * 0.45 + i / n) % 1);
    s.position.set(x + Math.sin(k * 6 + i) * r * 0.6, y + k * 0.7, z); const sc = 0.12 + k * 0.25; s.scale.set(sc, sc, sc); s.material.opacity = Math.sin(k * Math.PI) * 0.7;
  });
}
function shape(pts) { const s = new THREE.Shape(); s.moveTo(...pts[0]); for (const p of pts.slice(1)) s.lineTo(...p); return s; }
function heartShape() {
  const s = new THREE.Shape(); s.moveTo(0, -0.45);
  s.bezierCurveTo(-0.15, -0.3, -0.5, -0.1, -0.5, 0.15); s.bezierCurveTo(-0.5, 0.42, -0.2, 0.5, 0, 0.3);
  s.bezierCurveTo(0.2, 0.5, 0.5, 0.42, 0.5, 0.15); s.bezierCurveTo(0.5, -0.1, 0.15, -0.3, 0, -0.45); return s;
}
function starShape(n = 5, R = 0.5, r = 0.22) {
  const pts = []; for (let i = 0; i < n * 2; i++) { const a = Math.PI / 2 + (i * Math.PI) / n, q = i % 2 ? r : R; pts.push([Math.cos(a) * q, Math.sin(a) * q]); }
  return shape(pts);
}
const ext = (s, depth = 0.15) => new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: true, bevelSize: 0.03, bevelThickness: 0.03, bevelSegments: 4 });

// ------------------------------------------------------------------ 模型
const B = {
  scroll(g, word) { // 憲法・条約・宣言
    const paper = tex(400, 560, (c, w, h) => {
      c.fillStyle = '#f6ecd0'; c.fillRect(0, 0, w, h);
      c.strokeStyle = 'rgba(120,90,40,0.25)'; c.lineWidth = 3; for (let x = 30; x < w; x += 46) { c.beginPath(); c.moveTo(x, 30); c.lineTo(x, h - 30); c.stroke(); }
      writeWord(c, word || '宣言', w, h * 0.8, '#2a1b10', true, 150);
      c.fillStyle = '#c8272d'; c.fillRect(w * 0.1, h * 0.8, 70, 70); c.fillStyle = '#fff'; c.font = `900 44px ${JP}`; c.fillText('印', w * 0.1 + 35, h * 0.8 + 37);
    });
    part(g, new THREE.PlaneGeometry(0.75, 1.0), M(0xffffff, { map: paper, side: THREE.DoubleSide, roughness: 0.9 }), 0, 0.6);
    for (const y of [1.1, 0.1]) {
      part(g, new THREE.CylinderGeometry(0.045, 0.045, 0.9, 20), M(0x6b3b1f), 0, y, 0, 0, 0, Math.PI / 2);
      for (const x of [-0.47, 0.47]) part(g, new THREE.SphereGeometry(0.06, 16, 12), GOLD(), x, y, 0);
    }
  },
  mic(g) { // 歌・紅白
    part(g, new THREE.CylinderGeometry(0.28, 0.3, 0.05, 40), M(0x222228, { metalness: 0.6 }), 0, 0.025);
    part(g, new THREE.CylinderGeometry(0.02, 0.02, 1.0, 12), M(0x888890, { metalness: 0.9, roughness: 0.2 }), 0, 0.5);
    const head = new THREE.Group(); head.position.set(0, 1.05, 0); head.rotation.x = 0.35; g.add(head);
    part(head, new THREE.CylinderGeometry(0.07, 0.05, 0.3, 24), M(0x1d1d22, { metalness: 0.5 }), 0, 0);
    part(head, new THREE.SphereGeometry(0.13, 24, 18), M(0xd8dade, { metalness: 0.9, roughness: 0.35, wireframe: false }), 0, 0.2);
    part(head, new THREE.TorusGeometry(0.12, 0.015, 8, 30), GLOW(0xff4fa3), 0, 0.13, 0, Math.PI / 2);
    const notes = ['♪', '♫', '♪'].map((n, i) => { const s = sprite(n, ['#ff4fa3', '#41d9ff', '#ffd60a'][i], 0.25); g.add(s); return s; });
    return (t) => notes.forEach((s, i) => { const k = (t * 0.35 + i / 3) % 1; s.position.set(Math.sin(k * 7 + i * 2) * 0.35, 0.9 + k * 0.6, 0.1); s.material.opacity = Math.sin(k * Math.PI); });
  },
  note(g) {
    const m = M(0x7b5cff, { metalness: 0.3, roughness: 0.3, emissive: 0x2a1060, emissiveIntensity: 0.4 });
    for (const x of [-0.25, 0.25]) { part(g, new THREE.SphereGeometry(0.15, 24, 18), m, x, 0.15, 0).scale.set(1.3, 0.9, 0.8); part(g, new THREE.CylinderGeometry(0.03, 0.03, 0.8, 12), m, x + 0.17, 0.55, 0); }
    part(g, new THREE.BoxGeometry(0.56, 0.1, 0.06), m, 0, 0.92, 0, 0, 0, -0.1);
  },
  crown(g) { // 天皇・王
    part(g, new THREE.BoxGeometry(0.9, 0.14, 0.9), M(0xb3122e, { roughness: 0.8 }), 0, 0.07);
    for (const s of [[-0.45, -0.45], [0.45, -0.45], [-0.45, 0.45], [0.45, 0.45]]) part(g, new THREE.SphereGeometry(0.05, 10, 8), GOLD(), s[0], 0.12, s[1]);
    part(g, new THREE.CylinderGeometry(0.34, 0.32, 0.26, 40, 1, true), M(0xffc83d, { metalness: 0.9, roughness: 0.2, side: THREE.DoubleSide }), 0, 0.3);
    part(g, new THREE.TorusGeometry(0.33, 0.035, 10, 40), GOLD(), 0, 0.18, 0, Math.PI / 2);
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2; const x = Math.cos(a) * 0.33, z = Math.sin(a) * 0.33;
      part(g, new THREE.ConeGeometry(0.08, 0.26, 4), GOLD(), x, 0.55, z);
      part(g, new THREE.SphereGeometry(0.04, 12, 10), M(0xffffff, { metalness: 0.2, roughness: 0.1 }), x, 0.7, z);
      part(g, new THREE.OctahedronGeometry(0.045), M([0xe0115f, 0x1f75fe, 0x00a86b][i % 3], { roughness: 0.1, metalness: 0.2 }), Math.cos(a) * 0.35, 0.3, Math.sin(a) * 0.35);
    }
  },
  hardhat(g) { // 勤労・労働
    part(g, new THREE.BoxGeometry(0.9, 0.3, 0.5), M(0xb07a45, { roughness: 0.8 }), 0, 0.15);
    const hat = new THREE.Group(); hat.position.y = 0.3; g.add(hat);
    part(hat, new THREE.SphereGeometry(0.3, 40, 20, 0, Math.PI * 2, 0, Math.PI / 2), M(0xffc400, { roughness: 0.3 }), 0, 0.02);
    part(hat, new THREE.CylinderGeometry(0.38, 0.38, 0.03, 40), M(0xffc400, { roughness: 0.3 }), 0.04, 0.02);
    part(hat, new THREE.BoxGeometry(0.06, 0.08, 0.6), M(0xffc400, { roughness: 0.3 }), 0, 0.28, 0, 0, 0, 0).scale.set(1, 1, 0.95);
    part(hat, new THREE.BoxGeometry(0.18, 0.08, 0.01), M(0x1aa34a), 0, 0.14, 0.29);
    const ham = new THREE.Group(); ham.position.set(0.38, 0.3, 0.1); ham.rotation.z = -0.5; g.add(ham);
    part(ham, new THREE.CylinderGeometry(0.03, 0.03, 0.55, 12), M(0x8b5a2b), 0, 0.27);
    part(ham, new THREE.BoxGeometry(0.22, 0.08, 0.08), M(0x777a80, { metalness: 0.8, roughness: 0.3 }), 0, 0.55);
  },
  tv(g, word) { // テレビ・放送・ラジオ
    part(g, new THREE.BoxGeometry(0.9, 0.68, 0.55), M(0x8a5a35, { roughness: 0.6 }), 0, 0.45);
    for (const x of [-0.35, 0.35]) part(g, new THREE.CylinderGeometry(0.025, 0.02, 0.12, 8), M(0x222222), x, 0.06, 0.15);
    const scr = tex(512, 384, (c, w, h) => {
      const cols = ['#fff', '#ff0', '#0ff', '#0f0', '#f0f', '#f00', '#00f'];
      cols.forEach((col, i) => { c.fillStyle = col; c.fillRect((i * w) / 7, 0, w / 7 + 1, h); });
      if (word) { c.fillStyle = 'rgba(0,0,0,0.65)'; c.fillRect(0, h * 0.3, w, h * 0.4); writeWord(c, word, w, h, '#fff', false, 120); }
    });
    const s = part(g, new THREE.PlaneGeometry(0.62, 0.48), new THREE.MeshBasicMaterial({ map: scr }), -0.08, 0.46, 0.276);
    for (const y of [0.6, 0.45]) part(g, new THREE.CylinderGeometry(0.035, 0.035, 0.03, 16), M(0xdddddd, { metalness: 0.7 }), 0.36, y, 0.28, Math.PI / 2);
    for (const r of [0.5, -0.5]) part(g, new THREE.CylinderGeometry(0.01, 0.01, 0.5, 8), M(0xaaaaaa, { metalness: 0.9 }), 0, 0.98, 0, 0, 0, r).position.x = -r * 0.25;
    return (t) => { s.material.color.setScalar(0.85 + 0.15 * Math.sin(t * 30)); };
  },
  train(g) { // 鉄道・新幹線
    const body = M(0xf4f6fa, { roughness: 0.25, metalness: 0.2 }), blue = M(0x1d4ed8);
    part(g, new THREE.BoxGeometry(1.4, 0.05, 0.5), M(0x555555, { metalness: 0.6 }), 0, 0.025);
    part(g, new THREE.CapsuleGeometry(0.2, 1.0, 10, 24), body, -0.05, 0.3, 0, 0, 0, Math.PI / 2);
    part(g, new THREE.SphereGeometry(0.2, 24, 18), body, 0.55, 0.28, 0).scale.set(2.2, 0.85, 1);
    part(g, new THREE.BoxGeometry(1.5, 0.04, 0.41), blue, 0.05, 0.22, 0);
    for (let i = 0; i < 6; i++) part(g, new THREE.BoxGeometry(0.1, 0.07, 0.41), M(0x1b2340, { roughness: 0.1 }), -0.5 + i * 0.16, 0.38, 0);
    part(g, new THREE.SphereGeometry(0.11, 16, 12), M(0x1b2340, { roughness: 0.1 }), 0.62, 0.36, 0).scale.set(1.6, 0.6, 1.5);
    for (const x of [-0.45, 0.35]) for (const z of [-0.17, 0.17]) part(g, new THREE.CylinderGeometry(0.07, 0.07, 0.04, 20), M(0x222222), x, 0.1, z, Math.PI / 2);
  },
  plane(g) { // 飛行機・航空
    const w = M(0xf3f5f9, { roughness: 0.3 }), r = M(0xd7263d);
    const body = new THREE.Group(); body.position.y = 0.45; g.add(body);
    part(body, new THREE.CapsuleGeometry(0.13, 1.0, 10, 24), w, 0, 0, 0, 0, 0, Math.PI / 2);
    part(body, new THREE.BoxGeometry(0.35, 0.03, 1.3), w, 0.05, -0.02, 0);
    part(body, new THREE.BoxGeometry(0.2, 0.3, 0.03), r, -0.55, 0.18, 0);
    part(body, new THREE.BoxGeometry(0.15, 0.03, 0.45), w, -0.55, 0.03, 0);
    for (const z of [-0.35, 0.35]) part(body, new THREE.CylinderGeometry(0.06, 0.06, 0.22, 16), M(0x9aa3b5, { metalness: 0.7 }), 0.08, -0.08, z, 0, 0, Math.PI / 2);
    part(body, new THREE.BoxGeometry(0.06, 0.06, 0.2), M(0x1b2340, { roughness: 0.1 }), 0.6, 0.06, 0);
    part(body, new THREE.BoxGeometry(1.0, 0.03, 0.02), r, 0, 0, 0.13);
    return (t) => { body.rotation.x = Math.sin(t * 1.2) * 0.25; body.position.y = 0.45 + Math.sin(t * 1.5) * 0.05; };
  },
  rocket(g) { // 宇宙・ロケット・衛星
    const w = M(0xf3f5f9, { roughness: 0.3 }), r = M(0xe63946);
    part(g, new THREE.CylinderGeometry(0.16, 0.16, 0.6, 32), w, 0, 0.55);
    part(g, new THREE.ConeGeometry(0.16, 0.3, 32), r, 0, 1.0);
    part(g, new THREE.TorusGeometry(0.07, 0.02, 8, 24), M(0x777, { metalness: 0.8 }), 0, 0.7, 0.155);
    part(g, new THREE.CircleGeometry(0.07, 24), GLOW(0x6ec6ff, 0.8), 0, 0.7, 0.16);
    for (let i = 0; i < 3; i++) { const a = (i / 3) * Math.PI * 2; part(g, new THREE.BoxGeometry(0.02, 0.22, 0.16), r, Math.cos(a) * 0.17, 0.33, Math.sin(a) * 0.17, 0, -a, 0); }
    const fl = part(g, new THREE.ConeGeometry(0.12, 0.35, 20), GLOW(0xff9f1c, 2.5), 0, 0.08, 0, Math.PI);
    const fl2 = part(g, new THREE.ConeGeometry(0.07, 0.22, 20), GLOW(0xfff3b0, 3), 0, 0.12, 0, Math.PI);
    return (t) => { const k = 1 + 0.25 * Math.sin(t * 40) + 0.1 * Math.sin(t * 23); fl.scale.set(1, k, 1); fl2.scale.set(1, k * 1.1, 1); };
  },
  ship(g) { // 船・港
    const sea = part(g, new THREE.CylinderGeometry(0.6, 0.6, 0.06, 48), M(0x2f7bd8, { roughness: 0.15, metalness: 0.1, transparent: true, opacity: 0.85 }), 0, 0.03);
    const s = new THREE.Group(); g.add(s);
    const hull = new THREE.Shape(); hull.moveTo(-0.55, 0.2); hull.lineTo(0.6, 0.2); hull.lineTo(0.45, 0); hull.lineTo(-0.5, 0); hull.lineTo(-0.55, 0.2);
    const h = part(s, new THREE.ExtrudeGeometry(hull, { depth: 0.3, bevelEnabled: false }), M(0x1f2a44), 0, 0.03, -0.15);
    part(s, new THREE.BoxGeometry(1.12, 0.04, 0.3), M(0xd7263d), 0.02, 0.06, 0);
    part(s, new THREE.BoxGeometry(0.55, 0.18, 0.26), M(0xffffff), -0.1, 0.32, 0);
    part(s, new THREE.BoxGeometry(0.3, 0.14, 0.22), M(0xffffff), -0.15, 0.48, 0);
    part(s, new THREE.CylinderGeometry(0.07, 0.08, 0.25, 20), M(0xd7263d), 0.1, 0.52, 0);
    part(s, new THREE.CylinderGeometry(0.075, 0.075, 0.06, 20), M(0x111111), 0.1, 0.66, 0);
    for (let i = 0; i < 4; i++) part(s, new THREE.CircleGeometry(0.025, 12), GLOW(0xffe9a8, 1), -0.3 + i * 0.13, 0.33, 0.131);
    return (t) => { s.rotation.z = Math.sin(t * 1.6) * 0.06; s.position.y = Math.sin(t * 2.1) * 0.02; h.visible = true; sea.rotation.y = t * 0.1; };
  },
  car(g) {
    part(g, new THREE.BoxGeometry(1.0, 0.25, 0.5), M(0xe63946, { roughness: 0.25, metalness: 0.3 }), 0, 0.25);
    part(g, new THREE.BoxGeometry(0.55, 0.22, 0.46), M(0xe63946, { roughness: 0.25, metalness: 0.3 }), -0.05, 0.47);
    part(g, new THREE.BoxGeometry(0.5, 0.17, 0.47), M(0x1b2340, { roughness: 0.05 }), -0.05, 0.48);
    for (const z of [-0.15, 0.15]) part(g, new THREE.CircleGeometry(0.05, 16), GLOW(0xfff6cc, 1.5), 0.501, 0.28, z, 0, Math.PI / 2);
    const wh = [];
    for (const x of [-0.32, 0.32]) for (const z of [-0.26, 0.26]) wh.push(part(g, new THREE.CylinderGeometry(0.12, 0.12, 0.08, 24), M(0x1a1a1a), x, 0.12, z, Math.PI / 2));
    return (t) => wh.forEach((w) => { w.rotation.y = t * 6; });
  },
  tower(g) { // タワー・ビル・東京
    const red = M(0xe8442e, { roughness: 0.4 }), white = M(0xf5f5f5);
    let y = 0;
    [[0.42, 0.3, 0.35, red], [0.3, 0.2, 0.12, white], [0.2, 0.14, 0.35, red], [0.14, 0.09, 0.1, white], [0.09, 0.05, 0.3, red]].forEach(([b, tp, h, m]) => {
      part(g, new THREE.CylinderGeometry(tp, b, h, 4, 1), m, 0, y + h / 2, 0, 0, Math.PI / 4); y += h;
    });
    part(g, new THREE.CylinderGeometry(0.2, 0.2, 0.08, 24), white, 0, 0.5);
    part(g, new THREE.CylinderGeometry(0.012, 0.02, 0.35, 8), white, 0, y + 0.17);
    part(g, new THREE.SphereGeometry(0.025, 10, 8), GLOW(0xff2020, 2), 0, y + 0.36);
  },
  building(g) {
    const glass = M(0x7fb2e5, { metalness: 0.6, roughness: 0.15 });
    [[-0.28, 0.85, 0.3], [0.05, 1.15, 0.34], [0.34, 0.65, 0.26]].forEach(([x, h, w]) => {
      part(g, new THREE.BoxGeometry(w, h, w), glass, x, h / 2, 0);
      for (let y = 0.08; y < h - 0.05; y += 0.1) part(g, new THREE.BoxGeometry(w + 0.005, 0.015, w + 0.005), M(0xdfe8f3), x, y, 0);
    });
  },
  castle(g) { // 城・幕府・江戸
    part(g, new THREE.CylinderGeometry(0.42, 0.55, 0.3, 4), M(0x8d8f95, { roughness: 0.9 }), 0, 0.15, 0, 0, Math.PI / 4);
    let y = 0.3;
    [[0.6, 0.22], [0.46, 0.2], [0.34, 0.18]].forEach(([w, h], i) => {
      part(g, new THREE.BoxGeometry(w, h, w * 0.8), M(0xfaf7f0), 0, y + h / 2, 0);
      for (let k = 0; k < 3; k++) part(g, new THREE.BoxGeometry(0.06, 0.05, 0.01), M(0x222), -w / 3 + k * w / 3, y + h / 2, w * 0.4 + 0.006);
      part(g, new THREE.CylinderGeometry(w * 0.5, w * 0.85, 0.12, 4), M(0x2f4f4a, { roughness: 0.6 }), 0, y + h + 0.05, 0, 0, Math.PI / 4).scale.set(1, 1, 0.85);
      y += h + 0.1;
    });
    for (const x of [-0.12, 0.12]) part(g, new THREE.ConeGeometry(0.03, 0.1, 8), GOLD(), x, y + 0.02, 0, 0, 0, x > 0 ? -0.6 : 0.6);
  },
  torii(g) { // 神社・寺・京都
    const red = M(0xe0452b, { roughness: 0.5 }), blk = M(0x222222);
    for (const x of [-0.35, 0.35]) { part(g, new THREE.CylinderGeometry(0.05, 0.06, 1.0, 20), red, x, 0.5); part(g, new THREE.CylinderGeometry(0.07, 0.07, 0.08, 20), blk, x, 0.04); }
    part(g, new THREE.BoxGeometry(1.05, 0.07, 0.1), red, 0, 0.75);
    part(g, new THREE.BoxGeometry(1.25, 0.08, 0.14), red, 0, 0.96);
    part(g, new THREE.BoxGeometry(1.35, 0.05, 0.16), blk, 0, 1.02);
    part(g, new THREE.BoxGeometry(0.07, 0.2, 0.08), red, 0, 0.86);
  },
  temple(g) { // 内閣・国会・政府
    const w = M(0xf0ece3, { roughness: 0.6 });
    part(g, new THREE.BoxGeometry(1.1, 0.08, 0.6), w, 0, 0.04); part(g, new THREE.BoxGeometry(1.0, 0.08, 0.55), w, 0, 0.12);
    for (let i = 0; i < 6; i++) part(g, new THREE.CylinderGeometry(0.045, 0.05, 0.55, 16), w, -0.4 + i * 0.16, 0.435, 0.15);
    part(g, new THREE.BoxGeometry(1.0, 0.07, 0.55), w, 0, 0.745);
    part(g, new THREE.CylinderGeometry(0.32, 0.32, 1.0, 3), w, 0, 0.86, 0, 0, Math.PI / 2, 0).scale.set(1, 1, 0.35);
    part(g, new THREE.BoxGeometry(0.85, 0.45, 0.3), M(0xd8d2c4), 0, 0.42, -0.05);
  },
  ballot(g) { // 選挙
    part(g, new THREE.BoxGeometry(0.7, 0.6, 0.5), M(0x3b82f6, { roughness: 0.35 }), 0, 0.3);
    part(g, new THREE.BoxGeometry(0.3, 0.02, 0.05), M(0x111111), 0, 0.605);
    const tt = tex(256, 128, (c, w, h) => { c.fillStyle = '#fff'; c.fillRect(0, 0, w, h); writeWord(c, '投票', w, h, '#1e3a8a', false, 80); });
    part(g, new THREE.PlaneGeometry(0.4, 0.2), new THREE.MeshBasicMaterial({ map: tt }), 0, 0.33, 0.251);
    const card = part(g, new THREE.BoxGeometry(0.22, 0.3, 0.01), M(0xffffff), 0, 0.8, 0);
    return (t) => { const k = (t * 0.5) % 1; card.position.y = 0.95 - 0.4 * Math.min(1, k * 1.6); card.visible = k < 0.6; };
  },
  scales(g) { // 法律・裁判
    const gd = GOLD();
    part(g, new THREE.CylinderGeometry(0.25, 0.3, 0.06, 32), gd, 0, 0.03);
    part(g, new THREE.CylinderGeometry(0.025, 0.03, 0.9, 16), gd, 0, 0.48);
    const beam = new THREE.Group(); beam.position.y = 0.92; g.add(beam);
    part(beam, new THREE.BoxGeometry(0.9, 0.03, 0.03), gd);
    const pans = [-0.42, 0.42].map((x) => { const p = new THREE.Group(); p.position.x = x; beam.add(p); part(p, new THREE.CylinderGeometry(0.005, 0.005, 0.35, 6), gd, 0, -0.17); part(p, new THREE.SphereGeometry(0.16, 24, 12, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2), M(0xffc83d, { metalness: 0.85, roughness: 0.25, side: THREE.DoubleSide }), 0, -0.35); return p; });
    return (t) => { beam.rotation.z = Math.sin(t * 1.3) * 0.18; pans.forEach((p) => { p.rotation.z = -beam.rotation.z; }); };
  },
  kabuto(g) { // 戦い・合戦・軍
    const dk = M(0x2a2a35, { metalness: 0.5, roughness: 0.35 });
    part(g, new THREE.SphereGeometry(0.32, 40, 20, 0, Math.PI * 2, 0, Math.PI / 2), dk, 0, 0.28);
    for (let i = 0; i < 3; i++) part(g, new THREE.CylinderGeometry(0.36 + i * 0.06, 0.4 + i * 0.07, 0.08, 40, 1, true), M(0x8b1e2d, { side: THREE.DoubleSide, roughness: 0.5 }), 0, 0.24 - i * 0.08);
    part(g, new THREE.CylinderGeometry(0.34, 0.34, 0.04, 40), GOLD(), 0, 0.3);
    for (const s of [-1, 1]) part(g, new THREE.BoxGeometry(0.05, 0.5, 0.02), GOLD(), s * 0.15, 0.68, 0.22, 0, 0, -s * 0.45);
    part(g, new THREE.SphereGeometry(0.06, 16, 12), GOLD(), 0, 0.45, 0.28);
  },
  dove(g) { // 平和
    const w = M(0xffffff, { roughness: 0.5 });
    part(g, new THREE.SphereGeometry(0.22, 24, 18), w, 0, 0.5, 0).scale.set(1.5, 0.9, 0.9);
    part(g, new THREE.SphereGeometry(0.12, 20, 16), w, 0.3, 0.62, 0);
    part(g, new THREE.ConeGeometry(0.04, 0.1, 12), M(0xf4a300), 0.43, 0.6, 0, 0, 0, -Math.PI / 2);
    part(g, new THREE.SphereGeometry(0.02, 8, 8), M(0x111111), 0.36, 0.66, 0.08);
    part(g, new THREE.ConeGeometry(0.12, 0.3, 4), w, -0.38, 0.52, 0, 0, 0, Math.PI / 2).scale.set(1, 1, 0.3);
    const branch = part(g, new THREE.CylinderGeometry(0.01, 0.01, 0.3, 6), M(0x5b3a1e), 0.5, 0.55, 0, 0, 0, 1.2);
    for (let i = 0; i < 3; i++) part(g, new THREE.SphereGeometry(0.035, 10, 8), M(0x4caf50), 0.46 + i * 0.06, 0.5 + i * 0.03, 0.03).scale.set(1.6, 0.6, 0.6);
    const wings = [-1, 1].map((s) => { const p = new THREE.Group(); p.position.set(0, 0.6, s * 0.1); g.add(p); part(p, new THREE.BoxGeometry(0.4, 0.02, 0.45), w, -0.05, 0, s * 0.22); return { p, s }; });
    return (t) => { wings.forEach(({ p, s }) => { p.rotation.x = s * (0.3 + Math.sin(t * 6) * 0.6); }); branch.visible = true; };
  },
  globe(g) { // 世界・国連・インターネット
    const map = tex(512, 256, (c, w, h) => {
      c.fillStyle = '#2a7de1'; c.fillRect(0, 0, w, h); c.fillStyle = '#4cc26a';
      const r = ((s) => () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; })(3);
      for (let i = 0; i < 26; i++) { c.beginPath(); c.ellipse(r() * w, 30 + r() * (h - 60), 20 + r() * 50, 12 + r() * 35, r() * 3, 0, Math.PI * 2); c.fill(); }
      c.fillStyle = '#fff'; c.fillRect(0, 0, w, 12); c.fillRect(0, h - 12, w, 12);
    });
    const ax = new THREE.Group(); ax.position.y = 0.55; ax.rotation.z = 0.4; g.add(ax);
    const ball = part(ax, new THREE.SphereGeometry(0.38, 48, 32), M(0xffffff, { map, roughness: 0.5 }));
    part(ax, new THREE.TorusGeometry(0.43, 0.015, 8, 60, Math.PI), GOLD(), 0, 0, 0, 0, Math.PI / 2, Math.PI / 2);
    part(g, new THREE.CylinderGeometry(0.03, 0.03, 0.15, 12), GOLD(), 0, 0.08);
    part(g, new THREE.CylinderGeometry(0.2, 0.25, 0.05, 32), M(0x5b3a1e), 0, 0.025);
    return (t) => { ball.rotation.y = t * 0.8; };
  },
  trophy(g) { // スポーツ・優勝・五輪
    const gd = GOLD();
    const cup = lathe([[0.0, 0.0], [0.28, 0.02], [0.3, 0.2], [0.26, 0.38], [0.16, 0.48], [0.05, 0.52], [0.05, 0.7], [0.18, 0.75], [0.18, 0.8], [0.0, 0.8]].map(([x, y]) => [x, 0.8 - y]).reverse(), gd);
    cup.position.y = 0.25; cup.castShadow = true; g.add(cup);
    for (const s of [-1, 1]) part(g, new THREE.TorusGeometry(0.13, 0.025, 10, 24, Math.PI * 1.2), gd, s * 0.3, 0.85, 0, 0, 0, s > 0 ? -Math.PI / 2 : Math.PI / 2 + 0.6);
    part(g, new THREE.BoxGeometry(0.4, 0.2, 0.4), M(0x2b2b33, { roughness: 0.4 }), 0, 0.1);
    part(g, new THREE.ExtrudeGeometry(starShape(5, 0.08, 0.035), { depth: 0.01, bevelEnabled: false }), GLOW(0xffffff, 0.6), 0, 0.82, 0.2);
  },
  ball(g, word, opt = {}) { // 野球・サッカーなど
    const kind = opt.v || 'soccer';
    const map = tex(512, 256, (c, w, h) => {
      const base = { soccer: '#fff', baseball: '#fbfaf5', basket: '#e8742b', tennis: '#d8f04a', rugby: '#8b4a22' }[kind];
      c.fillStyle = base; c.fillRect(0, 0, w, h);
      if (kind === 'soccer') { c.fillStyle = '#111'; for (let y = 0; y < 3; y++) for (let x = 0; x < 6; x++) { const cx = x * 85 + (y % 2) * 42 + 20, cy = 40 + y * 85; c.beginPath(); for (let k = 0; k < 5; k++) { const a = k * 1.2566; c.lineTo(cx + Math.cos(a) * 22, cy + Math.sin(a) * 22); } c.fill(); } }
      if (kind === 'baseball') { c.strokeStyle = '#d0262d'; c.lineWidth = 6; c.setLineDash([10, 8]); for (const o of [0, 256]) { c.beginPath(); for (let x = 0; x <= 256; x += 4) c.lineTo(o + x, 128 + Math.sin((x / 256) * Math.PI * 2) * 70); c.stroke(); } }
      if (kind === 'basket') { c.strokeStyle = '#222'; c.lineWidth = 6; c.beginPath(); c.moveTo(0, h / 2); c.lineTo(w, h / 2); for (const x of [128, 384]) { c.moveTo(x, 0); c.lineTo(x, h); } c.stroke(); }
      if (kind === 'tennis') { c.strokeStyle = '#fff'; c.lineWidth = 10; c.beginPath(); for (let x = 0; x <= w; x += 4) c.lineTo(x, 128 + Math.sin((x / w) * Math.PI * 4) * 60); c.stroke(); }
      if (kind === 'rugby') { c.fillStyle = '#fff'; c.fillRect(w / 2 - 4, 60, 8, h - 120); for (let y = 80; y < h - 80; y += 22) c.fillRect(w / 2 - 18, y, 36, 5); }
    });
    const b = part(g, new THREE.SphereGeometry(0.33, 48, 32), M(0xffffff, { map, roughness: 0.55 }), 0, 0.33);
    if (kind === 'rugby') b.scale.set(1.5, 0.95, 0.95);
    return (t) => { const k = Math.abs(Math.sin(t * 2.6)); b.position.y = 0.33 + k * 0.35; b.scale.y = (kind === 'rugby' ? 0.95 : 1) * (k < 0.15 ? 0.85 + k : 1); b.rotation.z = -t * 2; };
  },
  book(g, word) { // 本・学校・新聞・図書
    const page = tex(512, 360, (c, w, h) => { c.fillStyle = '#fffdf6'; c.fillRect(0, 0, w, h); c.fillStyle = 'rgba(0,0,0,0.12)'; for (let y = 40; y < h - 20; y += 26) { c.fillRect(30, y, 190, 5); c.fillRect(w - 220, y, 190, 5); } if (word) { c.fillStyle = 'rgba(255,253,246,0.9)'; c.fillRect(0, h * 0.28, w, h * 0.44); writeWord(c, word, w, h, '#1d3557', false, 120); } });
    part(g, new THREE.BoxGeometry(1.0, 0.06, 0.7), M(0x1d3557), 0, 0.03);
    for (const s of [-1, 1]) part(g, new THREE.BoxGeometry(0.48, 0.07, 0.66), M(0xf4f0e6), s * 0.245, 0.09, 0, 0, 0, -s * 0.06);
    part(g, new THREE.PlaneGeometry(0.96, 0.64), new THREE.MeshStandardMaterial({ map: page, roughness: 0.9 }), 0, 0.14, 0, -Math.PI / 2);
    const hinge = new THREE.Group(); hinge.position.set(0, 0.145, 0); g.add(hinge);
    part(hinge, new THREE.PlaneGeometry(0.47, 0.64), M(0xfffdf6, { side: THREE.DoubleSide, roughness: 0.9 }), 0.235, 0, 0, -Math.PI / 2);
    g.rotation.x = 0.0; g.userData.tilt = 0.75; // 立てぎみに見せる
    return (t) => { const k = (t * 0.35) % 1; hinge.rotation.z = Math.PI * Math.min(1, Math.max(0, (k - 0.3) * 2.2)); };
  },
  newspaper(g, word) {
    const pg = tex(400, 560, (c, w, h) => { c.fillStyle = '#f2efe6'; c.fillRect(0, 0, w, h); c.fillStyle = '#111'; c.font = `900 56px ${JP}`; c.textAlign = 'center'; c.fillText('号外', w / 2, 70); c.fillRect(20, 100, w - 40, 6); writeWord(c, word || '速報', w * 0.42, h * 1.1, '#b00', true, 110); c.fillStyle = 'rgba(0,0,0,0.25)'; for (let y = 140; y < h - 30; y += 24) c.fillRect(w * 0.45, y, w * 0.5, 7); });
    part(g, new THREE.PlaneGeometry(0.7, 0.98), M(0xffffff, { map: pg, side: THREE.DoubleSide, roughness: 0.9 }), 0, 0.55, 0, -0.1, 0, 0.05);
  },
  bulb(g) { // 発明・電気・科学
    part(g, new THREE.SphereGeometry(0.3, 40, 30), new THREE.MeshPhysicalMaterial({ color: 0xfff6c2, emissive: 0xffd34d, emissiveIntensity: 1.6, transparent: true, opacity: 0.85, roughness: 0.1 }), 0, 0.62);
    part(g, new THREE.CylinderGeometry(0.14, 0.18, 0.15, 24), new THREE.MeshPhysicalMaterial({ color: 0xfff6c2, emissive: 0xffd34d, emissiveIntensity: 1.2, transparent: true, opacity: 0.85 }), 0, 0.33);
    for (let i = 0; i < 4; i++) part(g, new THREE.CylinderGeometry(0.13, 0.13, 0.04, 24), M(0xb0b4bc, { metalness: 0.9, roughness: 0.3 }), 0, 0.22 - i * 0.05);
    part(g, new THREE.SphereGeometry(0.06, 12, 8), M(0x333), 0, 0.03);
    const light = new THREE.PointLight(0xffe08a, 3, 3, 1.5); light.position.y = 0.62; g.add(light);
    return (t) => { light.intensity = 2.5 + Math.sin(t * 3) * 1.0; };
  },
  atom(g) {
    part(g, new THREE.SphereGeometry(0.12, 24, 18), GLOW(0xff4fa3, 0.8), 0, 0.5);
    const orbs = [0, 1, 2].map((i) => { const o = new THREE.Group(); o.position.y = 0.5; o.rotation.set(1.2, (i * Math.PI) / 3, 0); g.add(o); part(o, new THREE.TorusGeometry(0.42, 0.012, 8, 80), GLOW(0x41d9ff, 1)); const e = part(o, new THREE.SphereGeometry(0.045, 12, 10), GLOW(0xffffff, 2)); return { o, e, i }; });
    return (t) => orbs.forEach(({ e, i }) => { const a = t * 2.4 + i * 2; e.position.set(Math.cos(a) * 0.42, Math.sin(a) * 0.42, 0); });
  },
  computer(g, word) { // パソコン・電話・ゲーム
    const sc = tex(512, 320, (c, w, h) => { const gr = c.createLinearGradient(0, 0, w, h); gr.addColorStop(0, '#2563eb'); gr.addColorStop(1, '#7c3aed'); c.fillStyle = gr; c.fillRect(0, 0, w, h); writeWord(c, word || 'PC', w, h, '#fff', false, 110); });
    part(g, new THREE.BoxGeometry(0.9, 0.04, 0.6), M(0xc9ced8, { metalness: 0.7, roughness: 0.3 }), 0, 0.02);
    const lid = new THREE.Group(); lid.position.set(0, 0.04, -0.29); lid.rotation.x = -0.25; g.add(lid);
    part(lid, new THREE.BoxGeometry(0.9, 0.58, 0.03), M(0xc9ced8, { metalness: 0.7, roughness: 0.3 }), 0, 0.29, 0);
    part(lid, new THREE.PlaneGeometry(0.82, 0.5), new THREE.MeshBasicMaterial({ map: sc }), 0, 0.29, 0.017);
    part(g, new THREE.BoxGeometry(0.78, 0.01, 0.3), M(0x2b2f38), 0, 0.045, 0.02);
  },
  robot(g) {
    const m = M(0xc9ced8, { metalness: 0.7, roughness: 0.3 });
    part(g, new THREE.BoxGeometry(0.5, 0.45, 0.4), m, 0, 0.6);
    part(g, new THREE.BoxGeometry(0.4, 0.35, 0.3), m, 0, 0.18);
    for (const s of [-1, 1]) part(g, new THREE.SphereGeometry(0.06, 16, 12), GLOW(0x41d9ff, 2), s * 0.12, 0.65, 0.2);
    part(g, new THREE.BoxGeometry(0.2, 0.04, 0.01), GLOW(0xff4fa3, 1), 0, 0.5, 0.201);
    part(g, new THREE.CylinderGeometry(0.01, 0.01, 0.15, 8), m, 0, 0.9);
    const tip = part(g, new THREE.SphereGeometry(0.04, 12, 10), GLOW(0xff3b3b, 2), 0, 0.98);
    return (t) => { tip.material.emissiveIntensity = 1 + Math.sin(t * 6) * 1; };
  },
  camera(g) { // 写真・映画
    part(g, new THREE.BoxGeometry(0.8, 0.5, 0.35), M(0x24262c, { roughness: 0.35 }), 0, 0.35);
    part(g, new THREE.BoxGeometry(0.25, 0.1, 0.25), M(0x24262c), -0.18, 0.65);
    part(g, new THREE.CylinderGeometry(0.17, 0.19, 0.22, 40), M(0x111, { metalness: 0.6, roughness: 0.25 }), 0.05, 0.35, 0.27, Math.PI / 2);
    part(g, new THREE.CircleGeometry(0.13, 40), M(0x3b5bdb, { metalness: 1, roughness: 0.05 }), 0.05, 0.35, 0.381);
    part(g, new THREE.BoxGeometry(0.12, 0.06, 0.01), GLOW(0xffffff, 0.6), 0.28, 0.52, 0.176);
    part(g, new THREE.CylinderGeometry(0.05, 0.05, 0.05, 16), M(0xd7263d), 0.25, 0.62, 0);
  },
  cake(g) { // 誕生日・記念日・ケーキ
    part(g, new THREE.CylinderGeometry(0.45, 0.45, 0.28, 48), M(0xfff4ea, { roughness: 0.7 }), 0, 0.14);
    part(g, new THREE.CylinderGeometry(0.3, 0.3, 0.22, 48), M(0xfff4ea, { roughness: 0.7 }), 0, 0.39);
    part(g, new THREE.TorusGeometry(0.44, 0.04, 10, 48), M(0xffb3c7), 0, 0.27, 0, Math.PI / 2);
    part(g, new THREE.TorusGeometry(0.29, 0.035, 10, 48), M(0xffb3c7), 0, 0.5, 0, Math.PI / 2);
    for (let i = 0; i < 8; i++) { const a = (i / 8) * Math.PI * 2; part(g, new THREE.SphereGeometry(0.05, 14, 10), M(0xe11d48, { roughness: 0.3 }), Math.cos(a) * 0.37, 0.32, Math.sin(a) * 0.37); }
    const fl = [];
    for (let i = 0; i < 3; i++) { const x = (i - 1) * 0.13; part(g, new THREE.CylinderGeometry(0.015, 0.015, 0.18, 8), M([0x60a5fa, 0xf472b6, 0xfacc15][i]), x, 0.59, 0); fl.push(part(g, new THREE.SphereGeometry(0.03, 10, 8), GLOW(0xffb020, 3), x, 0.71, 0)); }
    return (t) => fl.forEach((f, i) => f.scale.set(1, 1.6 + 0.4 * Math.sin(t * 17 + i * 2), 1));
  },
  gift(g) { // そのほかの記念日
    part(g, new THREE.BoxGeometry(0.6, 0.5, 0.6), M(0xef4444, { roughness: 0.4 }), 0, 0.25);
    part(g, new THREE.BoxGeometry(0.66, 0.1, 0.66), M(0xef4444, { roughness: 0.4 }), 0, 0.53);
    for (const r of [0, Math.PI / 2]) part(g, new THREE.BoxGeometry(0.1, 0.6, 0.68), M(0xfacc15, { metalness: 0.3 }), 0, 0.3, 0, 0, r);
    for (const s of [-1, 1]) part(g, new THREE.TorusGeometry(0.1, 0.035, 10, 24), M(0xfacc15, { metalness: 0.3 }), s * 0.1, 0.65, 0, 0, 0, s * 0.6);
  },
  bowl(g) { // ラーメン・ご飯・料理
    const b = lathe([[0.1, 0], [0.32, 0.05], [0.42, 0.3], [0.4, 0.31], [0.3, 0.07], [0.0, 0.06]], M(0xd7263d, { side: THREE.DoubleSide, roughness: 0.3 }));
    b.castShadow = true; g.add(b);
    part(g, new THREE.CylinderGeometry(0.38, 0.38, 0.02, 40), M(0xf2c14e, { roughness: 0.6 }), 0, 0.25);
    for (let i = 0; i < 2; i++) part(g, new THREE.TorusGeometry(0.12 + i * 0.1, 0.02, 8, 30), M(0xfde68a), 0, 0.27, 0, Math.PI / 2);
    part(g, new THREE.CylinderGeometry(0.08, 0.08, 0.02, 24), M(0xffffff), 0.15, 0.27, 0.08);
    part(g, new THREE.CylinderGeometry(0.07, 0.07, 0.02, 24), M(0x9b4d2a), -0.12, 0.27, 0.12);
    for (const z of [-0.03, 0.03]) part(g, new THREE.CylinderGeometry(0.012, 0.012, 0.8, 8), M(0x8b5a2b), 0.05, 0.42, z, 0, 0, 1.0);
    return steam(g, 5, 0, 0.35, 0);
  },
  cup(g) { // コーヒー・お茶
    const c = lathe([[0.0, 0.0], [0.2, 0.0], [0.26, 0.35], [0.24, 0.36], [0.18, 0.03], [0.0, 0.03]], M(0xffffff, { side: THREE.DoubleSide, roughness: 0.25 }));
    c.position.y = 0.05; c.castShadow = true; g.add(c);
    part(g, new THREE.CylinderGeometry(0.23, 0.23, 0.01, 32), M(0x6b3b1f), 0, 0.37);
    part(g, new THREE.TorusGeometry(0.09, 0.025, 10, 24), M(0xffffff, { roughness: 0.25 }), 0.27, 0.22, 0);
    part(g, new THREE.CylinderGeometry(0.38, 0.33, 0.04, 40), M(0xffffff, { roughness: 0.25 }), 0, 0.02);
    return steam(g, 4, 0, 0.4, 0);
  },
  fruit(g, word, opt = {}) { // りんご・みかんなど
    const col = opt.c ?? 0xe11d48;
    part(g, new THREE.SphereGeometry(0.33, 40, 30), M(col, { roughness: 0.3 }), 0, 0.33).scale.set(1, 0.92, 1);
    part(g, new THREE.CylinderGeometry(0.015, 0.02, 0.14, 8), M(0x5b3a1e), 0, 0.68, 0, 0, 0, 0.2);
    part(g, new THREE.SphereGeometry(0.08, 14, 10), M(0x22a84a), 0.08, 0.7, 0).scale.set(1.5, 0.3, 0.8);
  },
  animal(g, word, opt = {}) { // 動物（色と耳の形で変える）
    const col = opt.c ?? 0xf5a35c, ear = opt.ear || 'cone';
    const m = M(col, { roughness: 0.7 }), wht = M(0xffffff, { roughness: 0.7 });
    part(g, new THREE.SphereGeometry(0.28, 32, 24), m, 0, 0.25).scale.set(1.1, 0.9, 1);
    const hd = new THREE.Group(); hd.position.y = 0.66; g.add(hd);
    part(hd, new THREE.SphereGeometry(0.26, 32, 24), m);
    for (const s of [-1, 1]) {
      if (ear === 'cone') part(hd, new THREE.ConeGeometry(0.08, 0.16, 16), m, s * 0.15, 0.24, 0, 0, 0, -s * 0.3);
      else if (ear === 'long') part(hd, new THREE.CapsuleGeometry(0.05, 0.25, 6, 12), m, s * 0.1, 0.35, 0, 0, 0, -s * 0.15);
      else part(hd, new THREE.SphereGeometry(0.08, 16, 12), opt.earc ? M(opt.earc) : m, s * 0.19, 0.2, 0);
      part(hd, new THREE.SphereGeometry(0.04, 14, 10), M(0x111111, { roughness: 0.2 }), s * 0.09, 0.03, 0.23);
      if (opt.patch) part(hd, new THREE.SphereGeometry(0.07, 14, 10), M(0x111111), s * 0.09, 0.03, 0.2).scale.set(1, 1.3, 0.5);
    }
    part(hd, new THREE.SphereGeometry(0.1, 20, 14), wht, 0, -0.07, 0.2).scale.set(1.2, 0.8, 0.8);
    part(hd, new THREE.SphereGeometry(0.035, 12, 10), M(0x3b2a2a), 0, -0.03, 0.28);
    return (t) => { hd.rotation.z = Math.sin(t * 1.7) * 0.15; hd.rotation.y = Math.sin(t * 0.9) * 0.3; };
  },
  fish(g, word, opt = {}) { // 魚・クジラ・イルカ
    const m = M(opt.c ?? 0x3b82f6, { roughness: 0.3, metalness: 0.2 });
    const f = new THREE.Group(); f.position.y = 0.45; g.add(f);
    part(f, new THREE.SphereGeometry(0.3, 32, 24), m).scale.set(1.6, 0.85, 0.7);
    const tail = part(f, new THREE.ConeGeometry(0.2, 0.3, 4), m, -0.55, 0, 0, 0, 0, Math.PI / 2); tail.scale.set(1, 1, 0.25);
    part(f, new THREE.ConeGeometry(0.1, 0.2, 4), m, 0, 0.28, 0).scale.set(1, 1, 0.3);
    for (const s of [-1, 1]) { part(f, new THREE.SphereGeometry(0.05, 14, 10), M(0xffffff), 0.3, 0.06, s * 0.17); part(f, new THREE.SphereGeometry(0.03, 12, 8), M(0x111111), 0.32, 0.06, s * 0.2); }
    part(f, new THREE.SphereGeometry(0.25, 24, 16), M(0xffffff, { roughness: 0.4 }), 0.05, -0.08, 0).scale.set(1.5, 0.5, 0.6);
    return (t) => { tail.rotation.x = Math.sin(t * 8) * 0.5; f.rotation.y = Math.sin(t * 1.2) * 0.3; f.position.y = 0.45 + Math.sin(t * 1.8) * 0.06; };
  },
  flower(g, word, opt = {}) {
    const pc = opt.c ?? 0xffb7d0;
    part(g, new THREE.CylinderGeometry(0.2, 0.15, 0.25, 24), M(0xb0603a), 0, 0.125);
    part(g, new THREE.CylinderGeometry(0.02, 0.02, 0.55, 8), M(0x2f9e44), 0, 0.5);
    part(g, new THREE.SphereGeometry(0.08, 14, 10), M(0x2f9e44), 0.08, 0.45, 0).scale.set(1.6, 0.3, 0.8);
    const hd = new THREE.Group(); hd.position.y = 0.82; hd.rotation.x = 0.5; g.add(hd);
    for (let i = 0; i < 6; i++) { const a = (i / 6) * Math.PI * 2; part(hd, new THREE.SphereGeometry(0.1, 16, 12), M(pc, { roughness: 0.5 }), Math.cos(a) * 0.13, 0, Math.sin(a) * 0.13).scale.set(1.3, 0.3, 0.8); }
    part(hd, new THREE.SphereGeometry(0.08, 16, 12), M(opt.cc ?? 0xffd43b), 0, 0.02, 0);
    return (t) => { hd.rotation.z = Math.sin(t * 1.3) * 0.15; };
  },
  tree(g, word, opt = {}) {
    part(g, new THREE.CylinderGeometry(0.06, 0.09, 0.4, 12), M(0x7a4a2c), 0, 0.2);
    if (opt.xmas) {
      [[0.4, 0.4, 0.45], [0.32, 0.35, 0.7], [0.22, 0.3, 0.92]].forEach(([r, h, y]) => part(g, new THREE.ConeGeometry(r, h, 24), M(0x2f9e44), 0, y));
      part(g, new THREE.ExtrudeGeometry(starShape(5, 0.1, 0.045), { depth: 0.03, bevelEnabled: false }), GLOW(0xffd43b, 1.5), 0, 1.1, 0);
      for (let i = 0; i < 9; i++) part(g, new THREE.SphereGeometry(0.035, 10, 8), GLOW([0xff4757, 0x41d9ff, 0xffd43b][i % 3], 1.2), Math.cos(i * 2.1) * (0.3 - i * 0.025), 0.45 + i * 0.06, Math.sin(i * 2.1) * (0.3 - i * 0.025));
    } else {
      [[0, 0.65, 0, 0.32], [-0.2, 0.55, 0.05, 0.22], [0.2, 0.58, -0.05, 0.22], [0, 0.85, 0, 0.22]].forEach(([x, y, z, r]) => part(g, new THREE.SphereGeometry(r, 20, 16), M(0x37b24d, { roughness: 0.8 }), x, y, z));
    }
  },
  mountain(g, word, opt = {}) { // 山・富士山・噴火
    part(g, new THREE.ConeGeometry(0.6, 0.75, 48), M(opt.volcano ? 0x5b4636 : 0x4a6fa5, { roughness: 0.8 }), 0, 0.375);
    if (!opt.volcano) { part(g, new THREE.ConeGeometry(0.25, 0.32, 48), M(0xffffff, { roughness: 0.6 }), 0, 0.6); return null; }
    part(g, new THREE.CylinderGeometry(0.14, 0.14, 0.03, 24), GLOW(0xff4d00, 3), 0, 0.66);
    const sm = steam(g, 6, 0, 0.75, 0, 0.2);
    return (t) => sm(t);
  },
  water(g) { // 海・雨・水
    const m = new THREE.MeshPhysicalMaterial({ color: 0x3ba7ff, roughness: 0.05, transmission: 0.3, transparent: true, opacity: 0.9, clearcoat: 1 });
    part(g, new THREE.SphereGeometry(0.32, 40, 30), m, 0, 0.35);
    part(g, new THREE.ConeGeometry(0.3, 0.45, 40), m, 0, 0.72);
    part(g, new THREE.SphereGeometry(0.06, 12, 10), M(0xffffff, { roughness: 0.1 }), -0.12, 0.48, 0.25);
  },
  fire(g) { // 火事・爆発・消防
    const fl = [[0, 0.3, 0.45, 0xff5a1f], [-0.15, 0.2, 0.3, 0xff9f1c], [0.15, 0.22, 0.32, 0xff9f1c], [0, 0.15, 0.25, 0xffe066]].map(([x, r, h, c]) => part(g, new THREE.ConeGeometry(r, h * 2, 24), GLOW(c, 2.2), x, h, 0));
    const light = new THREE.PointLight(0xff7a2f, 3, 3, 1.5); light.position.y = 0.5; g.add(light);
    return (t) => fl.forEach((f, i) => { const k = 1 + 0.15 * Math.sin(t * (9 + i * 3) + i); f.scale.set(1, k, 1); f.rotation.y = t * (i + 1); });
  },
  siren(g) { // 事件・事故
    part(g, new THREE.CylinderGeometry(0.28, 0.3, 0.12, 32), M(0x222228), 0, 0.06);
    const dome = part(g, new THREE.SphereGeometry(0.25, 32, 20, 0, Math.PI * 2, 0, Math.PI / 2), M(0xff2b2b, { emissive: 0xff0000, emissiveIntensity: 1.5, transparent: true, opacity: 0.9 }), 0, 0.12);
    const l = new THREE.SpotLight(0xff2020, 8, 4, 0.5); l.position.y = 0.3; g.add(l); g.add(l.target);
    return (t) => { l.target.position.set(Math.cos(t * 6), 0.3, Math.sin(t * 6)); dome.material.emissiveIntensity = 1 + Math.max(0, Math.sin(t * 12)) * 2; };
  },
  heart(g) { // 夫婦・結婚・恋人
    const h = part(g, ext(heartShape(), 0.18), M(0xff3366, { roughness: 0.25, emissive: 0x550011, emissiveIntensity: 0.4 }), 0, 0.5, -0.09);
    return (t) => { const k = 1 + 0.08 * Math.max(0, Math.sin(t * 6)) ** 4; h.scale.set(k, k, 1); };
  },
  letter(g) { // 手紙・郵便
    part(g, new THREE.CylinderGeometry(0.25, 0.25, 0.75, 32), M(0xd7263d, { roughness: 0.35 }), 0, 0.42);
    part(g, new THREE.SphereGeometry(0.25, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), M(0xd7263d, { roughness: 0.35 }), 0, 0.8);
    part(g, new THREE.BoxGeometry(0.28, 0.04, 0.05), M(0x111111), 0, 0.62, 0.24);
    part(g, new THREE.BoxGeometry(0.4, 0.06, 0.4), M(0x333333), 0, 0.03);
    const env = part(g, new THREE.BoxGeometry(0.34, 0.22, 0.01), M(0xffffff), 0, 0.68, 0.26);
    return (t) => { const k = (t * 0.5) % 1; env.position.y = 0.95 - 0.3 * Math.min(1, k * 1.5); env.visible = k < 0.66; };
  },
  money(g) { // お金・経済・株
    for (let i = 0; i < 3; i++) for (let k = 0; k < 4 + i * 2; k++) part(g, new THREE.CylinderGeometry(0.13, 0.13, 0.04, 32), GOLD(), -0.3 + i * 0.3, 0.02 + k * 0.045, 0.1);
    const arrow = new THREE.Group(); arrow.position.set(-0.4, 0.45, -0.1); arrow.rotation.z = 0.55; g.add(arrow);
    part(arrow, new THREE.BoxGeometry(0.8, 0.07, 0.07), GLOW(0x22c55e, 0.7), 0.4, 0);
    part(arrow, new THREE.ConeGeometry(0.12, 0.2, 4), GLOW(0x22c55e, 0.7), 0.85, 0, 0, 0, 0, -Math.PI / 2);
  },
  flag(g, word, opt = {}) { // 日本・独立・建国
    part(g, new THREE.CylinderGeometry(0.02, 0.02, 1.1, 12), M(0xdddddd, { metalness: 0.8 }), -0.4, 0.55);
    part(g, new THREE.SphereGeometry(0.04, 12, 10), GOLD(), -0.4, 1.12);
    const tx = tex(300, 200, (c, w, h) => { c.fillStyle = '#fff'; c.fillRect(0, 0, w, h); c.fillStyle = '#d7263d'; c.beginPath(); c.arc(w / 2, h / 2, 58, 0, Math.PI * 2); c.fill(); });
    const geo = new THREE.PlaneGeometry(0.75, 0.5, 24, 8);
    const fl = part(g, geo, M(0xffffff, { map: tx, side: THREE.DoubleSide, roughness: 0.8 }), -0.02, 0.85);
    const base = geo.attributes.position.array.slice();
    return (t) => { const p = geo.attributes.position; for (let i = 0; i < p.count; i++) { const x = base[i * 3] + 0.375; p.setZ(i, Math.sin(x * 8 - t * 5) * 0.06 * x); } p.needsUpdate = true; geo.computeVertexNormals(); fl.visible = true; };
  },
  people(g, word, opt = {}) { // 家族・こども・お年寄り
    const cols = [0x58a6ff, 0xff7aa2, 0xffc94d];
    [[-0.3, 1.0], [0.3, 0.95], [0, 0.65]].forEach(([x, s], i) => {
      const p = new THREE.Group(); p.position.x = x; p.scale.setScalar(s); g.add(p);
      part(p, new THREE.CapsuleGeometry(0.12, 0.3, 8, 16), M(cols[i]), 0, 0.3);
      part(p, new THREE.SphereGeometry(0.13, 24, 18), M(0xffd6aa), 0, 0.68);
      part(p, new THREE.SphereGeometry(0.135, 24, 18, 0, Math.PI * 2, 0, Math.PI * 0.5), M(0x2d2337), 0, 0.7, -0.01, -0.3);
      for (const s2 of [-1, 1]) part(p, new THREE.SphereGeometry(0.018, 8, 6), M(0x111), s2 * 0.045, 0.69, 0.12);
    });
    return (t) => g.children.forEach((p, i) => { p.position.y = Math.abs(Math.sin(t * 3 + i)) * 0.06; });
  },
  star(g, word, opt = {}) { // 星・太陽・虹
    if (opt.sun) {
      part(g, new THREE.SphereGeometry(0.28, 32, 24), GLOW(0xffb703, 1.4), 0, 0.5);
      const rays = new THREE.Group(); rays.position.y = 0.5; g.add(rays);
      for (let i = 0; i < 10; i++) { const a = (i / 10) * Math.PI * 2; part(rays, new THREE.ConeGeometry(0.05, 0.16, 8), GLOW(0xffd60a, 1.5), Math.cos(a) * 0.4, Math.sin(a) * 0.4, 0, 0, 0, a - Math.PI / 2); }
      return (t) => { rays.rotation.z = t * 0.5; };
    }
    part(g, ext(starShape(), 0.15), GLOW(0xffd60a, 0.7), 0, 0.5, -0.08);
  },
  snowman(g) {
    const w = M(0xffffff, { roughness: 0.8 });
    part(g, new THREE.SphereGeometry(0.3, 32, 24), w, 0, 0.3); part(g, new THREE.SphereGeometry(0.21, 32, 24), w, 0, 0.75);
    part(g, new THREE.ConeGeometry(0.04, 0.15, 12), M(0xff7a1a), 0, 0.75, 0.25, Math.PI / 2);
    for (const s of [-1, 1]) part(g, new THREE.SphereGeometry(0.025, 10, 8), M(0x111), s * 0.07, 0.82, 0.19);
    part(g, new THREE.CylinderGeometry(0.13, 0.13, 0.2, 24), M(0x222), 0, 1.02); part(g, new THREE.CylinderGeometry(0.2, 0.2, 0.02, 24), M(0x222), 0, 0.93);
    part(g, new THREE.TorusGeometry(0.17, 0.04, 10, 30), M(0xe03131), 0, 0.58, 0, Math.PI / 2);
  },
  pumpkin(g) {
    for (let i = 0; i < 8; i++) { const a = (i / 8) * Math.PI * 2; part(g, new THREE.SphereGeometry(0.22, 24, 18), M(0xff7a1a, { roughness: 0.5 }), Math.cos(a) * 0.15, 0.3, Math.sin(a) * 0.15).scale.set(0.8, 1, 0.8); }
    part(g, new THREE.CylinderGeometry(0.03, 0.05, 0.15, 8), M(0x2f9e44), 0, 0.6);
    for (const s of [-1, 1]) part(g, new THREE.ConeGeometry(0.05, 0.08, 3), GLOW(0xffd43b, 2), s * 0.1, 0.38, 0.34, Math.PI / 2);
  },
  pill(g) { // 医療・薬・病院
    const p = new THREE.Group(); p.position.y = 0.45; p.rotation.z = 0.7; g.add(p);
    part(p, new THREE.CapsuleGeometry(0.15, 0.2, 10, 24), M(0xff4d6d, { roughness: 0.2 }), 0, 0.1).scale.set(1, 0.5, 1);
    part(p, new THREE.CapsuleGeometry(0.15, 0.2, 10, 24), M(0xffffff, { roughness: 0.2 }), 0, -0.1).scale.set(1, 0.5, 1);
    part(g, new THREE.BoxGeometry(0.4, 0.12, 0.12), M(0xe03131), 0.25, 0.75); part(g, new THREE.BoxGeometry(0.12, 0.4, 0.12), M(0xe03131), 0.25, 0.75);
  },
  gradcap(g) { // 学校・大学
    for (let i = 0; i < 3; i++) part(g, new THREE.BoxGeometry(0.7 - i * 0.05, 0.1, 0.5), M([0x1d4ed8, 0xe03131, 0x2f9e44][i]), 0, 0.05 + i * 0.1, 0, 0, i * 0.15);
    part(g, new THREE.CylinderGeometry(0.2, 0.22, 0.15, 32), M(0x222), 0, 0.38);
    part(g, new THREE.BoxGeometry(0.62, 0.03, 0.62), M(0x222), 0, 0.47, 0, 0, Math.PI / 4);
    part(g, new THREE.CylinderGeometry(0.008, 0.008, 0.25, 6), GOLD(), 0.3, 0.37, 0);
    part(g, new THREE.CylinderGeometry(0.03, 0.01, 0.08, 8), GOLD(), 0.3, 0.22, 0);
  },
  question(g) { // わからないとき
    const m = M(0xffd60a, { roughness: 0.25, emissive: 0x553300, emissiveIntensity: 0.3 });
    part(g, new THREE.TorusGeometry(0.22, 0.08, 16, 40, Math.PI * 1.4), m, 0, 0.75, 0, 0, 0, -Math.PI * 0.45);
    part(g, new THREE.CylinderGeometry(0.08, 0.08, 0.2, 20), m, 0, 0.45);
    part(g, new THREE.SphereGeometry(0.09, 20, 16), m, 0, 0.12);
  },
};

export function makeProp(key, word = '', opt = {}) {
  const inner = new THREE.Group();
  const anim = (B[key] || B.question)(inner, word, opt) || null;
  // 大きさをそろえる（高さ0.8・横0.75くらいにおさめ、底を y=0 に）
  const box = new THREE.Box3().setFromObject(inner), size = new THREE.Vector3(), c = new THREE.Vector3();
  box.getSize(size); box.getCenter(c);
  const s = Math.min(0.8 / Math.max(size.y, 0.01), 0.78 / Math.max(size.x, 0.01), 0.8 / Math.max(size.z, 0.01));
  const g = new THREE.Group(); const wrap = new THREE.Group(); g.add(wrap); wrap.add(inner);
  wrap.scale.setScalar(s); inner.position.set(-c.x, -box.min.y, -c.z);
  if (inner.userData.tilt) wrap.rotation.x = inner.userData.tilt; // 本などは手前に起こす
  return { g, anim: anim ? (t) => anim(t) : () => {} };
}
