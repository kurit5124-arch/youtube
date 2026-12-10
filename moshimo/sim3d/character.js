// シリーズの主人公「あなた」の3D版。関節（肩・ひじ・首・腰）と顔（まぶた・口・まゆ・くま）が動く。
//
// 動き（actions）は時間で重なり合いながら切りかわる:
//   type（タイピング・いつもの動き） yawn（あくび） rub（目をこする） nod（居眠りでカクッ）
//   look（時計の方を見る） sip（コーヒーを飲む） fear（きょろきょろ怖がる） stretch（のび）
//   立っているとき（standing）: wave（手をふる） think（あごに手） point（上を指さす）
//   nervous（ドキドキ） cheer（バンザイ＋ジャンプ） bow（おじぎ）  talking: 口がパクパク
// fatigue（0〜1）: 眠さ。まぶたが下がり、背中が丸まり、頭がふらつき、くまが濃くなる。
import * as THREE from './three.module.min.js';

const SKIN = 0xffd6aa, HAIR = 0x2d2337, SHIRT = 0x58a6ff, PANTS = 0x394055;

const ease = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));
// 動きの重み：start〜start+dur の間で、ふわっと入ってふわっと抜ける
function weight(t, start, dur, fade = 0.35) {
  if (t < start || t > start + dur) return 0;
  return Math.min(ease((t - start) / fade), ease((start + dur - t) / fade));
}

export const ACTION_LEN = { yawn: 2.6, rub: 2.2, nod: 1.8, look: 2.0, sip: 2.6, fear: 2.4, stretch: 2.6,
  wave: 2.2, think: 3.0, point: 2.4, nervous: 3.0, cheer: 2.4, bow: 1.8 };

export function makeCharacter(opts = {}) {
  const std = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.7, ...o });
  const mesh = (geo, mat, parent, x = 0, y = 0, z = 0) => {
    const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true;
    parent.add(m); return m;
  };
  const skin = std(SKIN), shirt = std(SHIRT), pants = std(PANTS), hairM = std(HAIR, { roughness: 0.9 });

  const root = new THREE.Group();                 // 腰（いすの座面の高さ）
  const spine = new THREE.Group(); root.add(spine); // 背中を丸める
  mesh(new THREE.CapsuleGeometry(0.25, 0.42, 8, 18), shirt, spine, 0, 0.38, 0);
  const neck = new THREE.Group(); neck.position.set(0, 0.78, 0); spine.add(neck);
  const head = new THREE.Group(); head.position.set(0, 0.2, 0); neck.add(head);
  mesh(new THREE.SphereGeometry(0.24, 40, 30), skin, head);
  const hair = mesh(new THREE.SphereGeometry(0.252, 40, 30, 0, Math.PI * 2, 0, Math.PI * 0.52), hairM, head, 0, 0.02, -0.01);
  hair.rotation.x = -0.35;
  mesh(new THREE.SphereGeometry(0.05, 12, 10), skin, head, -0.235, 0, 0); // 耳
  mesh(new THREE.SphereGeometry(0.05, 12, 10), skin, head, 0.235, 0, 0);

  // 目（白目・黒目・まぶた）
  const eyes = [];
  for (const s of [-1, 1]) {
    const eye = new THREE.Group(); eye.position.set(s * 0.085, 0.02, 0.2); head.add(eye);
    mesh(new THREE.SphereGeometry(0.045, 20, 16), std(0xffffff, { roughness: 0.3 }), eye);
    const pupil = mesh(new THREE.SphereGeometry(0.026, 16, 12), std(0x1e1a26, { roughness: 0.2 }), eye, 0, 0, 0.026);
    const lid = new THREE.Group(); eye.add(lid);
    mesh(new THREE.SphereGeometry(0.049, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2), skin, lid);
    const bag = mesh(new THREE.TorusGeometry(0.04, 0.008, 6, 16, Math.PI), std(0x8a5a8a, { transparent: true, opacity: 0 }), eye, 0, -0.035, 0.012);
    bag.rotation.z = Math.PI;
    const brow = mesh(new THREE.BoxGeometry(0.075, 0.014, 0.02), hairM, head, s * 0.085, 0.095, 0.205);
    eyes.push({ eye, pupil, lid, bag, brow, s });
  }
  mesh(new THREE.SphereGeometry(0.03, 12, 10), skin, head, 0, -0.03, 0.235); // 鼻
  for (const s of [-1, 1]) mesh(new THREE.SphereGeometry(0.035, 12, 10), std(0xff9f95, { transparent: true, opacity: 0.55 }), head, s * 0.14, -0.06, 0.19);
  const mouth = mesh(new THREE.SphereGeometry(0.03, 16, 12), std(0x9c3b48), head, 0, -0.11, 0.215);

  // 腕（肩 → ひじ → 手）
  const arms = [];
  for (const s of [-1, 1]) {
    const shoulder = new THREE.Group(); shoulder.position.set(s * 0.29, 0.62, 0); spine.add(shoulder);
    mesh(new THREE.CapsuleGeometry(0.075, 0.24, 6, 12), shirt, shoulder, 0, -0.16, 0);
    const elbow = new THREE.Group(); elbow.position.set(0, -0.33, 0); shoulder.add(elbow);
    mesh(new THREE.CapsuleGeometry(0.065, 0.22, 6, 12), skin, elbow, 0, -0.14, 0);
    const hand = mesh(new THREE.SphereGeometry(0.065, 14, 12), skin, elbow, 0, -0.3, 0);
    arms.push({ shoulder, elbow, hand, s });
  }
  // 足（座っている）
  const legs = [];
  for (const s of [-1, 1]) {
    const hip = new THREE.Group(); hip.position.set(s * 0.13, 0.02, 0); root.add(hip);
    mesh(new THREE.CapsuleGeometry(0.095, 0.36, 6, 12), pants, hip, 0, 0, 0.24).rotation.x = Math.PI / 2;
    const knee = new THREE.Group(); knee.position.set(0, 0, 0.45); hip.add(knee);
    mesh(new THREE.CapsuleGeometry(0.085, 0.36, 6, 12), pants, knee, 0, -0.24, 0);
    mesh(new THREE.BoxGeometry(0.13, 0.08, 0.24), std(0x222222), knee, 0, -0.48, 0.06);
    legs.push({ hip, knee });
  }

  const mug = opts.mug || null;
  const tmp = new THREE.Vector3();

  // ---------------------------------------------------------------- ポーズ
  function update(t, st) {
    const f = st.fatigue ?? 0;
    const acts = st.actions || [];
    const w = {}; let wsum = 0;
    for (const a of acts) {
      const len = a.len ?? ACTION_LEN[a.do] ?? 2.0;
      const v = weight(t, a.at, len);
      if (v > 0) { w[a.do] = Math.max(w[a.do] || 0, v); w[a.do + '_p'] = (t - a.at) / len; wsum += v; }
    }
    const base = 1 - Math.min(1, wsum);
    const sway = Math.sin(t * 0.9) * 0.05 * f + Math.sin(t * 2.3) * 0.02 * f;

    // 背中・首
    spine.rotation.x = 0.06 + 0.22 * f - 0.25 * (w.yawn || 0) - 0.2 * (w.stretch || 0);
    spine.rotation.z = sway * 0.6;
    let nx = 0.1 + 0.12 * f + sway, ny = Math.sin(t * 0.4) * 0.08, nz = sway * 0.8;
    if (w.nod) { // ゆっくり落ちて、はっと戻る
      const p = w.nod_p; const drop = p < 0.65 ? ease(p / 0.65) : 1 - ease((p - 0.65) / 0.12);
      nx += 0.75 * drop * w.nod;
    }
    if (w.look) ny += 0.9 * w.look * (st.look_dir ?? 1), nx -= 0.25 * w.look;
    if (w.fear) ny += Math.sin(w.fear_p * Math.PI * 5) * 0.8 * w.fear, nx -= 0.1 * w.fear;
    if (w.yawn) nx -= 0.45 * w.yawn;
    if (w.rub) nx += 0.18 * w.rub, nz += 0.15 * w.rub;
    if (w.sip) nx -= 0.25 * w.sip * Math.sin(Math.min(1, w.sip_p * 1.4) * Math.PI);
    neck.rotation.set(nx, ny, nz);

    // 顔
    const blink = (t % 3.7) < 0.13 ? 1 : 0;
    let closed = 0.08 + 0.55 * f + 0.1 * Math.max(0, Math.sin(t * 1.3)) * f;
    closed = Math.max(closed, blink);
    if (w.nod) closed = Math.max(closed, w.nod * (w.nod_p < 0.7 ? 1 : 0));
    if (w.yawn) closed = Math.max(closed, 0.9 * w.yawn);
    if (w.rub) closed = Math.max(closed, 0.85 * w.rub);
    if (w.fear) closed *= 1 - w.fear; // 怖くて目を見開く
    if (st.sleeping) closed = 1;
    for (const e of eyes) {
      e.lid.rotation.x = -1.25 + (1.25 + 1.62) * Math.min(1, closed); // -1.25=開く / 1.62=閉じる
      e.bag.material.opacity = 0.85 * f;
      e.brow.rotation.z = e.s * (0.25 * f + 0.35 * (w.fear || 0));
      e.brow.position.y = 0.095 + 0.02 * (w.fear || 0) - 0.01 * f;
      const look = (w.look || 0) * (st.look_dir ?? 1) * 0.012 + Math.sin(t * 0.7) * 0.004;
      e.pupil.position.x = look;
    }
    const open = Math.max(w.yawn ? Math.sin(Math.min(1, w.yawn_p * 1.1) * Math.PI) * w.yawn : 0, 0.15 * (w.fear || 0));
    mouth.scale.set(1 + 0.4 * open, 0.35 + 2.2 * open, 0.6);

    // 腕
    for (const a of arms) {
      // いつもの：キーボードを打つ
      const tap = Math.max(0, Math.sin(t * (9 - 4 * f) + (a.s > 0 ? 0 : 1.7))) * 0.12 * base * (st.typing === false ? 0 : 1);
      let sx = -1.15 + tap, sz = a.s * 0.12, ex = -0.55 - tap * 0.5;
      if (st.typing === false) sx = -0.25, ex = -0.25; // 手はひざの上
      if (w.yawn || w.stretch) { const k = Math.max(w.yawn || 0, w.stretch || 0); sx += (-2.7 - sx) * k; sz += (a.s * (w.stretch ? 0.9 : 0.25) - sz) * k; ex += (-0.15 - ex) * k; }
      if (w.rub && a.s > 0) { const k = w.rub; sx += (-1.9 - sx) * k; sz += (-0.55 - sz) * k; ex += (-2.1 - ex) * k + Math.sin(t * 16) * 0.12 * k; }
      if (w.sip && a.s > 0) { const lift = Math.sin(Math.min(1, w.sip_p * 1.2) * Math.PI); const k = w.sip; sx += (-1.3 - 0.55 * lift - sx) * k; sz += (-0.35 - sz) * k; ex += (-1.6 - 0.5 * lift - ex) * k; }
      if (w.fear) { const k = w.fear; sx += (-0.6 - sx) * k; ex += (-2.0 - ex) * k; sz += (a.s * 0.25 - sz) * k; }
      a.shoulder.rotation.set(sx, 0, sz);
      a.elbow.rotation.set(ex, 0, a.ez || 0);
    }
    // コーヒーカップは飲むときだけ右手にくっつく
    if (mug) {
      const k = w.sip || 0;
      root.updateMatrixWorld(true);
      arms[1].hand.getWorldPosition(tmp);
      mug.position.lerpVectors(mug.userData.home, tmp.add(new THREE.Vector3(0, 0.02, 0.06)), ease(k * 1.6));
    }
    // 立っている（クイズのスタジオ）
    if (st.standing) standPose(t, st, w);
    // 寝ている（ベッドで横になる）
    if (st.sleeping) {
      neck.rotation.set(0.05, 0.25, 0); mouth.scale.set(0.8, 0.5 + 0.25 * Math.max(0, Math.sin(t * 1.1)), 0.6);
      spine.rotation.x = 0; spine.scale.set(1, 1 + 0.025 * Math.sin(t * 1.1), 1 + 0.03 * Math.sin(t * 1.1));
      for (const a of arms) { a.shoulder.rotation.set(-0.15, 0, a.s * 0.15); a.elbow.rotation.set(-0.3, 0, 0); }
      for (const l of legs) { l.hip.rotation.x = Math.PI / 2; l.knee.rotation.x = -Math.PI / 2; } // 足をのばす
    } else spine.scale.set(1, 1, 1);
  }

  // 立ちポーズ。上の座りポーズを上書きする
  function standPose(t, st, w) {
    const breathe = Math.sin(t * 1.6);
    for (const l of legs) { l.hip.rotation.x = Math.PI / 2; l.knee.rotation.x = -Math.PI / 2; }
    const g = (k) => w[k] || 0, P = (k) => w[k + '_p'] || 0;
    // 背中・首
    spine.rotation.x = -0.02 + 0.03 * breathe * 0.3 + 0.75 * Math.sin(Math.min(1, P('bow') * 1.15) * Math.PI) * g('bow') - 0.12 * g('cheer');
    spine.rotation.z = Math.sin(t * 0.8) * 0.03 + 0.06 * Math.sin(t * 2.2) * g('wave');
    let nx = 0.02 + Math.sin(t * 0.7) * 0.03, ny = Math.sin(t * 0.45) * 0.12, nz = Math.sin(t * 0.6) * 0.04;
    nx -= 0.3 * g('point') + 0.18 * g('think') + 0.12 * g('nervous') + 0.2 * g('cheer');
    nz += 0.22 * g('think') + 0.12 * g('wave');
    ny += 0.25 * g('think') - 0.2 * g('point') * 0;
    if (g('nervous')) ny += Math.sin(t * 7) * 0.12 * g('nervous');
    if (g('cheer')) nz += Math.sin(t * 9) * 0.12 * g('cheer');
    neck.rotation.set(nx, ny * (1 - g('nervous') * 0.3), nz);
    // ジャンプ（バンザイ）
    const jump = g('cheer') * Math.abs(Math.sin(P('cheer') * Math.PI * 3)) * 0.28;
    root.position.y = (st.base_y ?? 1.0) + jump + 0.01 * breathe;
    // 目・まゆ・口
    const blink = (t % 3.3) < 0.12 ? 1 : 0;
    let closed = Math.max(0.05, blink);
    closed = Math.max(closed, 0.55 * g('cheer')); // にっこり
    closed *= 1 - 0.9 * g('nervous');
    for (const e of eyes) {
      e.lid.rotation.x = -1.25 + (1.25 + 1.62) * Math.min(1, closed);
      e.bag.material.opacity = 0;
      e.brow.rotation.z = e.s * (-0.25 * g('nervous') + 0.18 * g('think') * e.s);
      e.brow.position.y = 0.095 + 0.03 * g('nervous') + 0.025 * g('cheer') + 0.015 * g('point');
      e.pupil.position.x = 0.012 * g('think') + Math.sin(t * 0.7) * 0.004;
      e.pupil.position.y = 0.014 * (g('think') + g('point'));
    }
    const talk = st.talking ? 0.12 + 0.28 * Math.abs(Math.sin(t * 13)) * (0.6 + 0.4 * Math.sin(t * 3.1)) : 0;
    const open = Math.max(talk, 0.75 * g('cheer'), 0.25 * g('nervous') * (0.6 + 0.4 * Math.sin(t * 20)));
    mouth.scale.set(1.5 + 0.3 * open - 0.6 * g('think'), 0.35 + 1.4 * open, 0.6);
    // 腕
    for (const a of arms) {
      const R = a.s > 0;
      let sx = -0.08 + 0.03 * breathe, sz = a.s * 0.13, ex = -0.25, ez = 0;
      const mix = (k, tx, tz, te, tez = 0) => { sx += (tx - sx) * k; sz += (tz - sz) * k; ex += (te - ex) * k; ez += (tez - ez) * k; };
      if (st.talking && !Object.keys(w).length) { sx += -0.25 * (R ? 1 : 0.6) * (0.5 + 0.5 * Math.sin(t * 2.4 + a.s)); ex -= 0.5; }
      if (R && g('wave')) mix(g('wave'), -0.2, a.s * 2.55, -0.3 + 0.0, a.s * (0.45 + 0.45 * Math.sin(t * 11)));
      if (g('think')) R ? mix(g('think'), -1.45, -0.42, -2.25) : mix(g('think'), -0.95, 0.55, -1.35);
      if (R && g('point')) mix(g('point'), -2.55, a.s * 0.22, -0.05);
      if (!R && g('point')) mix(g('point'), -0.2, a.s * 0.2, -0.3);
      if (g('nervous')) mix(g('nervous'), -0.85 + Math.sin(t * 18) * 0.04, -a.s * 0.32, -1.25);
      if (g('cheer')) mix(g('cheer'), -0.35 + Math.sin(t * 9 + a.s) * 0.12, a.s * 2.75, -0.15);
      if (g('bow')) mix(g('bow'), -0.25, a.s * 0.05, -0.1);
      a.shoulder.rotation.set(sx, 0, sz);
      a.elbow.rotation.set(ex, 0, ez);
    }
  }

  return { root, head, update };
}
