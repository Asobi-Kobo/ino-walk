// 大図の描き込みを、スマホの幅(390)で地域ごとに撮り(今の絵と直した絵)、名前の字が赤い札の下にかくれていないかを本物の画面で確かめる。
// 前もって: maps/edo_style.py <out/detail/full> large-… --detail で全部の大図を書き、
//           リポジトリ直下で python -m http.server 8123、chrome --headless=new --remote-debugging-port=9335 --user-data-dir=<空のフォルダ>
// 使い方: node app/test/shots_detail.mjs  → out/shots/<地域>-{now,new}.png
//   並べた絵は maps/check_detail.py --compare が docs/samples/large-detail-*.png に作る
import { writeFileSync, mkdirSync, existsSync, readFileSync } from 'node:fs';

const BASE = process.env.BASE || 'http://localhost:8123/app/?dev=1';
const OUT = new URL('../../out/shots/', import.meta.url);
mkdirSync(OUT, { recursive: true });
// [名前, 章, 経度, 緯度]
const VIEWS = [
  ['ch1-edo-north', 0, 139.75, 36.15], ['ch1-sendai', 0, 140.873, 38.257], ['ch1-morioka', 0, 141.15, 39.70],
  ['ch1-tsugaru', 0, 140.45, 41.05], ['ch1-hakodate', 0, 140.65, 41.95], ['ch1-kushiro', 0, 144.40, 42.99],
  ['ch2-izu', 1, 138.95, 34.75], ['ch2-sagami', 1, 139.55, 35.30], ['ch2-boso', 1, 139.95, 35.10],
  ['ch2-sendaibay', 1, 141.02, 38.31], ['ch2-sanriku', 1, 141.95, 39.60], ['ch2-shimokita', 1, 141.20, 41.35],
];

const tab = await (await fetch('http://localhost:9335/json/new?about:blank', { method: 'PUT' })).json();
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const waits = {}, handlers = {};
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) waits[m.id]?.(m); else handlers[m.method]?.(m.params); };
const cmd = (method, params = {}) => new Promise((res, rej) => {
  waits[++id] = m => m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  ws.send(JSON.stringify({ id, method, params }));
});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const js = async expr => {
  const r = await cmd('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails));
  return r.result.value;
};

// 図の絵(app/maps/large-*.webp)だけを、直した絵に差し替える(app/maps を置きかえたあとは、今の絵は git の main から)
let variant = 'now';
handlers['Fetch.requestPaused'] = async ({ requestId, request }) => {
  const name = request.url.match(/maps\/(large-\d+\.webp)/)?.[1];
  const url = new URL(`../../out/${variant === 'now' ? 'before-all' : 'detail/full'}/${name}`, import.meta.url);
  if (name && existsSync(url)) {
    await cmd('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'image/webp' }], body: readFileSync(url).toString('base64') });
  } else await cmd('Fetch.continueRequest', { requestId });
};
await cmd('Network.enable');
await cmd('Network.setCacheDisabled', { cacheDisabled: true });
await cmd('Network.setBypassServiceWorker', { bypass: true });
await cmd('Fetch.enable', { patterns: [{ urlPattern: '*maps/large-*.webp' }] });
await cmd('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await cmd('Page.navigate', { url: BASE });
await sleep(2000);

for (const [view, ch, lon, lat] of VIEWS) {
  // 旅人をその場所に置く: その章の道でいちばん近い所まで歩いた歩数を、旅の記録に入れる
  await js(`(async () => {
    const L = await import('./lib.js'), store = await import('./store.js');
    const s = await store.load(), chapters = await (await fetch('chapters.json')).json(), c = chapters[${ch}];
    const g = await (await fetch(c.route)).json();
    const r = L.buildRoute(g, c.distance_km), stride = s.settings.strideCm || 70;
    let best = 0, bd = 1e9;
    for (let km = 0; km < r.total; km += .5) { const p = L.pointAt(r, km), d = Math.hypot((p[0] - ${lon}) * 87, (p[1] - ${lat}) * 111); if (d < bd) { bd = d; best = km; } }
    const before = chapters.slice(0, ${ch}).reduce((a, x) => a + x.distance_km - (x.boat_km || 0), 0);
    const walked = before + L.walkBetween(r, 0, best) + .01;
    s.days = { [L.addDays(L.dayKey(), -1)]: { steps: Math.ceil(walked * 1000 / (stride / 100)), fetchedAt: Date.now(), src: 'dev' } };
    s.settings.startDate = L.addDays(L.dayKey(), -1);
    s.settings.speedLog = [];
    await store.save(s);
  })()`);
  for (const v of ['now', 'new']) {
    variant = v;
    await cmd('Page.reload');
    await sleep(2200);
    await js(`document.querySelector('.chip[data-map="large"]').click()`);
    await js(`document.querySelector('.map-panel').scrollIntoView()`);
    await sleep(2500);
    const r = await js(`(() => { const r = document.getElementById('map').getBoundingClientRect(); return { x: r.x, y: r.y + scrollY, width: r.width, height: r.height }; })()`);
    const { data } = await cmd('Page.captureScreenshot', { format: 'png', clip: { ...r, scale: 1 } });
    writeFileSync(new URL(`${view}-${v}.png`, OUT), Buffer.from(data, 'base64'));
  }
  console.log('撮った', view);
}

// 両方の章の札を(重なりで省かれる分も)全部立てて、名前の字の範囲(places_detail_boxes.json)と重ならないか。全部の大図で
const hit = await js(`(async () => {
  const boxes = await (await fetch('../data/places_detail_boxes.json')).json();
  const inner = document.getElementById('mapInner'), o = inner.getBoundingClientRect();
  const L = await import('./lib.js'), metas = [];
  for (const n of (await (await fetch('maps/index.json')).json()).large) metas.push(await (await fetch('maps/' + n)).json());
  const m = L.mosaic(metas), merc = a => Math.log(Math.tan(Math.PI / 4 + a * Math.PI / 360));
  const fx = lon => (lon - m.bounds.west) / (m.bounds.east - m.bounds.west), fy = lat => (merc(m.bounds.north) - merc(lat)) / (merc(m.bounds.north) - merc(m.bounds.south));
  const rects = [];
  for (const [name, list] of Object.entries(boxes)) for (const { tile, box: [x, y, w, h] } of list) {
    const b = metas.find(t => t.name === tile).bounds, l = fx(b.west), r = fx(b.east), t = fy(b.north), u = fy(b.south);
    rects.push({ name, l: o.x + (l + x * (r - l)) * o.width, t: o.y + (t + y * (u - t)) * o.height, r: o.x + (l + (x + w) * (r - l)) * o.width, b: o.y + (t + (y + h) * (u - t)) * o.height });
  }
  const bad = [];
  let tags = 0;
  for (const c of await (await fetch('chapters.json')).json()) {
    for (const f of (await (await fetch(c.route)).json()).features) {
      if (f.geometry.type !== 'Point' || f.properties.kind === '通過点') continue;
      const [lon, lat] = f.geometry.coordinates, el = document.createElement('button');
      el.className = 'tag'; el.textContent = f.properties.name;
      el.style.left = fx(lon) * 100 + '%'; el.style.top = fy(lat) * 100 + '%';
      inner.appendChild(el);
      const q = el.getBoundingClientRect(); el.remove(); tags++;
      for (const a of rects) if (a.l < q.right && q.left < a.r && a.t < q.bottom && q.top < a.b) bad.push(a.name + ' × ' + f.properties.name);
    }
  }
  return { names: rects.length, tags, bad };
})()`);
console.log('画面での確認', hit);
if (!hit.names || hit.bad.length) process.exitCode = 1;
ws.close();
