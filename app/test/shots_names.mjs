// 地図の名前を押す機能を、スマホの幅(390)の本物の画面で確かめて撮る。
// 前もって: maps/edo_style.py out/detail/full large-005 large-006 large-007 large-008 --detail で名前入りの図を書き、
//           リポジトリ直下で python -m http.server 8157、chrome --headless=new --remote-debugging-port=9357 --user-data-dir=<空のフォルダ>
// 使い方: node app/test/shots_names.mjs  → docs/samples/place-names-*.png(どれかの確かめが外れたら終了コード 1)
import { writeFileSync, readFileSync, existsSync, mkdirSync } from 'node:fs';

const BASE = process.env.BASE || 'http://localhost:8157/app/?dev=1';
const OUT = new URL('../../docs/samples/', import.meta.url);
mkdirSync(OUT, { recursive: true });
const tab = await (await fetch('http://localhost:9357/json/new?about:blank', { method: 'PUT' })).json();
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
const check = (ok, msg) => { console.log(ok ? 'OK ' : 'NG ', msg); if (!ok) process.exitCode = 1; };

// 図の絵(app/maps/large-*.webp)だけを、名前入りの見本の絵に差し替える。app/maps は書きかえない
handlers['Fetch.requestPaused'] = async ({ requestId, request }) => {
  const name = request.url.match(/maps\/(large-\d+\.webp)/)?.[1];
  const url = new URL(`../../out/detail/full/${name}`, import.meta.url);
  if (name && existsSync(url)) {
    await cmd('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'image/webp' }], body: readFileSync(url).toString('base64') });
  } else await cmd('Fetch.continueRequest', { requestId });
};
await cmd('Network.enable');
await cmd('Network.setCacheDisabled', { cacheDisabled: true });
await cmd('Network.setBypassServiceWorker', { bypass: true });
await cmd('Fetch.enable', { patterns: [{ urlPattern: '*maps/large-*.webp' }] });
await cmd('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 3, mobile: true });
await cmd('Emulation.setTouchEmulationEnabled', { enabled: true });

await cmd('Page.navigate', { url: BASE });
await sleep(2500);
// 旅人を仙台に置く(shots_detail.mjs と同じ)
await js(`(async () => {
  const L = await import('./lib.js'), store = await import('./store.js');
  const s = await store.load();
  const g = await (await fetch('../data/chapter1/route.geojson')).json();
  const r = L.buildRoute(g, 3225), stride = s.settings.strideCm || 70;
  let km = 0;
  while (km < 1000 && Math.hypot((L.pointAt(r, km)[0] - 140.873) * 87, (L.pointAt(r, km)[1] - 38.257) * 111) > 1) km += .5;
  s.days = { [L.addDays(L.dayKey(), -1)]: { steps: Math.ceil(km * 1000 / (stride / 100)), fetchedAt: Date.now(), src: 'dev' } };
  s.settings.startDate = L.addDays(L.dayKey(), -1);
  s.settings.speedLog = [];
  await store.save(s);
})()`);
await cmd('Page.reload');
await sleep(2500);
await js(`document.querySelector('.chip[data-map="large"]').click()`);
await sleep(1500);
await js(`document.querySelector('.map-panel').scrollIntoView()`);
await sleep(2500);

const save = (file, data) => writeFileSync(new URL(file, OUT), Buffer.from(data, 'base64'));
const shotMap = async file => {
  const r = await js(`(() => { const r = document.getElementById('map').getBoundingClientRect(); return { x: r.x, y: r.y + scrollY, width: r.width, height: r.height }; })()`);
  save(file, (await cmd('Page.captureScreenshot', { format: 'png', clip: { ...r, scale: 1 } })).data);
};
const shot = async file => save(file, (await cmd('Page.captureScreenshot', { format: 'png' })).data);
const touch = async (from, to = from) => {
  await cmd('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [from] });
  if (to !== from) for (let i = 1; i <= 8; i++) {
    await cmd('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: from.x + (to.x - from.x) * i / 8, y: from.y + (to.y - from.y) * i / 8 }] });
    await sleep(30);
  }
  await cmd('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await sleep(500);
};
const dlg = () => js(`(() => { const d = document.getElementById('placeDlg'); return d.open ? document.getElementById('placeName2').textContent : null; })()`);
const close = () => js(`document.getElementById('placeDlg').close()`);
// 名前を地図の真ん中に出して、字の中心(画面の座標)を返す
const bring = name => js(`(() => {
  const box = document.getElementById('map');
  const el = [...box.querySelectorAll('.name')].find(b => b.getAttribute('aria-label').startsWith(${JSON.stringify(name + '(')}));
  if (!el) return null;
  const m = box.getBoundingClientRect(), r = el.getBoundingClientRect();
  box.scrollLeft += r.x + r.width / 2 - m.x - m.width / 2;
  box.scrollTop += r.y + r.height / 2 - m.y - m.height / 2;
  const q = el.getBoundingClientRect();
  return { x: q.x + q.width / 2, y: q.y + q.height / 2 };
})()`);

const home = await js(`(() => { const b = document.getElementById('map'); return [b.scrollLeft, b.scrollTop]; })()`);
const goHome = () => js(`(() => { const b = document.getElementById('map'); [b.scrollLeft, b.scrollTop] = ${JSON.stringify(home)}; })()`);
const names = await js(`[...document.querySelectorAll('#mapInner .name')].map(b => b.getAttribute('aria-label').split('(')[0])`);
check(names.length > 0, `押せる名前 ${names.length}: ${names.join('、')}`);

// 1. 目印のある地図。案1は字の下の朱の丸(アプリの今の形)、案2は字の右の点線(ここで見た目だけ差し替える)
await shotMap('place-names-map.png');
await js(`(() => { const s = document.createElement('style'); s.id = 'markB';
  s.textContent = '.name::after { left: calc(50% + var(--tw) / 2 + 1px); top: calc(50% - var(--th) / 2); width: 0; height: var(--th); margin: 0; border: 0; border-left: 1px dashed var(--shu); border-radius: 0; background: none; }';
  document.head.appendChild(s); })()`);
await shotMap('place-names-map-b.png');
await js(`document.getElementById('markB').remove()`);
await bring('塩竈');
await sleep(1500);
await shotMap('place-names-map-shiogama.png');

// 2. どの名前も、字の真ん中を指で押すと自分の文が開く
for (const n of names) {
  const p = await bring(n);
  await sleep(150);
  await touch(p);
  check(await dlg() === n, `押すと開く: ${n}(開いたのは ${await dlg()})`);
  await close();
}

// 3. 文を開いた画面
await touch(await bring('鹽竈社'));
await sleep(800);
await shot('place-names-note.png');
await close();

// 4. 指で地図を動かしたときは開かない(名前の上から指をすべらせる / マウスで押したまま動かす)
for (const n of ['鹽竈社', '太白山']) {
  const p = await bring(n);
  const before = await js(`document.getElementById('map').scrollLeft`);
  await touch(p, { x: p.x - 90, y: p.y });
  const moved = await js(`document.getElementById('map').scrollLeft`) - before;
  check(await dlg() === null && moved > 30, `指で地図を ${Math.round(moved)}px 動かしても開かない: ${n}`);
  const q = await bring(n);
  await cmd('Input.dispatchMouseEvent', { type: 'mousePressed', x: q.x - 9, y: q.y, button: 'left', clickCount: 1 });
  await cmd('Input.dispatchMouseEvent', { type: 'mouseReleased', x: q.x + 9, y: q.y, button: 'left', clickCount: 1 });
  await sleep(300);
  check(await dlg() === null, `押したまま 18px 動かして離しても開かない: ${n}`);
  await close();
}

// 5. 赤い札と、名前の押せる範囲が重なる所は、札が開く
await goHome();
await sleep(800);
const overlaps = await js(`(() => {
  const m = document.getElementById('map').getBoundingClientRect(), out = [];
  for (const t of document.querySelectorAll('#mapInner button.tag')) for (const n of document.querySelectorAll('#mapInner .name')) {
    const a = t.getBoundingClientRect(), b = n.getBoundingClientRect();
    const x = Math.max(a.left, b.left), X = Math.min(a.right, b.right), y = Math.max(a.top, b.top), Y = Math.min(a.bottom, b.bottom);
    if (X - x > 2 && Y - y > 2) out.push({ tag: t.textContent, name: n.getAttribute('aria-label').split('(')[0], x: (x + X) / 2, y: (y + Y) / 2,
      ax: x, ay: y, w: X - x, h: Y - y });
  }
  return out;
})()`);
check(overlaps.length > 0, `札と重なる所: ${overlaps.map(o => `${o.tag}×${o.name}`).join('、')}`);
let shotDone = false;
for (const o of overlaps) {
  // 札の位置を地図の中に出してから、重なりの真ん中を押す
  const p = await js(`(() => {
    const box = document.getElementById('map');
    const t = [...box.querySelectorAll('button.tag')].find(b => b.textContent === ${JSON.stringify(o.tag)});
    const m = box.getBoundingClientRect(), a = t.getBoundingClientRect();
    box.scrollLeft += a.x - m.x - m.width / 2; box.scrollTop += a.y - m.y - m.height / 2;
    const n = [...box.querySelectorAll('.name')].find(b => b.getAttribute('aria-label').startsWith(${JSON.stringify(o.name + '(')}));
    const q = t.getBoundingClientRect(), b = n.getBoundingClientRect();
    return { x: (Math.max(q.left, b.left) + Math.min(q.right, b.right)) / 2, y: (Math.max(q.top, b.top) + Math.min(q.bottom, b.bottom)) / 2,
      r: { x: Math.max(q.left, b.left), y: Math.max(q.top, b.top), w: Math.min(q.right, b.right) - Math.max(q.left, b.left), h: Math.min(q.bottom, b.bottom) - Math.max(q.top, b.top) } };
  })()`);
  if (!shotDone) { // 重なる所に、赤札の範囲と名前の押せる範囲を枠で示して撮る
    await js(`(() => { const s = document.createElement('style'); s.id = 'frames'; s.textContent = '.name { outline: 1px dashed #1f5fbf; } button.tag { outline: 2px solid #1f9f4f; outline-offset: 2px; }'; document.head.appendChild(s); })()`);
    await shotMap('place-names-overlap-map.png');
    await js(`document.getElementById('frames').remove()`);
  }
  await sleep(150);
  await touch(p);
  const opened = await dlg();
  check(opened?.startsWith(o.tag), `重なる所(${o.tag}×${o.name})は札が開く: ${opened}`);
  if (!shotDone) { await sleep(500); await shot('place-names-overlap-open.png'); shotDone = true; }
  await close();
}

// 6. 押せる範囲が、指すもの(data の緯度経度)から離れていないか。川は名前を書く所の目安なので数えない
const gaps = await js(`(async () => {
  const L = await import('./lib.js'), metas = [];
  for (const n of (await (await fetch('maps/index.json')).json()).large) metas.push(await (await fetch('maps/' + n)).json());
  const m = L.mosaic(metas), merc = a => Math.log(Math.tan(Math.PI / 4 + a * Math.PI / 360));
  const { places } = await (await fetch('../data/places_detail.json')).json();
  const inner = document.getElementById('mapInner'), o = inner.getBoundingClientRect(), out = [];
  for (const el of inner.querySelectorAll('.name')) {
    const p = places.find(p => el.getAttribute('aria-label').startsWith(p.name + '('));
    if (p.kind === '川') continue;
    const x = o.x + (p.lon - m.bounds.west) / (m.bounds.east - m.bounds.west) * o.width;
    const y = o.y + (merc(m.bounds.north) - merc(p.lat)) / (merc(m.bounds.north) - merc(m.bounds.south)) * o.height;
    const r = el.getBoundingClientRect(), tw = parseFloat(el.style.getPropertyValue('--tw')), th = parseFloat(el.style.getPropertyValue('--th'));
    const cx = r.x + r.width / 2, cy = r.y + r.height / 2;
    out.push({ name: p.name, fromText: Math.round(Math.hypot(Math.max(Math.abs(x - cx) - tw / 2, 0), Math.max(Math.abs(y - cy) - th / 2, 0))),
      inHit: x >= r.left && x <= r.right && y >= r.top && y <= r.bottom });
  }
  return out;
})()`);
console.log('指すものから字までの距離(画面の px)', gaps.map(g => `${g.name} ${g.fromText}${g.inHit ? '' : '(押せる範囲の外)'}`).join('、'));
ws.close();
