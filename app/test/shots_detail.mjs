// 大図の描き込みの見本を、スマホの幅(390)で撮り、名前の字が赤い札の下にかくれていないかを本物の画面で確かめる。
// 前もって: maps/edo_style.py <out/detail/full> large-… --detail で図を書き、
//           リポジトリ直下で python -m http.server 8123、chrome --headless=new --remote-debugging-port=9335 --user-data-dir=<空のフォルダ>
// 使い方: node app/test/shots_detail.mjs  → docs/samples/large-detail-sendai-fixed.png
//   直す前の絵(large-detail-sendai-full.png)と並べた large-detail-sendai-fix-compare.png は、下の書き方で作る:
//   python -c "from PIL import Image; a,b=(Image.open(f'docs/samples/large-detail-sendai-{n}.png') for n in ('full','fixed')); c=Image.new('RGB',(a.width*2+24,a.height),'white'); c.paste(a,(0,0)); c.paste(b,(a.width+24,0)); c.save('docs/samples/large-detail-sendai-fix-compare.png')"
import { writeFileSync, mkdirSync } from 'node:fs';

const BASE = process.env.BASE || 'http://localhost:8123/app/?dev=1';
const OUT = new URL('../../docs/samples/', import.meta.url);
mkdirSync(OUT, { recursive: true });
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

// 図の絵(app/maps/large-*.webp)だけを、見本の絵に差し替える。app/maps は書きかえない
handlers['Fetch.requestPaused'] = async ({ requestId, request }) => {
  const name = request.url.match(/maps\/(large-\d+\.webp)/)?.[1];
  const url = new URL(`../../out/detail/full/${name}`, import.meta.url);
  const { existsSync, readFileSync } = await import('node:fs');
  if (name && existsSync(url)) {
    await cmd('Fetch.fulfillRequest', { requestId, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'image/webp' }], body: readFileSync(url).toString('base64') });
  } else await cmd('Fetch.continueRequest', { requestId });
};
await cmd('Network.enable');
await cmd('Network.setCacheDisabled', { cacheDisabled: true });
await cmd('Network.setBypassServiceWorker', { bypass: true });
await cmd('Fetch.enable', { patterns: [{ urlPattern: '*maps/large-*.webp' }] });
await cmd('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 3, mobile: true });

{
  await cmd('Page.navigate', { url: BASE });
  await sleep(2500);
  // 旅人を仙台に置く: 第1次の道の、仙台の km になる歩数を旅の記録に入れる
  await js(`(async () => {
    const L = await import('./lib.js'), store = await import('./store.js');
    const s = await store.load();
    const g = await (await fetch('../data/chapter1/route.geojson')).json();
    const r = L.buildRoute(g, 3225), stride = s.settings.strideCm || 70; // 道の上で、初めて仙台を通る所(船より手前)
    let km = 0;
    while (km < 1000 && Math.hypot((L.pointAt(r, km)[0] - 140.873) * 87, (L.pointAt(r, km)[1] - 38.257) * 111) > 1) km += .5;
    if (km >= 1000) throw new Error('仙台が見つからない');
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
  const r = await js(`(() => { const r = document.getElementById('map').getBoundingClientRect(); return { x: r.x, y: r.y + scrollY, width: r.width, height: r.height }; })()`);
  const { data } = await cmd('Page.captureScreenshot', { format: 'png', clip: { ...r, scale: 1 } });
  writeFileSync(new URL('large-detail-sendai-fixed.png', OUT), Buffer.from(data, 'base64'));
  console.log('撮った', r.width, r.height);
  // 両方の章の札を(重なりで省かれる分も)全部立てて、名前の字の範囲(places_detail_boxes.json)と重ならないか
  const hit = await js(`(async () => {
    const boxes = await (await fetch('../data/places_detail_boxes.json')).json();
    const inner = document.getElementById('mapInner'), W = inner.clientWidth, H = inner.clientHeight, o = inner.getBoundingClientRect();
    const rects = [];
    for (const [name, list] of Object.entries(boxes)) for (const { tile, box: [x, y, w, h] } of list) {
      const t = [...inner.querySelectorAll('img')].find(i => i.src.includes(tile + '.webp'))?.getBoundingClientRect();
      if (t) rects.push({ name, l: t.x + x * t.width, t: t.y + y * t.height, r: t.x + (x + w) * t.width, b: t.y + (y + h) * t.height });
    }
    const L = await import('./lib.js'), metas = [];
    for (const n of (await (await fetch('maps/index.json')).json()).large) metas.push(await (await fetch('maps/' + n)).json());
    const m = L.mosaic(metas), merc = a => Math.log(Math.tan(Math.PI / 4 + a * Math.PI / 360)), bad = [];
    let tags = 0;
    for (const ch of ['chapter1', 'chapter2']) {
      const g = await (await fetch('../data/' + ch + '/route.geojson')).json();
      for (const f of g.features) {
        if (f.geometry.type !== 'Point' || f.properties.kind === '通過点') continue;
        const [lon, lat] = f.geometry.coordinates, el = document.createElement('button');
        el.className = 'tag'; el.textContent = f.properties.name;
        el.style.left = (lon - m.bounds.west) / (m.bounds.east - m.bounds.west) * 100 + '%';
        el.style.top = (merc(m.bounds.north) - merc(lat)) / (merc(m.bounds.north) - merc(m.bounds.south)) * 100 + '%';
        inner.appendChild(el);
        const q = el.getBoundingClientRect(); el.remove(); tags++;
        for (const a of rects) if (a.l < q.right && q.left < a.r && a.t < q.bottom && q.top < a.b) bad.push(a.name + ' × ' + f.properties.name);
      }
    }
    return { names: rects.length, tags, bad };
  })()`);
  console.log('画面での確認', hit);
  if (!hit.names || hit.bad.length) process.exitCode = 1;
}
ws.close();
