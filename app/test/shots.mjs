// 主な画面のスクリーンショットを docs/screens/ に撮る(開発用の仮の歩数で)。
// 前もって: リポジトリ直下で python -m http.server 8123、
//           chrome --headless=new --remote-debugging-port=9333 --user-data-dir=<空のフォルダ>
// 使い方: node app/test/shots.mjs
import { writeFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const BASE = process.env.BASE || 'http://localhost:8123/app/?dev=1'; // 公開版を見るなら BASE=https://asobi-kobo.github.io/ino-walk/app/?dev=1
const OUT = process.env.OUT ? new URL(`file:///${process.env.OUT}/`) : new URL('../../docs/screens/', import.meta.url); // OUT は C:/… の形
const tab = await (await fetch('http://localhost:9335/json/new?about:blank', { method: 'PUT' })).json();
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const waits = {};
ws.onmessage = e => { const m = JSON.parse(e.data); waits[m.id]?.(m); };
const cmd = (method, params = {}) => new Promise((res, rej) => {
  waits[++id] = m => m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result);
  ws.send(JSON.stringify({ id, method, params }));
});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const js = async expr => (await cmd('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })).result.value;
async function shot(name, full = true) {
  await sleep(800);
  const { data } = await cmd('Page.captureScreenshot', { format: 'png', captureBeyondViewport: full });
  writeFileSync(new URL(name, OUT), Buffer.from(data, 'base64'));
  console.log('撮った', name);
}

await cmd('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await cmd('Page.navigate', { url: BASE });
await sleep(2500);
// 10日前から旅を始めて、仮の歩数を入れる。途中で2倍速の日を作る
await js(`document.getElementById('devBack').click()`);
await sleep(300);
await js(`(async () => {
  const L = await import('./lib.js'), store = await import('./store.js');
  const s = await store.load();
  s.settings.speedLog = [{ from: L.addDays(L.dayKey(), -3), mult: 2 }];
  await store.save(s);
})()`);
await cmd('Page.reload');
await sleep(2500);
await js(`document.getElementById('importBtn').click()`);
await shot('01-home-full.png');
await cmd('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await js(`window.scrollTo(0, 0)`);
await shot('02-home-top.png', false);
await js(`document.querySelector('.map-panel').scrollIntoView()`);
await shot('03-map-here.png', false);
// ページ選択中に再描画しても、地図に選択色を残さない。
assert.equal(await js(`(() => {
  document.execCommand('selectAll');
  window.dispatchEvent(new Event('resize'));
  const text = getSelection().toString();
  getSelection().removeAllRanges();
  return text.length > 0 && !text.includes('いまここ') && getComputedStyle(document.querySelector('#map .tile')).userSelect === 'none';
})()`), true);
await js(`document.querySelector('[data-map=large]').click()`);
await shot('04-map-outside.png', false);
await js(`document.getElementById('mapHereBtn').click()`);
await js(`document.querySelector('#map .tag')?.click()`);
await shot('08-place-sheet.png', false);
await js(`document.getElementById('placeDlg').close()`);
await js(`document.querySelector('[data-period=month]').click(); document.querySelector('#periodOut').scrollIntoView({block:'center'})`);
await shot('05-period-month.png', false);
await js(`document.querySelector('.story[data-i]')?.click()`);
await shot('06-story-card.png', false);
await js(`document.getElementById('storyDlg').close(); document.querySelector('.settings').open = true; document.querySelector('.settings').scrollIntoView()`);
await shot('07-settings.png', false);
// 蝦夷地(箱館の少し先)まで進めて、塗った大図が出るか
await js(`(async () => {
  const store = await import('./store.js'), L = await import('./lib.js');
  const s = await store.load();
  s.days[L.addDays(s.settings.startDate, 0)] = { steps: 1300000, fetchedAt: Date.now(), src: 'dev' };
  await store.save(s);
})()`);
await cmd('Page.reload');
await sleep(3000);
await js(`document.querySelector('.map-panel').scrollIntoView()`);
await shot('09-map-ezo.png', false);
// 大図の境目(large-014 と 015、北緯41.88度。道では約907km)の少し手前にして、隣の大図と道がつながるか
await js(`(async () => {
  const store = await import('./store.js'), L = await import('./lib.js');
  const s = await store.load(), d0 = s.settings.startDate;
  s.days[d0].steps = 0;
  s.days[d0].steps = Math.round((905 - L.kmThrough(s, L.dayKey())) / (s.settings.strideCm / 100000));
  await store.save(s);
})()`);
await cmd('Page.reload');
await sleep(3000);
await js(`document.querySelector('.map-panel').scrollIntoView(); const b = document.getElementById('map'); b.scrollTop -= b.clientHeight * 0.3`);
await shot('10-map-border.png', false);
console.log('エラー表示:', await js(`document.getElementById('syncMsg').textContent`));
ws.close();
