// もしもシリーズの3Dシミュレーション（three.js）。
// どの場面も t（秒）だけで絵が決まる（同じ t なら毎回同じ絵）ので、1コマずつ書き出せる。
//
// 場面:
//   earth : 自転する地球。昼と夜、夜側の街の明かり。params: hours（何時間ぶん回すか）, start_hour
//   room  : 眠らない人の部屋のタイムラプス。窓の外が昼→夜と変わり、時計が回る。
//           params: start_hour, hours, nod（居眠りでカクッとなる）, face（normal/tired）
//   brain : 脳。mode: clean（老廃物が流れ出る）/ dirty（たまっていく）
import * as THREE from './three.module.min.js';
import { makeCharacter } from './character.js';
import { makeProp } from './props.js';

const NOISE = /* glsl */`
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+10.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0); const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy)); vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz); vec3 l=1.0-g; vec3 i1=min(g.xyz,l.zxy); vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx; vec3 x2=x0-i2+C.yyy; vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857; vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z); vec4 x_=floor(j*ns.z); vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy; vec4 y=y_*ns.x+ns.yyyy; vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy); vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0; vec4 s1=floor(b1)*2.0+1.0; vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy; vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x); vec3 p1=vec3(a0.zw,h.y); vec3 p2=vec3(a1.xy,h.z); vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x; p1*=norm.y; p2*=norm.z; p3*=norm.w;
  vec4 m=max(0.5-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0); m=m*m;
  return 105.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}
float fbm(vec3 p){float f=0.0,a=0.5;for(int i=0;i<5;i++){f+=a*snoise(p);p*=2.03;a*=0.5;}return f;}
`;

// 決まった乱数（同じ seed なら同じ並び）
function rand(seed) {
  let s = seed >>> 0;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
}

function starfield(n = 1500, r = 60) {
  const r_ = rand(7), pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const u = r_() * 2 - 1, th = r_() * Math.PI * 2, s = Math.sqrt(1 - u * u);
    pos.set([r * s * Math.cos(th), r * u, r * s * Math.sin(th)], i * 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  return new THREE.Points(g, new THREE.PointsMaterial({ color: 0xffffff, size: 0.12, sizeAttenuation: true }));
}

// ------------------------------------------------------------------ 地球
function earth(p) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x02030a);
  const camera = new THREE.PerspectiveCamera(32, 16 / 9, 0.1, 200);
  scene.add(starfield());
  const sun = new THREE.Vector3(1, 0.25, 0.6).normalize();

  const mat = new THREE.ShaderMaterial({
    uniforms: { sunDir: { value: sun } },
    vertexShader: `varying vec3 vP; varying vec3 vN; varying vec3 vW;
      void main(){ vP=position; vN=normalize(mat3(modelMatrix)*normal);
        vec4 w=modelMatrix*vec4(position,1.0); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`,
    fragmentShader: NOISE + `uniform vec3 sunDir; varying vec3 vP; varying vec3 vN; varying vec3 vW;
      void main(){
        vec3 n=normalize(vN); float h=fbm(vP*1.7+vec3(3.1,1.7,0.4));
        float land=smoothstep(0.03,0.07,h);
        float lat=abs(normalize(vP).y);
        vec3 ocean=mix(vec3(0.01,0.06,0.20),vec3(0.03,0.22,0.45),smoothstep(-0.25,0.05,h));
        vec3 green=mix(vec3(0.10,0.34,0.12),vec3(0.50,0.42,0.24),smoothstep(0.55,0.95,snoise(vP*3.0)*0.5+0.5-lat*0.2));
        vec3 col=mix(ocean,green,land);
        col=mix(col,vec3(0.95),smoothstep(0.78,0.86,lat));
        float d=dot(n,sunDir); float day=smoothstep(-0.08,0.25,d);
        vec3 V=normalize(cameraPosition-vW); vec3 H=normalize(V+sunDir);
        float spec=pow(max(dot(n,H),0.0),60.0)*(1.0-land)*0.6;
        vec3 lit=col*(0.06+1.1*max(d,0.0))+spec*day;
        float city=land*(1.0-smoothstep(0.78,0.86,lat))*smoothstep(0.72,0.86,snoise(vP*48.0)*0.5+0.5+snoise(vP*6.0)*0.22);
        vec3 lights=vec3(1.0,0.75,0.35)*city*2.2*(1.0-day);
        float rim=pow(1.0-max(dot(n,V),0.0),3.0);
        gl_FragColor=vec4(lit+lights+vec3(0.25,0.5,1.0)*rim*0.6*(0.2+day),1.0);
      }`,
  });
  const globe = new THREE.Mesh(new THREE.SphereGeometry(1, 128, 96), mat);
  globe.rotation.z = 0.41; // 地軸の傾き
  const spin = new THREE.Group(); spin.add(globe); scene.add(spin);

  const cloudMat = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, uniforms: { sunDir: { value: sun } },
    vertexShader: `varying vec3 vP; varying vec3 vN; void main(){ vP=position; vN=normalize(mat3(modelMatrix)*normal); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}`,
    fragmentShader: NOISE + `uniform vec3 sunDir; varying vec3 vP; varying vec3 vN;
      void main(){ float c=smoothstep(0.15,0.55,fbm(vP*2.4+vec3(8.0))); float d=max(dot(normalize(vN),sunDir),0.0);
        gl_FragColor=vec4(vec3(1.0)*(0.08+0.95*d),c*0.75); }`,
  });
  const clouds = new THREE.Mesh(new THREE.SphereGeometry(1.012, 96, 64), cloudMat);
  clouds.rotation.z = 0.41; scene.add(clouds);

  const atm = new THREE.Mesh(new THREE.SphereGeometry(1.09, 64, 48), new THREE.ShaderMaterial({
    side: THREE.BackSide, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    uniforms: { sunDir: { value: sun } },
    vertexShader: `varying vec3 vN; varying vec3 vW; void main(){ vN=normalize(mat3(modelMatrix)*normal); vec4 w=modelMatrix*vec4(position,1.0); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `uniform vec3 sunDir; varying vec3 vN; varying vec3 vW;
      void main(){ vec3 V=normalize(cameraPosition-vW); float r=pow(0.72-dot(normalize(vN),V),3.0);
        float d=0.25+0.75*smoothstep(-0.3,0.6,dot(normalize(vN),sunDir)); gl_FragColor=vec4(vec3(0.3,0.6,1.0)*r*2.2*d,1.0); }`,
  }));
  scene.add(atm);

  const hours = p.hours ?? 24, start = p.start_hour ?? 6;
  return {
    scene, camera,
    update(t, dur) {
      const h = start + hours * (t / dur);
      spin.rotation.y = (h / 24) * Math.PI * 2;
      clouds.rotation.y = spin.rotation.y * 1.08 + 0.3;
      const k = smooth(t / dur);
      const a = -1.3 + 1.7 * k;
      const dist = (p.dist ?? 5.6) + 5.5 * (1 - k);
      camera.position.set(Math.sin(a) * dist, 0.25 + 1.6 * (1 - k), Math.cos(a) * dist);
      camera.lookAt(0, 0.28 * k, 0);
    },
  };
}

// ------------------------------------------------------------------ 部屋（タイムラプス）
function skyColor(h) {
  // h: 0〜24時。昼は青、夕方はオレンジ、夜は紺
  const stops = [[0, 0x0b1026], [5, 0x1b2550], [6.5, 0xf2a65a], [8, 0x8ec5ff], [16, 0x8ec5ff], [18, 0xf08a4b], [19.5, 0x1b2550], [24, 0x0b1026]];
  for (let i = 0; i < stops.length - 1; i++) {
    const [h0, c0] = stops[i], [h1, c1] = stops[i + 1];
    if (h >= h0 && h <= h1) return new THREE.Color(c0).lerp(new THREE.Color(c1), (h - h0) / (h1 - h0));
  }
  return new THREE.Color(0x0b1026);
}

// カメラの動き：始まり→終わりへ、なめらかに（少しだけ手持ちのゆれ）
const smooth = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * x * (x * (x * 6 - 15) + 10));
function camMove(camera, t, dur, from, to, lookFrom, lookTo, shake = 0.01) {
  const k = smooth(t / dur);
  const v = (A, B) => A.map((x, i) => x + (B[i] - x) * k);
  const P = v(from, to), L = v(lookFrom, lookTo || lookFrom);
  camera.position.set(P[0] + Math.sin(t * 1.7) * shake, P[1] + Math.sin(t * 2.3 + 1) * shake, P[2]);
  camera.lookAt(L[0], L[1], L[2]);
}

const ROOM_CAMS = {
  push:  { from: [0, 2.2, 5.6], to: [0.15, 1.9, 2.0], look: [0, 1.35, -0.6], lookTo: [0, 1.55, -0.6] },
  face:  { from: [0.8, 1.74, 1.0], to: [0.42, 1.68, 0.42], look: [0, 1.56, -0.6] },
  orbit: { orbit: [-0.95, 0.85], r: 4.4, y: 2.2, look: [0, 1.3, -0.6] },
  wide:  { from: [-2.8, 3.3, 4.8], to: [2.2, 2.4, 4.2], look: [-0.2, 1.3, -0.8] },
  pull:  { from: [0.45, 1.85, 0.6], to: [0, 2.4, 5.4], look: [0, 1.6, -0.6], lookTo: [0, 1.3, -0.6] },
  bed:   { from: [0.4, 2.8, 2.6], to: [-1.6, 1.9, 0.6], look: [-2.8, 0.9, -0.9], lookTo: [-2.95, 1.0, -1.5] },
};

function room(p) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, 16 / 9, 0.05, 100);
  const std = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.85, ...o });
  const box = (w, h, d, m, x, y, z, parent = scene) => { const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); b.position.set(x, y, z); b.castShadow = b.receiveShadow = true; parent.add(b); return b; };

  // 部屋（奥の壁に窓と時計。手前がカメラ）
  box(10, 0.1, 9, std(0xc9a27a), 0, -0.05, 1);
  const wallM = std(0xe8e1d6);
  box(10, 5, 0.1, wallM, 0, 2.5, -2.3).castShadow = false;
  const sideM = std(0xdcd4c7);
  box(0.1, 5, 9, sideM, -4.2, 2.5, 1);
  box(0.1, 5, 9, sideM, 4.2, 2.5, 1);
  const skyM = new THREE.MeshBasicMaterial({ color: 0x8ec5ff });
  const sky = new THREE.Mesh(new THREE.PlaneGeometry(2.0, 1.5), skyM); sky.position.set(1.4, 2.45, -2.24); scene.add(sky);
  const frameM = std(0xffffff);
  box(2.2, 0.1, 0.12, frameM, 1.4, 3.25, -2.2); box(2.2, 0.1, 0.12, frameM, 1.4, 1.65, -2.2);
  box(0.1, 1.7, 0.12, frameM, 0.35, 2.45, -2.2); box(0.1, 1.7, 0.12, frameM, 2.45, 2.45, -2.2); box(0.06, 1.6, 0.1, frameM, 1.4, 2.45, -2.2);
  const orb = new THREE.Mesh(new THREE.CircleGeometry(0.15, 32), new THREE.MeshBasicMaterial({ color: 0xfff3c4 })); scene.add(orb);
  // 時計
  const clockFace = new THREE.Mesh(new THREE.CircleGeometry(0.34, 48), std(0xffffff)); clockFace.position.set(-1.1, 2.75, -2.24); scene.add(clockFace);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(0.35, 0.03, 12, 48), std(0x333344)); ring.position.copy(clockFace.position); scene.add(ring);
  const hand = (len, w) => { const g = new THREE.Group(); const m = new THREE.Mesh(new THREE.BoxGeometry(w, len, 0.02), new THREE.MeshBasicMaterial({ color: 0x222233 })); m.position.y = len / 2; g.add(m); g.position.set(-1.1, 2.75, -2.22); scene.add(g); return g; };
  const hourH = hand(0.18, 0.045), minH = hand(0.28, 0.028);
  // 机・ノートパソコン・カップ
  const wood = std(0x8a5a3b);
  box(1.9, 0.07, 0.95, wood, 0, 1.02, 0.05);
  for (const [x, z] of [[-0.88, -0.36], [0.88, -0.36], [-0.88, 0.46], [0.88, 0.46]]) box(0.07, 1.02, 0.07, wood, x, 0.51, z);
  box(0.85, 0.035, 0.55, std(0x3a3f4b), 0, 1.075, -0.05);
  const lap = new THREE.Group(); lap.position.set(0, 1.09, 0.18); lap.rotation.x = 0.5; scene.add(lap);
  box(0.8, 0.44, 0.03, std(0xb8bcc8, { metalness: 0.6, roughness: 0.35 }), 0, 0.22, 0, lap);
  const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.74, 0.4), new THREE.MeshBasicMaterial({ color: 0x9cc8ff })); scr.position.set(0, 0.22, -0.017); scr.rotation.y = Math.PI; lap.add(scr);
  const screenLight = new THREE.PointLight(0xa8c8ff, 1.0, 2.5, 2); screenLight.position.set(0, 1.45, -0.05); scene.add(screenLight);
  const mug = new THREE.Group(); scene.add(mug);
  const mb = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.055, 0.13, 20), std(0xffffff)); mb.castShadow = true; mug.add(mb);
  const coffee = new THREE.Mesh(new THREE.CircleGeometry(0.052, 20), std(0x4a2c1a)); coffee.rotation.x = -Math.PI / 2; coffee.position.y = 0.06; mug.add(coffee);
  mug.userData.home = new THREE.Vector3(0.62, 1.12, 0.08); mug.position.copy(mug.userData.home);
  // いす
  box(0.62, 0.07, 0.6, std(0x444a5a), 0, 0.58, -0.62);
  box(0.62, 0.8, 0.07, std(0x444a5a), 0, 1.0, -0.95);
  box(0.06, 0.58, 0.06, std(0x333333), 0, 0.29, -0.62);
  // ベッド（左）
  box(1.9, 0.42, 2.8, std(0x6b4a36), -2.95, 0.22, -0.7);
  box(1.8, 0.2, 2.7, std(0xf5f5f5), -2.95, 0.53, -0.7);
  const blanket = box(1.82, 0.16, 1.8, std(0x5b7bd5), -2.95, 0.7, -0.2);
  box(0.8, 0.16, 0.45, std(0xffffff), -2.95, 0.72, -1.8);
  // 床置きのライト（右）
  box(0.05, 2.0, 0.05, std(0x333333), 2.9, 1.0, -1.2);
  const shade = new THREE.Mesh(new THREE.ConeGeometry(0.3, 0.35, 24, 1, true), std(0xfff1d0, { side: THREE.DoubleSide, emissive: 0xffc27a, emissiveIntensity: 0 }));
  shade.position.set(2.9, 2.05, -1.2); scene.add(shade);
  // 幻覚の影（部屋のすみに立つ黒い人影）
  const ghostM = new THREE.MeshBasicMaterial({ color: 0x05050a, transparent: true, opacity: 0 });
  const ghost = new THREE.Group(); ghost.position.set(-2.0, 0, -1.95); scene.add(ghost);
  const gb = new THREE.Mesh(new THREE.CapsuleGeometry(0.3, 1.2, 8, 16), ghostM); gb.position.y = 0.95; ghost.add(gb);
  const gh = new THREE.Mesh(new THREE.SphereGeometry(0.24, 20, 16), ghostM); gh.position.y = 1.95; ghost.add(gh);

  // 主人公
  const ch = makeCharacter({ mug });
  scene.add(ch.root);
  if (p.sleeping) { ch.root.position.set(-2.95, 0.86, -0.62); ch.root.rotation.set(-Math.PI / 2, 0, 0); blanket.position.set(-2.95, 0.95, 0.05); blanket.scale.set(1, 2.5, 1.15); }
  else ch.root.position.set(0, 0.62, -0.6);

  // 光
  const hemi = new THREE.HemisphereLight(0xbfd4ff, 0x3a2a20, 0.35); scene.add(hemi);
  const amb = new THREE.AmbientLight(0xfff4e6, 0); scene.add(amb);
  const sunL = new THREE.DirectionalLight(0xffffff, 2.0); sunL.castShadow = true; sunL.shadow.mapSize.set(1024, 1024);
  Object.assign(sunL.shadow.camera, { left: -6, right: 6, top: 6, bottom: -6 });
  scene.add(sunL); scene.add(sunL.target);
  const lamp = new THREE.PointLight(0xffc27a, 0, 10, 1.5); lamp.position.set(2.9, 1.95, -1.0); lamp.castShadow = true; scene.add(lamp);

  const start = p.start_hour ?? 7, hours = p.hours ?? 1;
  const fat = Array.isArray(p.fatigue) ? p.fatigue : [p.fatigue ?? 0, p.fatigue ?? 0];
  const cam = ROOM_CAMS[p.cam || (p.sleeping ? 'bed' : 'push')];
  const halluc = p.halluc ?? 0;
  return {
    scene, camera,
    update(t, dur) {
      const k = t / dur;
      const H = start + hours * k, h = ((H % 24) + 24) % 24;
      skyM.color = skyColor(h);
      const ang = ((h - 6) / 12) * Math.PI, up = Math.sin(ang), isDay = h >= 6 && h <= 18;
      orb.position.set(1.4 + 0.8 * Math.cos(ang) * (isDay ? 1 : -1), 1.95 + 1.0 * Math.abs(up), -2.26);
      orb.material.color.set(isDay ? 0xfff3c4 : 0xdfe6ff);
      const dayK = Math.max(0, up);
      sunL.intensity = 2.6 * dayK; sunL.color = skyColor(h).lerp(new THREE.Color(0xffffff), 0.6);
      sunL.position.set(1.4 + 2 * Math.cos(ang), 2 + 4 * dayK, -6); sunL.target.position.set(0, 0, 1);
      let lampOn = p.sleeping ? 0 : (1 - Math.min(1, dayK * 3));
      if (halluc) lampOn *= 0.55 + 0.45 * (Math.sin(t * 23) > -0.6 ? 1 : 0.1); // ちらつく
      lamp.intensity = 7 * lampOn; shade.material.emissiveIntensity = 1.2 * lampOn;
      hemi.intensity = 0.15 + 0.95 * dayK; amb.intensity = 0.9 * dayK + 0.12;
      screenLight.intensity = p.sleeping ? 0 : 0.9 + 0.15 * Math.sin(t * 6);
      scr.material.color.set(p.sleeping ? 0x111111 : 0x9cc8ff);
      scene.background = skyColor(h).multiplyScalar(0.18);
      hourH.rotation.z = -(H % 12) / 12 * Math.PI * 2; minH.rotation.z = -(H % 1) * Math.PI * 2;
      // 幻覚：人影が現れては消え、壁の色がゆらぐ
      if (halluc) {
        const g = Math.max(0, Math.sin(t * 0.9)) ** 3;
        ghostM.opacity = halluc * 0.85 * g;
        ghost.position.x = -2.0 + Math.sin(t * 0.5) * 0.25;
        wallM.color.setHSL(0.08 + 0.7 * halluc * (0.5 + 0.5 * Math.sin(t * 1.3)) * 0.15, 0.25 * halluc, 0.85 - 0.25 * halluc);
      }
      ch.update(t, { fatigue: fat[0] + (fat[1] - fat[0]) * k, actions: p.actions || [], look_dir: p.look_dir ?? -1,
                     sleeping: !!p.sleeping, typing: p.typing });
      if (cam.orbit) {
        const a = cam.orbit[0] + (cam.orbit[1] - cam.orbit[0]) * smooth(k);
        camera.position.set(Math.sin(a) * cam.r, cam.y, Math.cos(a) * cam.r - 0.6); camera.lookAt(...cam.look);
      } else camMove(camera, t, dur, cam.from, cam.to, cam.look, cam.lookTo, 0.012);
    },
  };
}

// ------------------------------------------------------------------ 夜の道路（徹夜で運転）
function car(p) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x05070f);
  scene.fog = new THREE.Fog(0x05070f, 8, 45);
  const camera = new THREE.PerspectiveCamera(45, 16 / 9, 0.1, 100);
  const std = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.8, ...o });
  scene.add(new THREE.HemisphereLight(0x8090c0, 0x202020, 1.1));
  const road = new THREE.Mesh(new THREE.PlaneGeometry(9, 200), std(0x2a2c33)); road.rotation.x = -Math.PI / 2; road.receiveShadow = true; scene.add(road);
  const grass = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), std(0x0f1a12)); grass.rotation.x = -Math.PI / 2; grass.position.y = -0.01; scene.add(grass);
  const lines = [];
  for (let i = 0; i < 40; i++) { const l = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.01, 2.2), new THREE.MeshBasicMaterial({ color: 0xf2f2f2 })); l.position.set(0, 0.01, -i * 5); scene.add(l); lines.push(l); }
  for (const s of [-1, 1]) { const e = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.01, 200), new THREE.MeshBasicMaterial({ color: 0xffffff })); e.position.set(s * 4.2, 0.01, -60); scene.add(e); }
  const poles = [];
  for (let i = 0; i < 10; i++) {
    const g = new THREE.Group(); const s = i % 2 ? 1 : -1;
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.09, 5, 10), std(0x666a75)); pole.position.y = 2.5; g.add(pole);
    const arm = new THREE.Mesh(new THREE.BoxGeometry(1.4, 0.08, 0.08), std(0x666a75)); arm.position.set(-s * 0.7, 5, 0); g.add(arm);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.16, 12, 10), new THREE.MeshBasicMaterial({ color: 0xffd9a0 })); bulb.position.set(-s * 1.3, 4.9, 0); g.add(bulb);
    const L = new THREE.PointLight(0xffc98a, 30, 18, 1.4); L.position.set(-s * 1.3, 4.6, 0); g.add(L);
    g.position.set(s * 5.2, 0, -i * 12); scene.add(g); poles.push(g);
  }
  // 車
  const carG = new THREE.Group(); scene.add(carG);
  const body = new THREE.Mesh(new THREE.BoxGeometry(1.9, 0.55, 4.2), std(0xd23b3b, { metalness: 0.4, roughness: 0.4 })); body.position.y = 0.55; body.castShadow = true; carG.add(body);
  const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.5, 2.0), std(0x1d2633, { metalness: 0.6, roughness: 0.2 })); cabin.position.set(0, 1.05, 0.2); carG.add(cabin);
  const wheels = [];
  for (const [x, z] of [[-0.95, 1.35], [0.95, 1.35], [-0.95, -1.35], [0.95, -1.35]]) {
    const w = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.36, 0.28, 18), std(0x111111)); w.rotation.z = Math.PI / 2; w.position.set(x, 0.36, z); carG.add(w); wheels.push(w);
  }
  for (const s of [-1, 1]) {
    const hl = new THREE.Mesh(new THREE.SphereGeometry(0.12, 12, 10), new THREE.MeshBasicMaterial({ color: 0xffffee })); hl.position.set(s * 0.65, 0.62, -2.1); carG.add(hl);
    const tl = new THREE.Mesh(new THREE.BoxGeometry(0.35, 0.12, 0.05), new THREE.MeshBasicMaterial({ color: 0xff2020 })); tl.position.set(s * 0.65, 0.65, 2.11); carG.add(tl);
    const sp = new THREE.SpotLight(0xfff3d0, 120, 45, 0.45, 0.5, 1.0); sp.position.set(s * 0.65, 0.65, -2.1); sp.target.position.set(s * 0.8, 0, -14); carG.add(sp); carG.add(sp.target);
  }
  const speed = p.speed ?? 16;
  return {
    scene, camera,
    update(t, dur) {
      const d = t * speed;
      lines.forEach((l, i) => { l.position.z = ((i * 5 + d) % 200) - 160; });
      poles.forEach((g, i) => { g.position.z = ((i * 12 + d) % 120) - 100; });
      for (const w of wheels) w.rotation.x = -d / 0.36;
      // 居眠り運転：だんだん車線からはみ出して、はっと戻る
      let x = 1.9 + Math.sin(t * 0.7) * 0.15;
      if (p.swerve) { const ph = (t % 4.5) / 4.5; x += ph < 0.75 ? -2.6 * ph * ph : -2.6 * 0.5625 * (1 - (ph - 0.75) / 0.25) ** 2; }
      const prevX = carG.position.x; carG.position.set(x, 0, 0); carG.rotation.y = (prevX - x) * 2.5;
      const k = t / dur;
      camera.position.set(x * 0.7 + 1.6 - 2.5 * k, 2.4 - 0.6 * k, 7.5 - 2.0 * k);
      camera.lookAt(x * 0.6, 0.8, -6);
    },
  };
}

// ------------------------------------------------------------------ 脳
function brain(p) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x070a1a);
  const camera = new THREE.PerspectiveCamera(34, 16 / 9, 0.1, 100);
  scene.add(starfield(800, 40));
  const mat = new THREE.ShaderMaterial({
    uniforms: { dirt: { value: 0 } },
    vertexShader: NOISE + `varying float vD; varying vec3 vN; varying vec3 vW; varying vec3 vP;
      float gy(vec3 p){ float nz=snoise(p*vec3(4.2,5.2,3.6))+0.35*snoise(p*9.0); return smoothstep(0.0,0.42,abs(nz)); }
      vec3 disp(vec3 p){ vec3 n=normalize(p); float mid=exp(-p.x*p.x*110.0);
        float d=0.07*gy(p)-0.035-0.2*mid; return (n+n*d)*vec3(0.92,0.8,1.12); }
      void main(){ vec3 p=normalize(position); vec3 q=disp(p);
        vec3 t1=normalize(cross(p,abs(p.y)<0.95?vec3(0.0,1.0,0.0):vec3(1.0,0.0,0.0))); vec3 t2=cross(p,t1);
        float e=0.006; vec3 qa=disp(normalize(p+t1*e)); vec3 qb=disp(normalize(p+t2*e));
        vec3 nn=normalize(cross(qa-q,qb-q)); if(dot(nn,q)<0.0) nn=-nn;
        float mid=exp(-p.x*p.x*110.0); vD=gy(p)-mid*1.5; vP=p;
        vN=normalize(mat3(modelMatrix)*nn); vec4 w=modelMatrix*vec4(q,1.0); vW=w.xyz;
        gl_Position=projectionMatrix*viewMatrix*w; }`,
    fragmentShader: NOISE + `uniform float dirt; varying float vD; varying vec3 vN; varying vec3 vW; varying vec3 vP;
      void main(){ vec3 n=normalize(vN); vec3 L=normalize(vec3(0.6,0.8,0.7)); vec3 V=normalize(cameraPosition-vW);
        vec3 base=mix(vec3(0.55,0.22,0.30),vec3(0.98,0.64,0.68),smoothstep(0.0,0.7,vD));
        float spot=smoothstep(0.35,0.75,snoise(vP*9.0)*0.5+0.5)*dirt;
        base=mix(base,vec3(0.42,0.36,0.22),spot);
        float l=0.35+0.75*max(dot(n,L),0.0); float rim=pow(1.0-max(dot(n,V),0.0),2.5);
        gl_FragColor=vec4(base*l+vec3(1.0,0.7,0.75)*rim*0.35,1.0); }`,
  });
  const b = new THREE.Mesh(new THREE.SphereGeometry(1, 256, 192), mat); scene.add(b);

  // 粒（老廃物）
  const N = 900, r_ = rand(11);
  const seeds = Array.from({ length: N }, () => { const u = r_() * 2 - 1, th = r_() * Math.PI * 2, s = Math.sqrt(1 - u * u); return [s * Math.cos(th), u, s * Math.sin(th), r_(), r_()]; });
  const pos = new Float32Array(N * 3), g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const dirty = p.mode === 'dirty';
  const pts = new THREE.Points(g, new THREE.PointsMaterial({ color: dirty ? 0xb59a5a : 0x7fd0ff, size: dirty ? 0.045 : 0.06, transparent: true, opacity: 0.95, depthWrite: false, blending: dirty ? THREE.NormalBlending : THREE.AdditiveBlending }));
  scene.add(pts);
  return {
    scene, camera,
    update(t, dur) {
      const k = t / dur;
      for (let i = 0; i < N; i++) {
        const [x, y, z, ph, sp] = seeds[i];
        let r;
        if (dirty) { r = (ph < k * 1.2) ? 1.08 + 0.05 * sp : 0; }            // 時間とともに表面にたまっていく
        else { r = 0.6 + (((t * (0.25 + 0.35 * sp)) + ph) % 1) * 1.8; }    // 中から外へ流れ出ていく
        pos.set([x * r * 0.92, y * r * 0.8, z * r * 1.12], i * 3);
      }
      g.attributes.position.needsUpdate = true;
      mat.uniforms.dirt.value = dirty ? Math.min(1, k * 1.3) : 0;
      b.rotation.y = 0.4 + t * 0.15; pts.rotation.y = b.rotation.y;
      const pulse = 1 + 0.02 * Math.sin(t * 2.4); b.scale.setScalar(pulse);
      const a = -0.9 + 1.9 * smooth(k), r = 7.0 - 2.2 * smooth(k);
      camera.position.set(Math.sin(a) * r, 1.8 - 1.2 * smooth(k), Math.cos(a) * r); camera.lookAt(0, 0.1, 0);
    },
  };
}


// ------------------------------------------------------------------ クイズのスタジオ（縦長）
// params: date {month, day, weekday, prev_day, prev_weekday}, accent [r,g,b]
//         segs [{t: 始まり秒, d: 長さ, k: hook/item/question/countdown/reveal/outro, talk: [始, 終] }]
function canvasTex(w, h, draw) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const tx = new THREE.CanvasTexture(c); tx.colorSpace = THREE.SRGBColorSpace; tx.anisotropy = 4;
  return tx;
}
const JP_FONT = '"Noto Sans CJK JP","Noto Sans JP","Hiragino Sans",sans-serif';
function calendarPage(month, day, weekday) {
  return canvasTex(512, 600, (g, w, h) => {
    g.fillStyle = '#fffdf7'; g.fillRect(0, 0, w, h);
    g.fillStyle = '#e8473f'; g.fillRect(0, 0, w, 150);
    g.fillStyle = '#ffffff'; g.font = `900 96px ${JP_FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(`${month}月`, w / 2, 80);
    const sun = weekday === '日' || weekday === '祝';
    g.fillStyle = sun ? '#e8473f' : weekday === '土' ? '#2f6fe0' : '#23232d';
    g.font = `900 300px ${JP_FONT}`; g.fillText(String(day), w / 2, 345);
    g.font = `700 64px ${JP_FONT}`; g.fillText(`${weekday}曜日`, w / 2, 530);
    g.strokeStyle = '#e6e0d2'; g.lineWidth = 6; g.strokeRect(3, 3, w - 6, h - 6);
  });
}

function studio(p) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 9 / 16, 0.05, 120);
  const acc = new THREE.Color(...(p.accent || [255, 214, 10]).map((v) => v / 255));
  scene.background = new THREE.Color(0x0d1030);
  scene.fog = new THREE.Fog(0x0d1030, 9, 26);
  const std = (c, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: 0.55, ...o });
  const add = (geo, mat, x = 0, y = 0, z = 0, parent = scene) => {
    const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true; parent.add(m); return m;
  };

  // 床と丸いステージ
  const floor = add(new THREE.PlaneGeometry(60, 60), std(0x1b1840, { roughness: 0.35, metalness: 0.3 }));
  floor.rotation.x = -Math.PI / 2;
  add(new THREE.CylinderGeometry(1.7, 1.8, 0.14, 64), std(0xf3f0ff, { roughness: 0.4 }), 0, 0.07, 0);
  const ringM = new THREE.MeshStandardMaterial({ color: acc, emissive: acc, emissiveIntensity: 1.2 });
  const ring = add(new THREE.TorusGeometry(1.76, 0.035, 12, 96), ringM, 0, 0.14, 0); ring.rotation.x = Math.PI / 2;

  // 奥の壁：グラデーションとネオンのアーチ
  const wallTex = canvasTex(256, 512, (g, w, h) => {
    const gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, '#2a1f6b'); gr.addColorStop(0.6, '#1a1648'); gr.addColorStop(1, '#0f0d2c');
    g.fillStyle = gr; g.fillRect(0, 0, w, h);
    g.fillStyle = 'rgba(255,255,255,0.05)';
    for (let y = 0; y < h; y += 16) for (let x = (y / 16) % 2 ? 8 : 0; x < w; x += 16) g.fillRect(x, y, 3, 3);
  });
  add(new THREE.PlaneGeometry(26, 14), new THREE.MeshStandardMaterial({ map: wallTex, roughness: 0.9 }), 0, 6, -5).castShadow = false;
  const neon = [];
  const neonCols = [0xff4fa3, 0x41d9ff, acc.getHex()];
  for (let i = 0; i < 3; i++) {
    const m = new THREE.MeshStandardMaterial({ color: neonCols[i], emissive: neonCols[i], emissiveIntensity: 1.5 });
    const a = add(new THREE.TorusGeometry(2.6 + i * 0.55, 0.05, 10, 120, Math.PI), m, 0, 0.0, -4.6 + i * 0.05);
    a.castShadow = false; neon.push(a);
  }
  // 縦の光の柱
  const bars = [];
  for (let i = 0; i < 8; i++) {
    const x = (i - 3.5) * 1.6; const m = new THREE.MeshBasicMaterial({ color: i % 2 ? 0x41d9ff : 0xff4fa3, transparent: true, opacity: 0.5 });
    const b = add(new THREE.BoxGeometry(0.08, 12, 0.08), m, x, 6, -4.9); b.castShadow = false; bars.push(b);
  }

  // カレンダー（日めくり）
  const d = p.date || { month: 1, day: 1, weekday: '月', prev_day: 31, prev_weekday: '日' };
  const cal = new THREE.Group(); cal.position.set(0, 3.25, -1.6); scene.add(cal);
  const CW = 1.3, CH = 1.52;
  add(new THREE.BoxGeometry(CW + 0.08, CH + 0.08, 0.16), std(0x7a4a2c), 0, 0, -0.1, cal);
  add(new THREE.BoxGeometry(CW + 0.12, 0.14, 0.24), std(0x2b2b33, { metalness: 0.6, roughness: 0.3 }), 0, CH / 2 + 0.05, 0, cal);
  const today = add(new THREE.PlaneGeometry(CW, CH), new THREE.MeshStandardMaterial({ map: calendarPage(d.month, d.day, d.weekday), roughness: 0.8 }), 0, 0, 0.0, cal);
  today.castShadow = false;
  const hinge = new THREE.Group(); hinge.position.set(0, CH / 2, 0.012); cal.add(hinge);
  const prevM = new THREE.MeshStandardMaterial({ map: calendarPage(d.prev_month ?? d.month, d.prev_day, d.prev_weekday), roughness: 0.8, side: THREE.DoubleSide, transparent: true });
  const prev = add(new THREE.PlaneGeometry(CW, CH), prevM, 0, -CH / 2, 0, hinge); prev.castShadow = false;
  const calLight = new THREE.PointLight(0xfff2dd, 4, 6, 1.6); calLight.position.set(0, 3.4, 0.2); scene.add(calLight);

  // 浮かぶ「？」と立体
  const qTex = canvasTex(256, 256, (g, w, h) => {
    g.font = `900 220px ${JP_FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.lineWidth = 18; g.strokeStyle = '#1a1648'; g.strokeText('?', w / 2, h / 2 + 10);
    g.fillStyle = '#ffffff'; g.fillText('?', w / 2, h / 2 + 10);
  });
  const qs = [];
  const r_ = rand(11);
  for (let i = 0; i < 7; i++) {
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: qTex, color: new THREE.Color().setHSL(r_(), 0.8, 0.7), transparent: true }));
    const side = i % 2 ? 1 : -1;
    sp.position.set(side * (1.6 + r_() * 1.4), 1.0 + r_() * 4.2, -2.5 + r_() * 1.5);
    const sc = 0.45 + r_() * 0.4; sp.scale.set(sc, sc, sc); sp.userData = { y: sp.position.y, ph: r_() * 6, sc };
    scene.add(sp); qs.push(sp);
  }
  const shapes = [];
  const geos = [new THREE.IcosahedronGeometry(0.28, 0), new THREE.TorusGeometry(0.22, 0.08, 12, 30), new THREE.OctahedronGeometry(0.28), new THREE.BoxGeometry(0.34, 0.34, 0.34)];
  for (let i = 0; i < 8; i++) {
    const c = new THREE.Color().setHSL((i * 0.13 + 0.05) % 1, 0.75, 0.6);
    const m = add(geos[i % 4], std(c, { roughness: 0.25, metalness: 0.3, emissive: c, emissiveIntensity: 0.15 }),
      (i % 2 ? 1 : -1) * (2.0 + r_() * 1.6), 0.6 + r_() * 5.0, -3.4 + r_() * 1.6);
    m.userData = { y: m.position.y, ph: r_() * 6, sp: 0.4 + r_() * 0.8 }; shapes.push(m);
  }

  // スポットライトの光の筋（動く）
  const beams = [];
  for (const [x, col] of [[-3.2, 0xff4fa3], [3.2, 0x41d9ff], [0, 0xffffff]]) {
    const g = new THREE.Group(); g.position.set(x, 8.5, -2.5); scene.add(g);
    const cone = new THREE.Mesh(new THREE.ConeGeometry(1.1, 9, 32, 1, true),
      new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: x === 0 ? 0.06 : 0.1, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
    cone.position.y = -4.5; g.add(cone); beams.push({ g, x, cone });
  }

  // 主人公
  const ch = makeCharacter({});
  const CHX = -0.42;
  ch.root.position.set(CHX, 1.0, 0.25); ch.root.rotation.y = 0.18; scene.add(ch.root);

  // 言葉のイメージの3D模型：光る台の上に浮かぶ
  const PX = 0.5, PY = 1.95, PZ = 0.45;
  const ped = new THREE.Group(); ped.position.set(PX, 0, PZ); scene.add(ped);
  add(new THREE.CylinderGeometry(0.26, 0.36, 1.3, 40), std(0xf3f0ff, { roughness: 0.35 }), 0, 0.65, 0, ped);
  const padM = new THREE.MeshStandardMaterial({ color: acc, emissive: acc, emissiveIntensity: 1.5 });
  add(new THREE.CylinderGeometry(0.28, 0.28, 0.03, 40), padM, 0, 1.315, 0, ped);
  const holoM = new THREE.MeshBasicMaterial({ color: acc, transparent: true, opacity: 0.12, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide });
  const holo = new THREE.Mesh(new THREE.CylinderGeometry(0.45, 0.3, 0.9, 40, 1, true), holoM); holo.position.y = 1.75; ped.add(holo);
  const sparkM = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide });
  const spark = new THREE.Mesh(new THREE.TorusGeometry(0.4, 0.025, 8, 60), sparkM); spark.rotation.x = Math.PI / 2; spark.position.y = 1.4; ped.add(spark);
  const propLight = new THREE.PointLight(0xffffff, 3, 3, 1.6); propLight.position.set(PX - 0.1, PY + 0.6, PZ + 0.8); scene.add(propLight);
  // 場面ごとの模型（同じ模型がつづく間はひとつながり）
  const props = [];
  for (const sg of (p.segs || [])) {
    if (!sg.prop) continue;
    const id = sg.prop.key + '|' + (sg.prop.word || '');
    const last = props[props.length - 1];
    if (last && last.id === id && Math.abs(last.b - sg.t) < 0.01) { last.b = sg.t + sg.d; continue; }
    const pr = makeProp(sg.prop.key, sg.prop.word || '', sg.prop.opt || {});
    pr.g.position.set(PX, PY - 0.4, PZ); pr.g.visible = false; scene.add(pr.g);
    props.push({ id, a: sg.t, b: sg.t + sg.d, ...pr });
  }

  // 光
  scene.add(new THREE.HemisphereLight(0xc8d4ff, 0x30244a, 0.9));
  const key = new THREE.SpotLight(0xffffff, 60, 20, 0.5, 0.6, 1.4);
  key.position.set(1.8, 6.5, 4.5); key.target.position.set(0, 1.4, 0); key.castShadow = true; key.shadow.mapSize.set(1024, 1024);
  scene.add(key); scene.add(key.target);
  const fill = new THREE.DirectionalLight(0xbfd0ff, 0.8); fill.position.set(-4, 3, 5); scene.add(fill);
  const rim = new THREE.PointLight(0xff6fb7, 6, 8, 1.5); rim.position.set(-1.5, 3, -1.5); scene.add(rim);
  const rim2 = new THREE.PointLight(0x41d9ff, 6, 8, 1.5); rim2.position.set(1.5, 3, -1.5); scene.add(rim2);

  // 紙ふぶき
  const N = 260;
  const conf = new THREE.InstancedMesh(new THREE.PlaneGeometry(0.07, 0.11), new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.6 }), N);
  conf.frustumCulled = false; scene.add(conf);
  const cr = rand(5), cdat = [];
  const palette = [0xff4fa3, 0x41d9ff, 0xffd60a, 0x7cf29c, 0xffffff, acc.getHex()];
  for (let i = 0; i < N; i++) {
    const side = i % 2 ? 1 : -1;
    cdat.push({ x: side * (1.2 + cr() * 0.6), y: 0.3, vx: -side * (0.6 + cr() * 2.2), vy: 6 + cr() * 4, vz: (cr() - 0.3) * 2.4,
                rs: [cr() * 9, cr() * 9, cr() * 9], ph: cr() * 6 });
    conf.setColorAt(i, new THREE.Color(palette[i % palette.length]));
  }
  const M4 = new THREE.Matrix4(), Q = new THREE.Quaternion(), E = new THREE.Euler(), V = new THREE.Vector3(), S = new THREE.Vector3();

  const segs = p.segs || [{ t: 0, d: 6, k: 'hook' }];
  // 場面の種類 → 主人公の動き
  const actions = [];
  for (const s of segs) {
    const A = (doo, off = 0.15, len) => actions.push({ do: doo, at: s.t + off, ...(len ? { len } : {}) });
    if (s.k === 'hook') A('wave', 1.4, 2.4);
    else if (s.k === 'item') A('point', 0.2, Math.min(2.8, s.d - 0.2));
    else if (s.k === 'question') A('think', 0.6, Math.max(2.0, s.d - 0.6));
    else if (s.k === 'countdown') A('nervous', 0.0, s.d);
    else if (s.k === 'reveal') A('cheer', 0.55, 2.4);
    else if (s.k === 'outro') { A('wave', 0.2, Math.min(2.4, s.d * 0.55)); A('bow', Math.max(0.6, s.d - 2.0), 1.8); }
  }
  const segAt = (t) => { let c = segs[0]; for (const s of segs) if (t >= s.t) c = s; return c; };
  const reveals = segs.filter((s) => s.k === 'reveal').map((s) => s.t + 0.55);
  const talks = segs.filter((s) => s.talk).map((s) => s.talk);

  // カメラ（縦長の画面の下側に主人公と模型、上側にカレンダー）
  // 場面ごとの「目標」を決め、ばねのように追いかけてなめらかに動かす
  const MAIN = { pos: [0.04, 2.4, 5.0], look: [0.04, 2.86, 0] };
  const PROP_CU = { pos: [PX - 0.1, PY + 0.62, PZ + 3.6], look: [PX - 0.1, PY + 0.82, PZ] }; // 模型のアップ
  const target = (t) => {
    const s = segAt(t), u = t - s.t, hasProp = !!s.prop;
    if (s.k === 'hook') return u < 1.7 ? [[0, 3.1, 3.4], [0, 3.25, -1.6]] : MAIN_ALT(u);
    if ((s.k === 'question' || s.k === 'item') && hasProp && u < 2.0) return [PROP_CU.pos, PROP_CU.look];
    if (s.k === 'question') return [[-0.05, 2.4, 4.85], [0.0, 2.85, 0]];
    if (s.k === 'countdown') return [[0.04, 2.38, 4.45], [0.04, 2.8, 0]];
    if (s.k === 'reveal') return u < 2.6 ? [[0.15, 2.4, 4.35], [0.12, 2.82, 0]] : [MAIN.pos, MAIN.look];
    if (s.k === 'outro') return [[0.04, 2.36, 4.5], [0.04, 2.82, 0]];
    return [MAIN.pos, MAIN.look];
  };
  const MAIN_ALT = () => [MAIN.pos, MAIN.look];
  // ばね（臨界減衰）で目標を追う。最初に全体の動きを計算しておく
  let path = null; const STEP = 1 / 120;
  function buildPath(dur) {
    path = []; const x = new Float64Array(6), v = new Float64Array(6); const [P0, L0] = target(0);
    x.set([...P0, ...L0]); const w = 4.2; let tt = 0;
    for (let i = 0; i <= Math.ceil(dur / STEP) + 2; i++) {
      path.push(Array.from(x));
      const [P, L] = target(tt); const goal = [...P, ...L];
      for (let k = 0; k < 4; k++) { const h = STEP / 4; for (let j = 0; j < 6; j++) { const a = w * w * (goal[j] - x[j]) - 2 * w * v[j]; v[j] += a * h; x[j] += v[j] * h; } }
      tt += STEP;
    }
  }
  const Pc = new THREE.Vector3(), Lc = new THREE.Vector3();
  const camAt = (t) => { const f = t / STEP, i = Math.min(path.length - 2, Math.floor(f)), r = f - i; return path[i].map((a, j) => a + (path[i + 1][j] - a) * r); };

  return {
    scene, camera,
    update(t, dur) {
      const s = segAt(t);
      if (!path) buildPath(dur);
      const C = camAt(t); Pc.set(C[0], C[1], C[2]); Lc.set(C[3], C[4], C[5]);
      // 正解のしゅんかんに少しゆれる
      let shake = 0.008;
      for (const r of reveals) if (t >= r && t < r + 0.5) shake += 0.05 * (1 - (t - r) / 0.5);
      camera.position.set(Pc.x + Math.sin(t * 1.7) * shake + Math.sin(t * 37) * (shake - 0.008), Pc.y + Math.sin(t * 2.3 + 1) * shake + Math.cos(t * 41) * (shake - 0.008), Pc.z);
      camera.lookAt(Lc);

      // 日めくり：前の日のページがめくれて今日になる
      const fk = smooth((t - 0.5) / 0.9);
      hinge.rotation.x = -fk * Math.PI * 0.92; prevM.opacity = 1 - smooth((t - 1.0) / 0.4);
      prev.visible = prevM.opacity > 0.01;
      cal.rotation.y = Math.sin(t * 0.5) * 0.06; cal.position.y = 3.25 + Math.sin(t * 1.1) * 0.03;

      // 光の演出
      let flash = 0;
      for (const r of reveals) if (t >= r) flash = Math.max(flash, Math.exp(-(t - r) * 2.2));
      const cd = s.k === 'countdown' ? Math.exp(-((t - s.t) % 1) * 5) : 0; // 1秒ごとに脈打つ
      ringM.emissiveIntensity = 1.0 + 3 * flash + 2 * cd + 0.3 * Math.sin(t * 3);
      neon.forEach((n, j) => { n.material.emissiveIntensity = 1.2 + 0.6 * Math.sin(t * 2 + j * 1.3) + 3 * flash; });
      bars.forEach((b, j) => { b.material.opacity = 0.25 + 0.25 * Math.max(0, Math.sin(t * 2.5 - j * 0.7)) + 0.4 * flash; });
      beams.forEach((b, j) => { b.g.rotation.z = (b.x === 0 ? 0 : Math.sin(t * 0.7 + j * 2) * 0.35 + (b.x > 0 ? 0.25 : -0.25)); b.cone.material.opacity = (b.x === 0 ? 0.05 : 0.09) + 0.15 * flash; });
      key.intensity = 60 + 50 * flash;
      for (const q of qs) { const u = q.userData; q.position.y = u.y + Math.sin(t * 0.9 + u.ph) * 0.15; q.material.rotation = Math.sin(t * 0.8 + u.ph) * 0.25; const sc = u.sc * (1 + 0.5 * flash); q.scale.set(sc, sc, sc); }
      for (const m of shapes) { const u = m.userData; m.position.y = u.y + Math.sin(t * u.sp + u.ph) * 0.2; m.rotation.set(t * u.sp, t * u.sp * 0.7 + u.ph, 0); }

      // 紙ふぶき（いちばん最近の正解発表から）
      let rt = -1; for (const r of reveals) if (t >= r) rt = t - r;
      conf.visible = rt >= 0 && rt < 3.6;
      if (conf.visible) {
        for (let n = 0; n < N; n++) {
          const c = cdat[n]; const tt = Math.max(0, rt - (n % 13) * 0.012);
          const drag = 1.6, f = (1 - Math.exp(-drag * tt)) / drag; // 空気の抵抗
          const x = c.x + c.vx * f + Math.sin(tt * 3 + c.ph) * 0.15 * tt;
          const y = c.y + c.vy * f - 3.0 * tt + 0.0;
          const z = 0.5 + c.vz * f;
          E.set(c.rs[0] * tt + c.ph, c.rs[1] * tt, c.rs[2] * tt); Q.setFromEuler(E);
          M4.compose(V.set(x, Math.max(0.16, y), z), Q, S.set(1, 1, 1)); conf.setMatrixAt(n, M4);
        }
        conf.instanceMatrix.needsUpdate = true;
      }

      // 模型：あらわれる（ポンとふくらむ）→ ゆっくり回る → 正解でジャンプして一回転 → しぼんで次へ
      const backOut = (x) => { x = Math.min(1, Math.max(0, x)); const c1 = 1.9; return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2; };
      let anyProp = 0;
      for (const pr of props) {
        const inK = backOut((t - pr.a - 0.05) / 0.55), outK = 1 - smooth((t - (pr.b - 0.3)) / 0.3);
        const k = t < pr.a ? 0 : Math.min(inK, outK);
        pr.g.visible = k > 0.002;
        if (!pr.g.visible) continue;
        anyProp = Math.max(anyProp, Math.min(1, k));
        let spin = 0, jump = 0;
        for (const r of reveals) if (r >= pr.a && r < pr.b) { const q = (t - r) / 0.9; if (q > 0 && q < 1.4) { spin += Math.PI * 2 * smooth(q); jump += Math.sin(Math.min(1, q) * Math.PI) * 0.35; } }
        const cdw = s.k === 'countdown' ? Math.sin(t * 14) * 0.06 : 0;
        pr.g.scale.setScalar(Math.max(0.001, k));
        pr.g.position.set(PX, PY - 0.4 + Math.sin(t * 1.4) * 0.05 + jump, PZ);
        pr.g.rotation.set(0, -0.35 + Math.sin(t * 0.6) * 0.55 + spin, cdw);
        pr.anim(t);
        if (t - pr.a < 0.9) { const q = (t - pr.a) / 0.9; spark.scale.setScalar(0.5 + q * 1.4); sparkM.opacity = (1 - q) * 0.9; }
      }
      if (!props.some((pr) => t - pr.a >= 0 && t - pr.a < 0.9)) sparkM.opacity = 0;
      holoM.opacity = 0.05 + 0.1 * anyProp + 0.03 * Math.sin(t * 4);
      padM.emissiveIntensity = 1.0 + 1.5 * anyProp + 2 * flash;

      const talking = talks.some(([a, b]) => t >= a && t <= b);
      ch.update(t, { standing: true, base_y: 1.0, talking, actions, fatigue: 0 });
      ch.root.position.x = CHX;
    },
  };
}

export const SCENES = { earth, room, brain, car, studio };
export { THREE };
