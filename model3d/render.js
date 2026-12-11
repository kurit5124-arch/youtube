// 3Dモデルのアニメーションを1コマずつ透過PNGに書き出す。
//   node model3d/render.js job.json
// job.json = {"model": "cat", "size": 900, "fps": 30,
//             "scenes": [{"action": "talk", "duration": 6.2, "mouth": [0, 0.3, ...（1コマごと）], "out": "dir"}]}
// Playwright は pip/npm どちらの環境でも使えるよう、require できなければ NODE_PATH を探す。
const fs = require("fs");
const path = require("path");
const http = require("http");

let chromium;
try { ({ chromium } = require("playwright")); } catch (e) { ({ chromium } = require("playwright-core")); }

const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const ROOT = __dirname;
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript" };

const server = http.createServer((req, res) => {
  const p = path.join(ROOT, decodeURIComponent(req.url.split("?")[0]));
  if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(p)] || "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
});

(async () => {
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const port = server.address().port;
  const size = job.size || 900, fps = job.fps || 30;
  // fullscreen: 背景まで3Dで描く縦長の画面（端をぼかさない）
  const width = job.width || size, height = job.height || size, full = !!job.fullscreen;
  const opts = { args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] };
  if (process.env.CHROMIUM_PATH) opts.executablePath = process.env.CHROMIUM_PATH;
  const browser = await chromium.launch(opts);
  const page = await browser.newPage({ viewport: { width, height } });
  page.on("pageerror", (e) => console.error("[3d] page error:", e.message));
  page.on("console", (m) => { if (m.type() === "error" || (m.type() === "warning" && !m.text().includes("GPU stall"))) console.error("[3d] console:", m.text().slice(0, 600)); });
  await page.goto(`http://127.0.0.1:${port}/${job.model || "cat"}.html?size=${size}&w=${width}&h=${height}`);
  await page.waitForFunction(() => window.ready === true, null, { timeout: 60000 });

  let count = 0;
  const t0 = Date.now();
  for (const sc of job.scenes) {
    fs.mkdirSync(sc.out, { recursive: true });
    const n = Math.max(1, Math.round(sc.duration * fps));
    for (let f = 0; f < n; f++) {
      const m = sc.mouth && sc.mouth.length ? sc.mouth[Math.min(f, sc.mouth.length - 1)] : 0;
      const data = await page.evaluate(([a, t, T, m, full]) => {
        window.renderFrame(a, t, T, m);
        if (full) return document.querySelector("canvas").toDataURL("image/jpeg", 0.92);
        // 描画範囲の端（下・左右）をふんわり透明にして、動画に重ねたとき四角い切れ目が見えないようにする
        const src = document.querySelector("canvas");
        const out = window.__fadeCanvas || (window.__fadeCanvas = document.createElement("canvas"));
        out.width = src.width; out.height = src.height;
        const g = out.getContext("2d");
        g.globalCompositeOperation = "source-over";
        g.clearRect(0, 0, out.width, out.height);
        g.drawImage(src, 0, 0);
        g.globalCompositeOperation = "destination-in";
        const W = out.width, H = out.height;
        const v = g.createLinearGradient(0, 0, 0, H);
        v.addColorStop(0, "rgba(0,0,0,1)"); v.addColorStop(0.84, "rgba(0,0,0,1)"); v.addColorStop(1, "rgba(0,0,0,0)");
        g.fillStyle = v; g.fillRect(0, 0, W, H);
        const h = g.createLinearGradient(0, 0, W, 0);
        h.addColorStop(0, "rgba(0,0,0,0)"); h.addColorStop(0.06, "rgba(0,0,0,1)");
        h.addColorStop(0.94, "rgba(0,0,0,1)"); h.addColorStop(1, "rgba(0,0,0,0)");
        g.fillStyle = h; g.fillRect(0, 0, W, H);
        return out.toDataURL("image/png");
      }, [sc.action, f / fps, sc.duration, m, full]);
      fs.writeFileSync(path.join(sc.out, `f_${String(f).padStart(5, "0")}.${full ? "jpg" : "png"}`), Buffer.from(data.split(",")[1], "base64"));
      count++;
    }
    console.log(`[3d] ${sc.action}: ${n}コマ`);
  }
  console.log(`[3d] 合計 ${count}コマ / ${((Date.now() - t0) / 1000).toFixed(1)}秒`);
  await browser.close();
  server.close();
})().catch((e) => { console.error(e); server.close(); process.exit(1); });
