// node --test app/test/   (依存なし)
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import * as L from '../lib.js';

const geo = JSON.parse(readFileSync(new URL('../../proto/route/ino1800_hakodate_matsumae.geojson', import.meta.url), 'utf8'));
const route = L.buildRoute(geo);
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg}: ${a} と ${b}`);

test('距離: haversine', () => {
  near(L.haversineKm([139.7671, 35.6812], [135.4959, 34.7024]), 403, 2, '東京駅〜大阪駅の直線');
  near(L.haversineKm([140, 41], [140, 42]), 111.2, 0.2, '緯度1度');
  assert.equal(L.haversineKm([140, 41], [140, 41]), 0);
});

test('距離: 道の累積と地点の位置', () => {
  assert.ok(route.total > 80 && route.total < 120, `箱館〜松前の道 ${route.total}km`);
  assert.equal(route.places[0].name, '箱館');
  near(route.places[0].at, 0, 1e-9, '起点');
  near(route.places.at(-1).at, route.total, 1e-6, '終点');
  for (let i = 1; i < route.places.length; i++) assert.ok(route.places[i].at >= route.places[i - 1].at, '順番どおり');
  // 道の頂点にある地点は、累積距離そのものの位置になる
  const kikonai = route.places.find(p => p.name === '木古内');
  near(kikonai.at, route.cum[10], 1e-6, '木古内');
  assert.deepEqual(L.pointAt(route, route.cum[10]), route.line[10]);
  assert.deepEqual(L.pointAt(route, -5), route.line[0]);
  assert.deepEqual(L.pointAt(route, 1e6), route.line.at(-1));
});

test('歩数→距離: 70cm で 10000歩 = 7km、2倍で14km', () => {
  near(L.stepsToKm(10000, 70), 7, 1e-9, '等倍');
  near(L.stepsToKm(10000, 70, 2), 14, 1e-9, '2倍');
});

test('取り込んでいない日: 確定していない日だけ', () => {
  const at = (key, h) => L.parseDay(key).getTime() + h * 3600000;
  const days = {
    '2026-12-01': { steps: 5000, fetchedAt: at('2026-12-03', 0) },  // 次の日の終わりの後 → 確定
    '2026-12-02': { steps: 5000, fetchedAt: at('2026-12-03', 6) },  // 終わって6時間 → 時計の同期待ち、もう一度
    '2026-12-03': { steps: 900, fetchedAt: at('2026-12-03', 10) },  // その日のうち → もう一度
    // 12-04 は無い
  };
  assert.deepEqual(L.missingDays('2026-12-01', '2026-12-05', days), ['2026-12-02', '2026-12-03', '2026-12-04', '2026-12-05']);
  assert.ok(L.isSettled('2026-12-02', { fetchedAt: at('2026-12-03', 12) }), '12時間ちょうどで確定');
  assert.deepEqual(L.missingDays('2026-12-05', '2026-12-05', {}), ['2026-12-05'], '初日は今日');
});

test('取り込む範囲: 続いている日ごと、90日ずつ、年またぎ', () => {
  assert.deepEqual(L.fetchRanges(['2026-12-30', '2026-12-31', '2027-01-01', '2027-01-05']), [
    { start: '2026-12-30', end: '2027-01-02' },
    { start: '2027-01-05', end: '2027-01-06' },
  ]);
  const keys = L.dayRange('2026-01-01', '2026-12-31'); // 365日
  const r = L.fetchRanges(keys);
  assert.deepEqual(r.map(x => L.daysBetween(x.start, x.end)), [90, 90, 90, 90, 5]);
  assert.equal(r[0].start, '2026-01-01');
  assert.equal(r.at(-1).end, '2027-01-01');
});

test('日付: 月曜はじまり・夏時間でない日数', () => {
  assert.equal(L.weekStart('2026-12-13'), '2026-12-07'); // 日曜 → その週の月曜
  assert.equal(L.weekStart('2026-12-07'), '2026-12-07');
  assert.equal(L.daysBetween('2026-02-27', '2026-03-02'), 3);
});

test('倍速の記録: 変えた日から効き、前の日は変わらない', () => {
  let log = [];
  log = L.setSpeed(log, '2026-12-05', 2);
  log = L.setSpeed(log, '2026-12-05', 5);   // 同じ日に変え直す → 記録は1つ
  log = L.setSpeed(log, '2026-12-08', 1);
  log = L.setSpeed(log, '2026-12-09', 1);   // 変わらない → 足さない
  assert.deepEqual(log, [{ from: '2026-12-05', mult: 5 }, { from: '2026-12-08', mult: 1 }]);
  assert.equal(L.multFor('2026-12-04', log), 1);
  assert.equal(L.multFor('2026-12-06', log), 5);
  assert.equal(L.multFor('2026-12-10', log), 1);

  const state = { settings: { ...L.DEFAULT_SETTINGS, startDate: '2026-12-01', speedLog: log },
    days: Object.fromEntries(L.dayRange('2026-12-01', '2026-12-10').map(k => [k, { steps: 10000, fetchedAt: 0 }])) };
  near(L.dayKm(state, '2026-12-06'), 35, 1e-9, '5倍の日');
  near(L.kmThrough(state, '2026-12-10'), 7 * 7 + 35 * 3, 1e-9, '合計');
  const s = L.periodSummary(state, route, '2026-12-01', '2026-12-10');
  assert.deepEqual(s.speedDays.map(d => d.date), ['2026-12-05', '2026-12-06', '2026-12-07']);
  assert.equal(s.steps, 100000);
});

test('期間のまとめ: 通過した地名', () => {
  const state = { settings: { ...L.DEFAULT_SETTINGS, startDate: '2026-12-01' }, days: {
    '2026-12-01': { steps: 1000, fetchedAt: 0 },    // 0.7km
    '2026-12-02': { steps: 60000, fetchedAt: 0 },   // 42km
  } };
  const s = L.periodSummary(state, route, '2026-12-02', '2026-12-02');
  near(s.km, 42, 1e-9, '距離');
  assert.ok(s.passed.every(p => p.at > 0.7 && p.at <= 42.7));
  assert.ok(s.passed.some(p => p.name === '木古内') === (route.places.find(p => p.name === '木古内').at <= 42.7));
  const w = L.whereAmI(route, 42.7);
  assert.ok(w.next && w.next.at > 42.7 && ['宿泊地', '終点'].includes(w.next.kind));
  assert.ok(L.whereAmI(route, 9999).done);
});

test('書き出し→読み込みで元に戻る・おかしいファイルは断る', () => {
  const state = { settings: { strideCm: 72, startDate: '2026-12-01', speedLog: [{ from: '2026-12-03', mult: 2 }], sourceFamily: 'google-wearables' },
    days: { '2026-12-01': { steps: 8123, fetchedAt: 1765000000000, src: 'google' }, '2026-12-02': { steps: 0, fetchedAt: 1765100000000, src: 'dev' } },
    diary: { '2026-12-01': { text: '朝、川ぞいを歩いた。\n夜は鍋。', at: 1765000000001 } } };
  assert.deepEqual(L.importJson(L.exportJson(state)), state);
  const { diary, ...old } = state; // 旅日記の無い前の書き出しも読める
  assert.deepEqual(L.importJson(L.exportJson(old)).diary, {});
  assert.throws(() => L.importJson(L.exportJson({ ...state, diary: { '2026-12-01': { text: 3 } } })));
  assert.throws(() => L.importJson('{"app":"other"}'));
  assert.throws(() => L.importJson(L.exportJson({ ...state, days: { '2026-12-01': { steps: -1 } } })));
  assert.throws(() => L.importJson(L.exportJson({ ...state, settings: { ...state.settings, strideCm: 0 } })));
  assert.throws(() => L.importJson('not json'));
});

test('往復の道: 帰路の点は km の位置に付く(投影しない)', () => {
  const line = [[140, 41], [140.1, 41], [140.2, 41]];
  const geo = { features: [
    { geometry: { type: 'LineString', coordinates: [...line, [140.1, 41.0001], [140, 41.0001]] }, properties: {} },
    { geometry: { type: 'Point', coordinates: [140.1, 41] }, properties: { name: 'A', kind: '宿泊地', km: 8.4 } },
    { geometry: { type: 'Point', coordinates: [140.1, 41] }, properties: { name: 'A', kind: '宿泊地', km: 25.2 } },
  ] };
  const r = L.buildRoute(geo);
  assert.deepEqual(r.places.map(p => p.at), [8.4, 25.2]);
});

test('本番のデータ(data/chapter1): 地点の km、往路と帰路の箱館', () => {
  const g = JSON.parse(readFileSync(new URL('../../data/chapter1/route.geojson', import.meta.url), 'utf8'));
  const r = L.buildRoute(g);
  const lineProps = g.features.find(f => f.geometry.type === 'LineString').properties;
  near(r.total, lineProps.total_km, lineProps.total_km * 0.002, '線の長さとデータの total_km');
  for (let i = 1; i < r.places.length; i++) assert.ok(r.places[i].order > r.places[i - 1].order, '行程の順のまま');
  const hako = r.places.filter(p => p.name === '箱館');
  assert.ok(hako.length >= 2, '箱館は2回以上');
  assert.ok(hako[1].at - hako[0].at > 100, `往路と帰路が別の位置: ${hako.map(p => p.at)}`);
  // km の位置の緯度経度は、その点の座標とほぼ同じ(船で着いた点も含めて 1km 以内)
  for (const p of r.places) assert.ok(L.haversineKm(L.pointAt(r, p.at), p.coord) < 1, `${p.name} ${p.at}km`);
});

test('札の重なり: 優先の高い札を残し、重なる札は捨てる', () => {
  const kept = L.pickLabels([
    { id: 'a', sx: 100, sy: 100, h: 50, prio: 1 },
    { id: 'b', sx: 110, sy: 120, h: 50, prio: 5 },  // a と重なる、優先が高い
    { id: 'c', sx: 140, sy: 100, h: 50, prio: 1 },  // 横に離れている
    { id: 'd', sx: 110, sy: 200, h: 50, prio: 1 },  // 縦に離れている
  ]);
  assert.deepEqual(kept.map(k => k.id).sort(), ['b', 'c', 'd']);
});

test('距離を記録の 3,225km に合わせる: 線の形はそのまま、進む距離だけ縮む', () => {
  const g = JSON.parse(readFileSync(new URL('../../data/chapter1/route.geojson', import.meta.url), 'utf8'));
  const raw = L.buildRoute(g), r = L.buildRoute(g, 3225);
  near(r.total, 3225, 1e-6, '全体');
  near(r.scale, 3225 / raw.total, 1e-12, '倍率');
  r.places.forEach((p, i) => near(p.at, raw.places[i].at * r.scale, 1e-9, p.name));
  // 同じ割合の所は同じ場所(地図の上の位置は変わらない)
  for (const t of [0.1, 0.37, 0.5, 0.9]) assert.deepEqual(L.pointAt(r, r.total * t), L.pointAt(raw, raw.total * t));
  // 次の宿場までの距離も縮んだ距離で出る
  const hako = r.places.find(p => p.name === '箱館');
  const w = L.whereAmI(r, L.walkBetween(r, 0, hako.at - 1)); // 歩いた距離(船の区間は数えない)
  near(w.toNext, w.next.at - (hako.at - 1), 1e-9, '次の宿場まで');
  assert.ok(w.next.at <= hako.at);
});

test('札のシート: 忠敬の時代と現在の2面、無いときは null', () => {
  const cands = [{ name: '箱館', visit: 1 }, { name: '箱館', visit: 2 }];
  const batch = { items: [
    { index: 1, place: '箱館', specialty: { title: '昆布', body: 'b1' }, then: { title: '江戸後期の箱館', body: 't', sources: ['s'] } },
    { index: 2, place: '箱館', episode: { title: '帰り道', body: 'b2' }, now: { body: '今の函館' } },
    { index: 2, place: '箱館', specialty: { title: '空', body: '' } },
  ] };
  const st = L.storiesFromBatch(batch, cands);
  const s = L.placeSheet(st, '箱館');
  assert.equal(s.then.body, 't');
  assert.deepEqual(s.then.sources, ['s']);
  assert.equal(s.now.body, '今の函館');
  assert.equal(s.now.title, '');
  assert.deepEqual(s.others.map(x => x.title), ['昆布', '帰り道'], '何回目に通ったときの分もすべて、空の話は出さない');
  const none = L.placeSheet(st, '松前');
  assert.equal(none.then, null);
  assert.equal(none.now, null);
  assert.equal(none.others.length, 0);
});

test('今いる所の図: 入っている図のうちいちばん細かい図、無ければ小図', () => {
  const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
  const index = read('../maps/index.json');
  const metas = Object.fromEntries(Object.entries(index).map(([lv, files]) => [lv, files.map(f => read(`../maps/${f}`))]));
  const best = ll => { const r = L.bestMap(metas, ll); return r.meta && `${r.level}:${r.meta.name || 'small'}`; };
  // 本州の大図(large-001〜013)も一覧に入ったので、千住はいちばん細かい大図
  assert.equal(best([139.80, 35.75]), 'large:large-001', '千住: 本州の大図');
  assert.equal(best([139.88, 36.55]), 'large:large-002', '宇都宮: 本州の大図');
  assert.equal(best([140.43, 41.68]), 'large:large-014', '木古内');
  assert.equal(best([140.60, 42.20]), 'large:large-015', '別の大図(森のあたり)');
  for (const lon of [137, 139.64, 141.5, 142.63, 142.65]) {
    for (const lat of [43.2, 43.45, 43.684]) {
      assert.ok(metas.mid.some(m => L.inBounds(m, [lon, lat])), `北海道北側の中図の隙間 ${lon}, ${lat}`);
    }
  }
  // 大図は塗れるたびに増えるので、期待値はデータから決める
  const far = [145.5, 43.3]; // 根室のあたり
  const farLarge = metas.large.find(m => L.inBounds(m, far));
  assert.equal(best(far), farLarge ? `large:${farLarge.name}` : 'mid:mid-005', '絵のある大図が無ければ中図(根室)');
  assert.equal(best([100, 10]), 'small:small', 'どれにも入らない');
  assert.equal(L.bestMap({}, [140, 41]).level, 'small', '図がまだ読めていない');
  assert.ok(!L.inBounds(metas.large.find(m => m.name === 'large-014'), [139.8, 35.75]));
  // 自分で大図を選んだとき: 入る図が無ければ、いちばん近い大図
  const center = m => [(m.bounds.west + m.bounds.east) / 2, (m.bounds.south + m.bounds.north) / 2];
  const pt = [146.5, 41.0]; // どの大図にも入らない海の上
  assert.ok(!metas.large.some(m => L.inBounds(m, pt)));
  const nearest = [...metas.large].sort((a, b) => L.haversineKm(center(a), pt) - L.haversineKm(center(b), pt))[0];
  assert.equal(L.mapIn(metas, 'large', pt).name, nearest.name, 'いちばん近い大図');
  assert.equal(L.mapIn(metas, 'large', [140.43, 41.68]).name, 'large-014');
  // 一覧の図は、下絵(陸地マスク)があるものだけ。仕上げは maps/edo_style.py がプログラムで描く(本州の大図・埋め枠は Gemini で塗っていない)
  for (const f of [...index.mid, ...index.large]) assert.ok(['chapter1', 'chapter2'].some(ch => existsSync(new URL(`../../maps/${ch}/${f.split('-')[0]}/${f.replace('.json', '_landmask.png')}`, import.meta.url))), f);
});

test('大図を並べて1枚にする: 隣の図と境目がぴったり合う', () => {
  const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
  const large = read('../maps/index.json').large.map(f => read(`../maps/${f}`));
  const mo = L.mosaic(large);
  const t = Object.fromEntries(mo.tiles.map(x => [x.meta.name, x]));
  for (const x of mo.tiles) {
    near(x.width, x.meta.width, 0.01, `${x.meta.name} の幅は元の図と同じ`);
    near(x.height, x.meta.height, 0.01, `${x.meta.name} の高さ`);
    assert.ok(x.left > -0.01 && x.top > -0.01 && x.left + x.width <= mo.width + 0.01 && x.top + x.height <= mo.height + 0.01);
  }
  // large-015 は large-014 の真北、large-018 は large-015 の真東
  near(t['large-015'].top + t['large-015'].height, t['large-014'].top, 0.01, '014 と 015 の境目');
  near(t['large-015'].left, t['large-014'].left, 0.01, '014 と 015 の西の端');
  near(t['large-018'].left, t['large-015'].left + t['large-015'].width, 0.01, '015 と 018 の境目');
  near(t['large-018'].top, t['large-015'].top, 0.01, '015 と 018 の北の端');
  // 緯度経度は小数6桁に丸めてあるので 0.01px まで許す
  // 1枚の地図の座標と、各図の中の座標が同じ点を指す(toPx の式で確かめる)
  const merc = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
  const toPx = (m, [lon, lat]) => [(lon - m.bounds.west) / (m.bounds.east - m.bounds.west) * m.width,
    (merc(m.bounds.north) - merc(lat)) / (merc(m.bounds.north) - merc(m.bounds.south)) * m.height];
  for (const ll of [[140.4, 41.6], [140.85, 42.2], [141.2, 42.425307]]) {
    const x = mo.tiles.find(x => L.inBounds(x.meta, ll));
    const [a, b] = toPx(mo, ll), [c, d] = toPx(x.meta, ll);
    near(a, x.left + c, 0.01, `${ll} の x`); near(b, x.top + d, 0.01, `${ll} の y`);
  }
  // 1枚だけでも使える(小図)
  const small = read('../maps/small.json'), ms = L.mosaic([small]);
  near(ms.width, small.width, 0.01, '小図の幅'); near(ms.tiles[0].left, 0, 1e-9, '小図の左');
});

test('大図を選んだとき、図の枠の間でも並べた地図の中なら現在地を出せる', () => {
  const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
  const large = read('../maps/index.json').large.map(f => read(`../maps/${f}`)), mo = L.mosaic(large);
  // 道から離れた沖(三陸沖・常磐沖)は大図の枠が無いが、並べた地図の外ではない
  for (const ll of [[143, 38], [144, 40]]) {
    assert.ok(!large.some(m => L.inBounds(m, ll)), `${ll} はどの大図の枠にも入らない`);
    assert.ok(L.inBounds(mo, ll), `${ll} は並べた地図の中`);
  }
  assert.ok(!L.inBounds(mo, [100, 10]), '遠い所は並べた地図の外');
});

test('道のどこでも、今いる所を真ん中にした大図の画面の四隅まで大図の絵がある', () => {
  const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
  const large = read('../maps/index.json').large.map(f => read(`../maps/${f}`));
  const merc = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
  const lat = m => (2 * Math.atan(Math.exp(m)) - Math.PI / 2) * 180 / Math.PI;
  const f = large[0], W = f.bounds.east - f.bounds.west, H = merc(f.bounds.north) - merc(f.bounds.south);
  for (const ch of ['chapter1', 'chapter2']) {
    const geo = read(`../../data/${ch}/route.geojson`);
    const pts = geo.features.flatMap(x => x.geometry.type === 'LineString' ? x.geometry.coordinates : x.geometry.type === 'MultiLineString' ? x.geometry.coordinates.flat() : []);
    for (const [lon, la] of pts.filter((_, i) => i % 7 === 0)) {
      for (const dx of [-0.5, 0, 0.5]) for (const dy of [-0.5, 0, 0.5]) {
        const ll = [lon + dx * W, lat(merc(la) + dy * H)];
        assert.ok(large.some(m => L.inBounds(m, ll)), `${ch} ${lon},${la} の画面の ${dx},${dy} に大図が無い`);
      }
    }
  }
});

test('並べた大図の中にある土地の名前は、全部どれかの大図の上にある(穴に下の段の絵を見せない)', () => {
  const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
  const large = read('../maps/index.json').large.map(f => read(`../maps/${f}`)), mo = L.mosaic(large);
  const places = read('../../data/places_detail.json').places.filter(p => L.inBounds(mo, [p.lon, p.lat]));
  assert.ok(places.length > 300);
  assert.deepEqual(places.filter(p => !large.some(m => L.inBounds(m, [p.lon, p.lat]))).map(p => p.name), []);
  // style.css は、大図の無い沖に大図1枚を横9枚の幅で並べる
  assert.equal(Math.round((mo.bounds.east - mo.bounds.west) / (large[0].bounds.east - large[0].bounds.west)), 9);
});

test('名産・エピソードの下書き(batch01)をカードにする', () => {
  const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
  const batch = read('../../data/chapter1/stories/batch01.json'), cands = read('../../data/chapter1/candidates.json');
  const cards = L.storiesFromBatch(batch, cands);
  const filled = batch.items.flatMap(i => [i.specialty, i.episode, i.then, i.now]).filter(x => x?.body).length;
  assert.equal(cards.length, filled, '中身のある話だけ');
  for (const c of cards) {
    assert.ok(['名産', 'エピソード', '忠敬の時代', '現在'].includes(c.kind) && c.body && Array.isArray(c.sources));
    assert.ok(cands.some(x => x.name === c.place && x.visit === c.visit), `${c.place} が候補地にある`);
  }
  assert.ok(cards.some(c => c.place === '深川黒江町' && c.kind === '名産' && c.sources.length));
  // 地名が合わないときは visit を付けない(何回目でも出す)
  assert.equal(L.storiesFromBatch({ items: [{ index: 1, place: '別の所', specialty: { title: 't', body: 'b' } }] }, cands)[0].visit, undefined);
});

test('章の切り替え: 歩く長さ(distance_km - boat_km)で進み、最後の章で止まる', () => {
  const ch = [{ distance_km: 100, boat_km: 10 }, { distance_km: 50 }, { distance_km: 30 }];
  assert.deepEqual(L.chapterAt(ch, 0), { index: 0, start: 0 });
  assert.deepEqual(L.chapterAt(ch, 89.9), { index: 0, start: 0 });
  assert.deepEqual(L.chapterAt(ch, 90), { index: 1, start: 90 });
  assert.deepEqual(L.chapterAt(ch, 139.9), { index: 1, start: 90 });
  assert.deepEqual(L.chapterAt(ch, 140), { index: 2, start: 140 });
  assert.deepEqual(L.chapterAt(ch, 9999), { index: 2, start: 140 }, '最後の章の終わりを越えても最後の章');
  assert.deepEqual(L.chapterAt([{ distance_km: 5 }], 99), { index: 0, start: 0 });
});

test('期間のまとめ: 章の始まり(offset)を引いて、この章で通った所だけ出す', () => {
  const state = { settings: { ...L.DEFAULT_SETTINGS, startDate: '2026-12-01' }, days: { '2026-12-01': { steps: 60000, fetchedAt: 0 } } }; // 42km
  const r = L.periodSummary(state, route, '2026-12-01', '2026-12-01', 30); // この章は30kmの所から始まった
  near(r.km, 42, 1e-9, '距離は旅全体のまま');
  assert.ok(r.passed.every(p => p.at > 0 && p.at <= 12), '章の中では 0〜12km');
  assert.equal(L.periodSummary(state, route, '2026-12-01', '2026-12-01', 100).passed.length, 0, 'まだこの章に入っていない');
});

// ---- 船の区間(歩数を使わず自動で渡る) ----
// 道 0〜100km(赤道の上の線で、ちょうど 100km)。20〜30km が船(10km)、70〜75km も船(5km)。宿泊地は 10, 25(船の中)なし, 40, 80, 100(終点)
const boatGeo = { features: [
  { geometry: { type: 'LineString', coordinates: [[0, 0], [0.45, 0], [100 / 111.19508372419, 0]] },
    properties: { boat_legs: [{ from_: 'A', to: 'B', from_km: 20, to_km: 30 }, { from_km: 70, to_km: 75 }] } },
  ...[['出発', 0], ['宿泊地', 10], ['宿泊地', 20], ['宿泊地', 30], ['宿泊地', 40], ['宿泊地', 80], ['終点', 100]].map(([kind, km]) => ({
    geometry: { type: 'Point', coordinates: [140, 41] }, properties: { name: `p${km}`, kind, km } })),
] };
const br = L.buildRoute(boatGeo);

test('船の区間: buildRoute が区間と歩く長さを出す', () => {
  near(br.boatKm, 15, 1e-5, '船の合計');
  near(br.walkTotal, 85, 1e-5, '歩く長さ');
  assert.equal(br.boats.length, 2);
  near(br.boats[0].fromAt, 20, 1e-5); near(br.boats[0].len, 10, 1e-5);
  assert.equal(br.boats[0].from, 'A');
  assert.equal(L.buildRoute(geo).boats.length, 0, '船の無い道');
});

test('船の区間: 入口に着いたら出口まで歩かずに進む・余った歩数は先へ', () => {
  near(L.walkToPos(br, 19.9), 19.9, 1e-5, '入口の手前');
  near(L.walkToPos(br, 20), 30, 1e-5, '入口に着いたら出口');
  near(L.walkToPos(br, 25), 35, 1e-5, '余りは出口から先へ');
  near(L.walkToPos(br, 60), 75, 1e-5, '2つ目の入口(70-10=60 歩)');
  near(L.walkToPos(br, 65), 80, 1e-5, '2つ目の出口から先');
  near(L.walkToPos(br, 1e6), 100, 1e-5, '終点で止まる');
  near(L.walkBetween(br, 15, 40), 15, 1e-5, '15→40 は 25km のうち船 10km');
  near(L.walkBetween(br, 0, 100), 85, 1e-5);
});

test('船の区間: 今いる所・残り・次の宿場までは歩く距離', () => {
  let w = L.whereAmI(br, 18);
  assert.equal(w.next.name, 'p20');
  near(w.toNext, 2, 1e-5, '次の宿場(船の入口)まで');
  assert.equal(w.ferry, null);
  w = L.whereAmI(br, 20);
  assert.equal(w.last.name, 'p30'); assert.equal(w.ferry?.from, 'A', '船の出口に着いた');
  near(w.pos, 30, 1e-5); near(w.walked, 20, 1e-5);
  assert.equal(w.next.name, 'p40'); near(w.toNext, 10, 1e-5);
  near(w.remaining, 65, 1e-5, '章の残り(歩く距離)');
  assert.equal(L.whereAmI(br, 22).ferry?.from, 'A', '次の宿場に着くまでは、最後に着いた所が船の出口');
  w = L.whereAmI(br, 30);   // 位置 40(p40 に着いた)。次の宿場 80 までは 40km のうち船 5km
  assert.equal(w.ferry, null, '次の宿場を通ったら出さない');
  near(w.toNext, 35, 1e-5, '船をまたぐ次の宿場まで');
  w = L.whereAmI(br, 85);
  assert.ok(w.done); near(w.remaining, 0, 1e-5); near(w.walked, 85, 1e-5);
});

test('船の区間: 期間のまとめは歩いた距離と、通った所・渡った船', () => {
  const st = { settings: { strideCm: 100, startDate: '2026-12-01', speedLog: [] }, days: {
    '2026-12-01': { steps: 15000, fetchedAt: 0 },   // 15km
    '2026-12-02': { steps: 10000, fetchedAt: 0 },   // 10km → 計25km歩いた = 位置 35(船を渡った)
  } };
  const s = L.periodSummary(st, br, '2026-12-02', '2026-12-02');
  near(s.km, 10, 1e-5, '歩いた距離');
  assert.deepEqual(s.passed.map(p => p.name), ['p20', 'p30'], '船の出口(p30)も通った所');
  assert.equal(s.ferries.length, 1);
  assert.equal(L.periodSummary(st, br, '2026-12-01', '2026-12-01').ferries.length, 0);
  // 章の始まりのずれ(offset)があっても同じ
  assert.equal(L.periodSummary({ ...st, days: { '2026-12-02': { steps: 10000, fetchedAt: 0 } } }, br, '2026-12-02', '2026-12-02', 10).ferries.length, 0);
});

test('船の区間: 本番の蝦夷地編(data/chapter1)は船2区間・chapters.json の boat_km と合う', () => {
  const g = JSON.parse(readFileSync(new URL('../../data/chapter1/route.geojson', import.meta.url), 'utf8'));
  const chapters = JSON.parse(readFileSync(new URL('../chapters.json', import.meta.url), 'utf8'));
  const r = L.buildRoute(g, chapters[0].distance_km);
  assert.equal(r.boats.length, 2);
  assert.deepEqual(r.boats.map(b => [b.from, b.to]), [['三厩', '吉岡'], ['松前', '三厩']]);
  near(r.boatKm, chapters[0].boat_km, 0.05, 'chapters.json の boat_km');
  near(r.walkTotal, chapters[0].distance_km - chapters[0].boat_km, 0.05, '歩く長さ');
  // 三厩の入口に歩いて着いたら吉岡
  const mi = r.places.find(p => p.name === '三厩');
  const w = L.whereAmI(r, L.walkBetween(r, 0, mi.at));
  assert.equal(w.last.name, '吉岡'); assert.equal(w.ferry.from, '三厩');
  // 終点まで歩くと、歩く長さで終わり
  assert.ok(L.whereAmI(r, r.walkTotal).done);
  assert.ok(!L.whereAmI(r, r.walkTotal - 1).done);
});

test('船の区間: 出口に着いたら、入口のカードも残す(入口で止まらず渡るため)', () => {
  const cands = [10, 20, 30, 40].map(km => ({ name: `p${km}`, km }));   // 20 が船の入口、30 が出口
  const names = pos => L.cardPlaces(br, cands, pos).map(c => c.name);
  assert.deepEqual(names(5), [], '最初の町の前');
  assert.deepEqual(names(15), ['p10']);
  assert.deepEqual(names(L.whereAmI(br, 20).pos), ['p20', 'p30'], '船の出口(位置 30): 入口と出口');
  assert.deepEqual(names(35), ['p20', 'p30'], '次の候補地に着くまでは両方');
  assert.deepEqual(names(40), ['p40'], '次に着いたら入口のカードは消える');
  assert.deepEqual(L.cardPlaces(L.buildRoute(geo), [{ name: 'a', km: 1 }], 5).map(c => c.name), ['a'], '船の無い道');
  // 本番: 三厩に着いたら、三厩と吉岡のカード
  const g = JSON.parse(readFileSync(new URL('../../data/chapter1/route.geojson', import.meta.url), 'utf8'));
  const r = L.buildRoute(g, 3225);
  const cs = JSON.parse(readFileSync(new URL('../../data/chapter1/candidates.json', import.meta.url), 'utf8')).map(c => ({ ...c, km: c.km * r.scale })).sort((a, b) => a.km - b.km);
  const w = L.whereAmI(r, L.walkBetween(r, 0, r.places.find(p => p.name === '三厩').at));
  assert.deepEqual(L.cardPlaces(r, cs, w.pos).map(c => `${c.name}${c.visit}`), ['三厩1', '吉岡1']);
});

test('本番のデータ(data/chapter2): 地点の km、深川は3回、名産・エピソードの下書きが候補地に合う', () => {
  const read = p => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
  const g = read('../../data/chapter2/route.geojson'), cands = read('../../data/chapter2/candidates.json');
  const r = L.buildRoute(g, 3122.38);
  near(r.total, 3122.38, 1e-6, '記録の距離に合わせる');
  for (let i = 1; i < r.places.length; i++) assert.ok(r.places[i].order > r.places[i - 1].order, '行程の順のまま');
  assert.equal(r.places.filter(p => p.name === '深川黒江町').length, 3, '出発・自宅で13泊・帰着');
  for (const p of r.places) assert.ok(L.haversineKm(L.pointAt(r, p.at), p.coord) < 1.5, `${p.name} ${p.at}km`);
  const chapters = read('../../app/chapters.json');
  assert.deepEqual(chapters.map(c => c.id), ['chapter1', 'chapter2']);
  const cards = chapters[1].story_batches.flatMap(u => L.storiesFromBatch(read(new URL(u, new URL('../', import.meta.url))), cands));
  assert.ok(cards.length > 300 && cards.every(c => c.body && c.sources.length && cands.some(x => x.name === c.place && x.visit === c.visit)), `${cards.length} 件`);
});

// ---- 旅日記 ----
test('旅日記: 漢数字・和暦・里', () => {
  assert.equal(L.kanjiNum(7820), '七千八百二十');
  assert.equal(L.kanjiNum(12345), '一万二千三百四十五');
  assert.equal(L.kanjiNum(10000), '一万');
  assert.equal(L.kanjiNum(1010), '千十');
  assert.equal(L.kanjiDigits('寛政12年閏4月19日'), '寛政十二年閏四月十九日');
  assert.equal(L.warekiOf('2026-12-13'), '令和八年十二月十三日');
  assert.equal(L.warekiOf('2019-05-01'), '令和元年五月一日');
  assert.equal(L.weekdayOf('2026-12-13'), '日');
  assert.equal(L.riText(5.5), '一里半ほど');
  assert.equal(L.riText(7.9), '二里ほど');
  assert.equal(L.riText(1.1), '十町ほど');
  assert.equal(L.riText(0), '');
});

test('旅日記: その日の道のり・忠敬の一行(本番の蝦夷地編)', () => {
  const g = JSON.parse(readFileSync(new URL('../../data/chapter1/route.geojson', import.meta.url), 'utf8'));
  const r = L.buildRoute(g, 3225);
  const by = n => r.places.find(p => p.name === n);
  // 大沢(宿)の少し先から、古河(宿)の少し先まで
  const t = L.dayTrip(r, by('大沢').at + 0.5, by('古河').at + 0.5);
  assert.equal(t.from.name, '大沢');
  assert.equal(t.to.name, '古河');
  assert.equal(t.stay.name, '古河');
  assert.ok(t.passed.some(p => p.name === '栗橋'));
  assert.equal(L.tripTitle(t), '大沢より古河へ');
  const line = L.tadatakaLine(t);
  assert.equal(line.text, '忠敬、古河城下に泊まる');
  assert.equal(line.when, by('古河').wareki);
  assert.match(line.note, /宿/);
  // 地点を通らなかった日: この先の地点の一行
  const mid = L.dayTrip(r, by('大沢').at + 0.5, by('大沢').at + 1.5);
  assert.equal(mid.passed.length, 0);
  assert.equal(L.tripTitle(mid), `大沢より${mid.next.name}へ向かう`);
  const ah = L.tadatakaLine(mid);
  assert.ok(ah.ahead);
  assert.equal(ah.place, mid.next);
  near(mid.toNext, mid.next.at - (by('大沢').at + 1.5), 1e-6, '次の地点まで');
  // 歩かなかった日
  const still = L.dayTrip(r, by('古河').at + 0.5, by('古河').at + 0.5);
  assert.equal(L.tripTitle(still), '古河にとどまる');
  assert.equal(still.stay, null);
  // 章が変わった日: 出発から
  const first = L.dayTrip(r, -3, 12);
  assert.ok(first.newChapter);
  assert.equal(first.from.kind, '出発');
  // 推定の日付の通過点は「ごろ」
  const est = r.places.find(p => p.kind === '通過点' && p.date_certainty !== '日記どおり');
  assert.match(L.tadatakaLine({ stay: null, to: est }).when, /ごろ$/);
});

test('旅日記: 船で渡った日の見出し', () => {
  const t = L.dayTrip(br, 15, 25); // 20km で船(歩かず30kmへ)、さらに5km
  assert.equal(t.ferries.length, 1);
  assert.match(L.tripTitle(t), /より船で/);
});

test('旅日記: 巻物に出す日は、歩いた日と書いた日(古い順)', () => {
  const state = { settings: { ...L.DEFAULT_SETTINGS, startDate: '2026-12-02' },
    days: { '2026-12-02': { steps: 5000 }, '2026-12-03': { steps: 0 }, '2026-12-04': { steps: 100 } },
    diary: { '2026-12-01': { text: '旅の支度' }, '2026-12-03': { text: '雨で歩かず' }, '2026-12-05': { text: '' }, '2026-12-09': { text: 'まだ来ない日' } } };
  assert.deepEqual(L.diaryDays(state, '2026-12-05'), ['2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04']);
});

test('地図の名前: 指や地図が動いていたら開かない', () => {
  const down = { x: 100, y: 200, left: 50, top: 60 };
  assert.ok(L.isTap(down, { x: 104, y: 203, left: 50, top: 60 }));
  assert.ok(!L.isTap(down, { x: 100, y: 230, left: 50, top: 60 }), '指が動いた');
  assert.ok(!L.isTap(down, { x: 100, y: 200, left: 90, top: 60 }), '地図が動いた');
});

test('地図の名前: 押せる範囲が重なる所は、指に近い字の名前', () => {
  const r = (id, x) => ({ id, hit: { left: x - 22, top: 0, width: 44, height: 44 }, text: { left: x - 6, top: 7, width: 12, height: 30 } });
  const rects = [r('a', 100), r('b', 113)];
  assert.equal(L.nearestName({ x: 101, y: 20 }, rects).id, 'a');
  assert.equal(L.nearestName({ x: 112, y: 20 }, rects).id, 'b');
  assert.equal(L.nearestName({ x: 80, y: 20 }, rects).id, 'a');
  assert.equal(L.nearestName({ x: 300, y: 20 }, rects), null);
});

test('地図の名前: 文はどれも地図の名前に結べて、出典がある', () => {
  const read = f => JSON.parse(readFileSync(new URL(`../../data/${f}.json`, import.meta.url), 'utf8'));
  const { places } = read('places_detail'), { notes } = read('place_notes');
  assert.equal(Object.keys(notes).length, 139);
  for (const [name, n] of Object.entries(notes)) {
    const same = places.filter(p => p.name === name);
    assert.equal(same.length, 1, `${name}: 地図の名前が ${same.length} 件`);
    const [p] = same;
    assert.ok(n.body.length >= 50 && n.body.length <= 200, `${p.name}: ${n.body.length}字`);
    assert.ok(n.sources.length && n.sources.every(s => /^https?:\/\//.test(s.url) && s.checked), `${p.name} の出典`);
    if (n.missing) assert.match(n.body, /記録.*見つかっていません/, p.name);
  }
});

test('地図の名前: 旅ごとの置き場所は、地図の名前の中のもので、道のある旅の分がそろう', () => {
  const read = f => JSON.parse(readFileSync(new URL(`../../data/${f}.json`, import.meta.url), 'utf8'));
  const at = read('name_places'), known = new Set(read('places_detail').places.map(p => p.name));
  assert.deepEqual(Object.keys(at), ['chapter1', 'chapter2']);
  for (const rows of Object.values(at)) for (const [name, [lon, lat, fs, style]] of Object.entries(rows)) {
    assert.ok(known.has(name), name);
    assert.ok(lon > 128 && lon < 146 && lat > 30 && lat < 46 && fs >= 8 && [0, 1, 2].includes(style), name);
  }
  for (const n of ['仙台城', '石巻', '江戸', '塩竈']) assert.ok(at.chapter1[n], `第1次に ${n} が無い`);
});

test('出典は長い URL でなく、サイト名で出す', () => {
  const sites = { 'ja.wikipedia.org': 'Wikipedia', 'inopedia.tokyo': 'InoPedia' };
  assert.deepEqual(L.sourceLabels(['https://ja.wikipedia.org/wiki/x', 'https://web.archive.org/web/2025/https://www.inopedia.tokyo/a?id=1',
    'https://ja.wikipedia.org/wiki/y', 'https://www.example.jp/z', '町史'], sites),
  ['Wikipedia(1)', 'InoPedia', 'Wikipedia(2)', 'example.jp', '町史']);
});

test('同じ町の名前は、塩釜と塩竈の字ちがいも同じ', () => {
  assert.ok(L.samePlace('塩釜', '塩竈'));
  assert.ok(L.samePlace('勝浦', '勝浦'));
  assert.ok(!L.samePlace('塩釜', '鹽竈社'));
});

test('画面の四角の重なり', () => {
  const a = { left: 0, top: 0, right: 10, bottom: 10 };
  assert.ok(L.overlaps(a, { left: 9, top: 9, right: 20, bottom: 20 }));
  assert.ok(!L.overlaps(a, { left: 10, top: 0, right: 20, bottom: 10 }), '接するだけ');
  assert.ok(!L.overlaps(a, { left: 7, top: 0, right: 20, bottom: 10 }, 4), '浅い重なり');
});

// 大図の札を、幅 390 の画面の座標で選ぶ(app.js の大図と同じ計算)
function largeTags(ch, walker) { // walker は旅人がいる地点の番号
  const read = f => JSON.parse(readFileSync(new URL(`../../${f}`, import.meta.url), 'utf8'));
  const { bounds: b } = read('app/maps/large-001.json'), R = 6378137, rad = d => d * Math.PI / 180;
  const mpc = R * rad(b.east - b.west) / 390; // 大図はどの図も同じ縮尺
  const route = L.buildRoute(read(`data/${ch}/route.geojson`), 1000);
  const px = ([lon, lat]) => [R * rad(lon) / mpc, -R * Math.log(Math.tan(Math.PI / 4 + rad(lat) / 2)) / mpc];
  const at = route.places[walker];
  return L.routeTags(route.places, px, at ? L.hereSlots(...px(at.coord), at.name) : []);
}

test('赤い札の選び方は、名前の置き場所を決めた Python と同じ', () => {
  const py = JSON.parse(readFileSync(new URL('../../data/red_tags.json', import.meta.url), 'utf8'));
  for (const [ch, names] of Object.entries(py)) assert.deepEqual(largeTags(ch).map(t => t.p.name), names, ch);
});

test('赤い札: 旅人がどこにいても、いつもは出ない札が出てこない', () => {
  for (const ch of ['chapter1', 'chapter2']) {
    const usual = new Set(largeTags(ch).map(t => t.p.name));
    for (let i = 0; i < 240; i++) assert.deepEqual(largeTags(ch, i).map(t => t.p.name).filter(n => !usual.has(n)), [], `${ch} ${i}`);
  }
});

// 名前を押したシートに出る、近くの出せない名前
const nearName = (places, notes, shown) => Object.keys(shown).filter(n => notes[n]).flatMap(n => L.nearNameNotes(n, places, notes, shown));

test('地図に出せない名前の文は、近くの赤い札か、近くの名前で読める', () => {
  const read = f => JSON.parse(readFileSync(new URL(`../../data/${f}.json`, import.meta.url), 'utf8'));
  const { places } = read('places_detail'), { notes } = read('place_notes'), at = read('name_places');
  for (const ch of Object.keys(at)) {
    const tags = largeTags(ch), got = tags.flatMap(t => L.nearbyNotes(t.p.name, tags, places, notes, at[ch])).concat(nearName(places, notes, at[ch]));
    assert.deepEqual([...new Set(got)].sort(), Object.keys(notes).filter(n => !at[ch][n]).sort(), `${ch}: 読めない名前がある`);
  }
});

test('旅人がいて近くの赤い札が消えても、出せない名前の文はどこかの札で読める', () => {
  const read = f => JSON.parse(readFileSync(new URL(`../../data/${f}.json`, import.meta.url), 'utf8'));
  const { places } = read('places_detail'), { notes } = read('place_notes'), at = read('name_places');
  for (const ch of Object.keys(at)) {
    const want = Object.keys(notes).filter(n => !at[ch][n]).sort(), all = largeTags(ch).map(t => t.p.name);
    const stops = JSON.parse(readFileSync(new URL(`../../data/${ch}/route.geojson`, import.meta.url), 'utf8'))
      .features.filter(f => f.geometry.type === 'Point').length;
    let hidden = 0;
    for (let i = 0; i < stops; i++) {
      const tags = largeTags(ch, i);
      const got = tags.flatMap(t => L.nearbyNotes(t.p.name, tags, places, notes, at[ch])).concat(nearName(places, notes, at[ch]));
      assert.deepEqual([...new Set(got)].sort(), want, `${ch}: 旅人が${i}番目の地点のとき読めない名前がある`);
      hidden += all.some(n => !tags.some(t => t.p.name === n));
    }
    assert.ok(hidden, '旅人が札を消す場合を通っていない');
  }
});
