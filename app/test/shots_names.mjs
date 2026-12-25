// 地図に重ねた名前と大図の枠を、スマホの幅の本物の画面で旅ごとに確かめて撮る。
// 前もって: リポジトリ直下で python -m http.server 8157、chrome --headless=new --remote-debugging-port=9357 --user-data-dir=<空のフォルダ>
// 使い方: node app/test/shots_names.mjs  → docs/samples/place-names-*.png と names-after-*.png(どれかの確かめが外れたら終了コード 1)
import { writeFileSync, mkdirSync } from 'node:fs';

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

const errors = [];
handlers['Runtime.exceptionThrown'] = p => errors.push(p.exceptionDetails.exception?.description || p.exceptionDetails.text);
await cmd('Runtime.enable');
await cmd('Network.enable');
await cmd('Network.setCacheDisabled', { cacheDisabled: true });
await cmd('Network.setBypassServiceWorker', { bypass: true });
const size = (width, height) => cmd('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 2, mobile: true });
await size(390, 844);
await cmd('Emulation.setTouchEmulationEnabled', { enabled: true });
await cmd('Page.navigate', { url: BASE });
await sleep(2000);

const save = (file, data) => writeFileSync(new URL(file, OUT), Buffer.from(data, 'base64'));
const clip = sel => js(`(() => { const r = document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return { x: r.x, y: r.y + scrollY, width: r.width, height: r.height }; })()`);
// captureBeyondViewport は使わない(画面の高さが変わり、80svh の枠のスクロール位置がずれる)
const shotOf = async (sel, file) => save(file, (await cmd('Page.captureScreenshot', { format: 'png', clip: { ...await clip(sel), scale: 1 } })).data);
const shot = async file => save(file, (await cmd('Page.captureScreenshot', { format: 'png' })).data);
const touch = async (from, to = from) => {
  await cmd('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [from] });
  if (to !== from) for (let i = 1; i <= 8; i++) {
    await cmd('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: from.x + (to.x - from.x) * i / 8, y: from.y + (to.y - from.y) * i / 8 }] });
    await sleep(30);
  }
  await cmd('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await sleep(400);
};
const dlg = () => js(`(() => { const d = document.getElementById('placeDlg'); return d.open ? document.getElementById('placeName2').textContent : null; })()`);
const close = () => js(`document.getElementById('placeDlg').close()`);
// 緯度経度を地図の真ん中に出す
const center = async (lon, lat) => {
  await js(`(async () => {
    const L = await import('./lib.js'), metas = [];
    for (const n of (await (await fetch('maps/index.json')).json()).large) metas.push(await (await fetch('maps/' + n)).json());
    const m = L.mosaic(metas), merc = a => Math.log(Math.tan(Math.PI / 4 + a * Math.PI / 360)), box = document.getElementById('map'), inner = document.getElementById('mapInner');
    box.scrollLeft = (${lon} - m.bounds.west) / (m.bounds.east - m.bounds.west) * inner.clientWidth - box.clientWidth / 2;
    box.scrollTop = (merc(m.bounds.north) - merc(${lat})) / (merc(m.bounds.north) - merc(m.bounds.south)) * inner.clientHeight - box.clientHeight / 2;
  })()`);
  await sleep(1500);
};
// 名前を地図の真ん中に出して、字の中心(画面の座標)を返す
const bring = name => js(`(() => {
  const box = document.getElementById('map');
  const el = [...box.querySelectorAll('button.name:not([hidden])')].find(b => b.textContent === ${JSON.stringify(name)});
  if (!el) return null;
  const m = box.getBoundingClientRect(), r = el.firstChild.getBoundingClientRect();
  box.scrollLeft += r.x + r.width / 2 - m.x - m.width / 2;
  box.scrollTop += r.y + r.height / 2 - m.y - m.height / 2;
  document.querySelector('.map-panel').scrollIntoView();
  const q = el.firstChild.getBoundingClientRect();
  return { x: q.x + q.width / 2, y: q.y + q.height / 2 };
})()`);
// 旅 ch(1, 2)を始めた所に旅人を置き、大図を出す
const start = async ch => {
  await js(`(async () => { const L = await import('./lib.js'), store = await import('./store.js'); const s = await store.load();
    const y = L.addDays(L.dayKey(), -1), km = ${ch === 1 ? 1 : 3235};
    s.days = { [y]: { steps: Math.ceil(km * 1000 / .7), fetchedAt: Date.now(), src: 'dev' } }; s.settings.startDate = y; s.settings.speedLog = []; s.settings.strideCm = 70; await store.save(s); })()`);
  await cmd('Page.reload');
  await sleep(2500);
  await js(`document.querySelector('.chip[data-map="large"]').click()`);
  await sleep(800);
  await js(`document.querySelector('.map-panel').scrollIntoView()`);
};
// 画面に出ている字の四角で、名前どうし・赤い札・地名の札との重なりを数える
const tagList = () => js(`[...document.querySelectorAll('#mapInner .tag')].map(e => e.textContent).join('、')`);
const overlapReport = () => js(`(async () => {
  const L = await import('./lib.js'), box = e => e.getBoundingClientRect();
  const names = [...document.querySelectorAll('#mapInner .name')], shown = names.filter(e => !e.hidden).map(e => ({ n: e.textContent, r: box(e.firstChild) }));
  const tags = [...document.querySelectorAll('#mapInner .tag')].map(e => ({ n: e.textContent, r: box(e) }));
  const here = document.querySelector('#mapInner .here'), pairs = [], tag = [];
  for (let i = 0; i < shown.length; i++) {
    for (let j = i + 1; j < shown.length; j++) if (L.overlaps(shown[i].r, shown[j].r, 1)) pairs.push(shown[i].n + '×' + shown[j].n);
    for (const t of tags) if (L.overlaps(shown[i].r, t.r)) tag.push(shown[i].n + '×' + t.n);
  }
  return { shown: shown.length, tags: tags.length, hidden: names.filter(e => e.hidden).map(e => e.textContent), pairs, tag,
    here: here ? shown.filter(s => L.overlaps(s.r, box(here), 6)).map(s => s.n) : [] };
})()`);

for (const ch of [1, 2]) {
  const tagSets = new Set();
  for (const [w, h] of [[360, 740], [412, 915], [430, 932], [440, 956], [390, 844]]) {
    await size(w, h);
    await start(ch);
    const o = await overlapReport();
    check(!o.tag.length && !o.pairs.length, `第${ch}次 幅${w}: 名前 ${o.shown}、札 ${o.tags}、札で隠した ${o.hidden.length}(${o.hidden.join('、')})、名前どうし ${o.pairs.join('、') || 0}、札と ${o.tag.join('、') || 0}、地名の札と ${o.here.join('、') || 0}`);
    tagSets.add(await tagList());
  }
  check(tagSets.size === 1, `第${ch}次: どの画面の幅でも同じ赤い札`);
  for (const [key, lon, lat] of [['shiogama', 141.02, 38.31], ['ishinomaki', 141.30, 38.43], ['edo', 139.76, 35.69]]) {
    await center(lon, lat);
    await shotOf('#map', `names-after-ch${ch}-${key}.png`);
  }
  // 文のある名前は、押すと自分の文が開く
  const tappable = await js(`[...document.querySelectorAll('#mapInner button.name:not([hidden])')].map(b => b.textContent)`);
  const failed = [], bodies = await js(`fetch('../data/place_notes.json').then(r => r.json()).then(d => Object.fromEntries(Object.entries(d.notes).map(([k, v]) => [k, v.body])))`);
  for (const n of tappable) {
    const p = await bring(n);
    await sleep(100);
    await touch(p);
    if (await dlg() !== n || await js(`document.querySelector('#placeSide p').textContent`) !== bodies[n]) failed.push(`${n}→${await dlg()}`);
    await close();
  }
  check(tappable.length > 0 && !failed.length, `第${ch}次: 押せる名前 ${tappable.length}(${tappable.join('、')})、違う文が開いた ${failed.join('、') || 0}`);
}

// 出せない名前の文は、近くの赤い札のシートで読める
await start(2);
for (const [tag, want] of [['門脇', []], ['塩釜', ['鹽竈社']], ['吉田浜', ['亘理']], ['大塚浜', ['小野']], ['大河原', ['村田']]]) {
  const got = await js(`(() => { const t = [...document.querySelectorAll('#mapInner button.tag')].find(b => b.textContent === ${JSON.stringify(tag)});
    if (!t) return null; t.click(); return [...document.querySelectorAll('#placeOthers h3')].map(h => h.textContent).filter(x => x.startsWith('近くの名前')).map(x => x.split(': ')[1]); })()`);
  check(got && want.every(n => got.includes(n)), `第2次 ${tag} の札の近くの名前: ${got?.join('、') || 'なし'}`);
  await close();
}
// 使い方の案内は最初の3回だけ。あとは「＊地図の絵」の中
await js(`localStorage.removeItem('mapHint')`);
const hints = [];
for (let i = 0; i < 4; i++) {
  await cmd('Page.reload');
  await sleep(1500);
  hints.push(await js(`!document.querySelector('.map-hint').hidden`));
}
check(hints.join() === 'true,true,true,false', `使い方の案内が出る回: ${hints.join()}`);
check(await js(`document.querySelector('.credit details').textContent.includes('地図は指で動かせます')`), '使い方は「＊地図の絵」の中にもある');
check(await js(`new Set([...document.querySelectorAll('.credit a')].map(a => getComputedStyle(a).color)).size === 1`), '地図の出典のリンクは同じ色');
check(await js(`[...document.querySelectorAll('#mapInner img.mark')].every(i => i.complete && i.naturalWidth > 0)`), '重ねるしるしの絵が読めている');

// ここからは第1次の仙台
await start(1);
await center(140.9, 38.3);
await shotOf('#map', 'place-names-map.png');
const frame = await js(`(() => { const b = document.getElementById('map'); return { h: b.clientHeight, v: innerHeight }; })()`);
check(Math.abs(frame.h - frame.v * .8) <= 1, `大図の枠の高さ ${frame.h}px(画面 ${frame.v}px の8割)`);
await shot('place-names-frame.png');

await touch(await bring('仙台城'));
await sleep(600);
await shot('place-names-note.png');
const links = await js(`[...document.querySelectorAll('#placeDlg .src a')].map(a => a.textContent)`);
check(links.length > 0 && links.every(t => !t.startsWith('http')), `出典はサイト名: ${links.join('、')}`);
await close();

for (const n of ['仙台城', '太白山']) {
  const p = await bring(n);
  const before = await js(`document.getElementById('map').scrollLeft`);
  await touch(p, { x: p.x - 90, y: p.y });
  const moved = await js(`document.getElementById('map').scrollLeft`) - before;
  check(await dlg() === null && moved > 30, `指で地図を ${Math.round(moved)}px 動かしても開かない: ${n}`);
  await close();
}

// 赤い札を名前の上にわざと重ねると、札が開く
const p = await bring('増田');
await js(`(() => { const t = document.querySelector('#mapInner button.tag'), n = [...document.querySelectorAll('#mapInner button.name')].find(b => b.textContent === '増田');
  t.style.left = n.style.left; t.style.top = 'calc(' + n.style.top + ' + 30px)'; })()`);
await touch(p);
const top = await dlg();
check(top !== null && top !== '増田', `札を名前に重ねると札が開く: ${top}`);
await close();

// アドレスバーの出入り(高さだけの変化)では、見ている場所が動かない
await start(1);
await center(141.0, 38.6);
const pos = () => js(`(() => { const b = document.getElementById('map'); return [b.scrollLeft, b.scrollTop].map(Math.round).join(','); })()`);
const was = await pos();
await size(390, 788);
await sleep(800);
check(await pos() === was, `高さだけ変えても同じ場所: ${was} → ${await pos()}`);
await size(390, 844);

// 枠の外で指を動かすと、ページが上下に動く
const room = await js(`(() => { document.querySelector('.map-panel').scrollIntoView(); scrollBy(0, -60); const r = document.getElementById('map').getBoundingClientRect(); return { above: Math.round(r.top), below: Math.round(innerHeight - r.bottom), y: scrollY }; })()`);
await touch({ x: 195, y: 844 - Math.max(room.below, 20) / 2 }, { x: 195, y: 844 - Math.max(room.below, 20) / 2 - 300 });
await sleep(600);
check(await js(`scrollY`) > room.y + 50, `枠の下 ${room.below}px で指を上へ動かすと、ページが動く`);

// 出典は閉じていて、OpenStreetMap は見える
await js(`document.querySelector('.credit').scrollIntoView({ block: 'center' })`);
const credit = () => js(`(() => { const a = document.querySelector('.credit > a').getBoundingClientRect(); return { open: document.querySelector('.credit details').open, osm: a.width > 0 && a.height > 0 }; })()`);
const closed = await credit();
check(!closed.open && closed.osm, '出典は閉じた形で、© OpenStreetMap は見える');
await shotOf('.map-panel .credit', 'place-names-credit-closed.png');
await js(`document.querySelector('.credit summary').click()`);
check((await credit()).open, '押すと説明が開く');
await shotOf('.map-panel .credit', 'place-names-credit-open.png');

check(errors.length === 0, `画面の例外 ${errors.length} 件 ${errors.join(' / ')}`);
ws.close();
