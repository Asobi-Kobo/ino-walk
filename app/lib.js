// 計算だけの関数(画面・保存・通信に触らない)。test/lib.test.mjs で確かめる。

// ---- 日付(端末の時刻での "YYYY-MM-DD") ----
export const dayKey = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const parseDay = key => { const [y, m, d] = key.split('-').map(Number); return new Date(y, m - 1, d); };
export const addDays = (key, n) => { const d = parseDay(key); d.setDate(d.getDate() + n); return dayKey(d); };
export const daysBetween = (a, b) => Math.round((parseDay(b) - parseDay(a)) / 86400000); // 夏時間でも日数になる
export function dayRange(from, to) { const out = []; for (let k = from; k <= to; k = addDays(k, 1)) out.push(k); return out; }
export const weekStart = key => addDays(key, -((parseDay(key).getDay() + 6) % 7)); // 月曜はじまり

// ---- 距離 ----
export function haversineKm([lon1, lat1], [lon2, lat2]) {
  const r = Math.PI / 180, dLat = (lat2 - lat1) * r, dLon = (lon2 - lon1) * r;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371.0088 * Math.asin(Math.sqrt(a));
}

// GeoJSON(LineString 1本 + 地点の Point)から、道の累積距離と各地点の「道の上の位置(km)」を作る。
// 位置は点の km(起点からの道のり)を使う。往路と帰路で同じ所を通るため、投影すると帰路の点が往路に付く。km の無い古いデータだけ投影する
// totalKm を渡すと、線の形はそのままで、進む距離だけを全体で totalKm に縮める(伊能忠敬の記録の距離に合わせる)。
// scale は元の km → 進む km の倍率(候補地の km にも掛ける)
export function buildRoute(geojson, totalKm) {
  const line = geojson.features.find(f => f.geometry.type === 'LineString').geometry.coordinates;
  let cum = [0];
  for (let i = 1; i < line.length; i++) cum.push(cum[i - 1] + haversineKm(line[i - 1], line[i]));
  const scale = totalKm ? totalKm / cum[cum.length - 1] : 1;
  const places = geojson.features.filter(f => f.geometry.type === 'Point')
    .map(f => ({ ...f.properties, coord: f.geometry.coordinates,
      at: scale * (Number.isFinite(f.properties.km) ? f.properties.km : project(line, cum, f.geometry.coordinates)) }))
    .sort((a, b) => a.at - b.at);
  cum = cum.map(c => c * scale);
  // 船の区間(歩数を使わず自動で渡る)。LineString の properties.boat_legs: [{from_km, to_km, from_?, to?}](元の km)。形は app/README.md
  const legs = geojson.features.find(f => f.geometry.type === 'LineString').properties?.boat_legs || [];
  const boats = legs.map(b => ({ from: b.from_, to: b.to, fromAt: scale * b.from_km, toAt: scale * b.to_km, len: scale * (b.to_km - b.from_km) }))
    .sort((a, b) => a.fromAt - b.fromAt);
  const boatKm = boats.reduce((s, b) => s + b.len, 0), total = cum[cum.length - 1];
  return { line, cum, total, places, scale, boats, boatKm, walkTotal: total - boatKm };
}

// 歩いた距離(船の区間をのぞく)→ 道の上の位置(km)。船の入口に着いたら、出口まで歩かずに進む
export function walkToPos(route, walked) {
  let shift = 0;
  for (const b of route.boats || []) if (walked + shift >= b.fromAt) shift += b.len;
  return Math.min(walked + shift, route.total);
}

// 道の上の a〜b(km)のうち、歩く距離(船の区間をのぞく)
export function walkBetween(route, a, b) {
  let d = b - a;
  for (const x of route.boats || []) d -= Math.max(0, Math.min(b, x.toAt) - Math.max(a, x.fromAt));
  return d;
}

// 道の上の a〜b(km)の線(船の区間の図示用)
export function lineBetween(route, a, b) {
  return [pointAt(route, a), ...route.line.filter((_, i) => route.cum[i] > a && route.cum[i] < b), pointAt(route, b)];
}

// 点にいちばん近い道の上の位置(km)。短い区間なので緯度で縮めた平面で近似する
function project(line, cum, [lon, lat]) {
  const k = Math.cos(lat * Math.PI / 180);
  let best = Infinity, at = 0;
  for (let i = 1; i < line.length; i++) {
    const [ax, ay] = [line[i - 1][0] * k, line[i - 1][1]], [bx, by] = [line[i][0] * k, line[i][1]];
    const dx = bx - ax, dy = by - ay, len2 = dx * dx + dy * dy;
    const t = len2 ? Math.max(0, Math.min(1, ((lon * k - ax) * dx + (lat - ay) * dy) / len2)) : 0;
    const d = (lon * k - ax - t * dx) ** 2 + (lat - ay - t * dy) ** 2;
    if (d < best) { best = d; at = cum[i - 1] + t * (cum[i] - cum[i - 1]); }
  }
  return at;
}

// 道の上 km の位置の緯度経度
export function pointAt(route, km) {
  const { line, cum } = route;
  if (km <= 0) return line[0];
  for (let i = 1; i < line.length; i++) {
    if (km <= cum[i]) {
      const t = (km - cum[i - 1]) / (cum[i] - cum[i - 1] || 1);
      return [line[i - 1][0] + t * (line[i][0] - line[i - 1][0]), line[i - 1][1] + t * (line[i][1] - line[i - 1][1])];
    }
  }
  return line[line.length - 1];
}

// 歩いた所までの線(地図に描く用)
export function lineUpTo(route, km) {
  const pts = route.line.filter((_, i) => route.cum[i] < km);
  return [...pts, pointAt(route, km)];
}

// 札を重ならないように選ぶ。items: {sx, sy(画面の px、札の下端の点), h(札の高さ), prio}。prio の高い順に、先に置いた札と重なるものは捨てる
export function pickLabels(items, w = 24) {
  const kept = [];
  for (const t of [...items].sort((a, b) => b.prio - a.prio)) {
    if (!kept.some(k => Math.abs(k.sx - t.sx) < w && t.sy - t.h < k.sy && k.sy - k.h < t.sy)) kept.push(t);
  }
  return kept;
}

// 旅人と、その右の地名が先に取る場所(幅 390 の画面の px)。routeTags の extra に渡す
export const hereSlots = (x, y, name) => { const h = name.length * 15 + 6;
  return [{ here: true, sx: x, sy: y + 4, h: 70, prio: Infinity }, { here: true, sx: x + 34, sy: y - 50 + h, h, prio: Infinity }]; };

// 地図の赤い札を選ぶ: 出発・終点・宿泊地(泊数の多い順)。重なる札は出さない。toScreen は幅 390 の画面の px にする
// (maps/edo_names.py の red_tags も同じ選び方)。extra は先に場所を取る物(旅人と地名)。
// 旅人のまわりの札は隠すだけで、空いた所に別の札を出さない(名前の置き場所は、いつもの札だけをよけている)
export const routeTags = (places, toScreen, extra = []) => pickLabels([...extra, ...pickLabels(places
  .filter(p => p.kind !== '通過点')
  .map(p => { const [sx, sy] = toScreen(p.coord); return { p, sx, sy, h: p.name.length * 16 + 12,
    prio: p.kind === '宿泊地' ? p.nights || 1 : 1000 }; }), 40)], 40).filter(t => !t.here);

// その旅の地図に出せない名前の文は、いちばん近い赤い札(30km まで)のシートで読めるようにする。札 stop に付く名前の一覧
export const nearbyNotes = (stop, tags, places, notes, shown, km = 30) => places.filter(p => notes[p.name] && !shown[p.name]).filter(p => {
  const d = c => haversineKm(c, [p.lon, p.lat]);
  const best = tags.reduce((a, b) => d(b.p.coord) < d(a.p.coord) ? b : a, tags[0]);
  return best && best.p.name === stop && d(best.p.coord) <= km;
}).map(p => p.name);

// 名前のシートには、近く(10km まで)で地図に出せない名前の文も出す(町と城で名前を1つにした福山など、赤い札が近くに無いか、旅人で隠れることがある)
export const nearNameNotes = (name, places, notes, shown) => nearbyNotes(name,
  places.filter(p => notes[p.name] && shown[p.name]).map(p => ({ p: { name: p.name, coord: [p.lon, p.lat] } })), places, notes, shown, 10);

// 地図の名前を押す: 指(地図の位置 left/top も)が slop px より動いていたら、地図を動かしたとみなす
export const isTap = (down, up, slop = 10) =>
  Math.hypot(up.x - down.x, up.y - down.y) <= slop && Math.hypot(up.left - down.left, up.top - down.top) <= slop;
// 画面の四角(getBoundingClientRect の形)が slack px より深く重なるか
export const overlaps = (a, b, slack = 0) =>
  a.left < b.right - slack && b.left < a.right - slack && a.top < b.bottom - slack && b.top < a.bottom - slack;
// 同じ町の名前か(赤い札は「塩釜」、地図の名前は「塩竈」)
export const samePlace = (a, b) => a.replace(/竈/g, '釜') === b.replace(/竈/g, '釜');
// 出典の URL を、リンクに出すサイト名にする。sites はホスト名(www. は省く)→ 名前。同じ名前が続くときは番号を付ける
export function sourceLabels(urls, sites = {}) {
  const names = urls.map(u => {
    const real = u.replace(/^https?:\/\/web\.archive\.org\/web\/[^/]+\//, ''); // 保存版は、元のサイトの名前
    if (!/^https?:\/\//.test(real)) return u;
    const host = new URL(real).hostname.replace(/^www\./, '');
    return sites[host] || host;
  });
  return names.map((n, i) => names.indexOf(n) === names.lastIndexOf(n) ? n : `${n}(${names.slice(0, i + 1).filter(x => x === n).length})`);
}
// rects: [{ hit, text }](どちらも left/top/width/height)。押した点を押せる範囲 hit に含む名前のうち、字 text にいちばん近いもの
export function nearestName({ x, y }, rects) {
  const gap = r => Math.hypot(Math.max(r.left - x, 0, x - r.left - r.width), Math.max(r.top - y, 0, y - r.top - r.height));
  const mid = r => Math.hypot(r.left + r.width / 2 - x, r.top + r.height / 2 - y);
  return rects.filter(r => !gap(r.hit))
    .sort((a, b) => gap(a.text) - gap(b.text) || mid(a.text) - mid(b.text))[0] || null;
}

// 名産・エピソードの下書き(data/chapter1/stories/batchNN.json)をカードの形にする。
// item.index は candidates の何番目か(1から)。地名が合えば、その候補地の visit(何回目に通ったか)を付ける。中身(body)の無い話は出さない。
// then / now は、札を押したときのシートの「忠敬の時代(江戸後期)」と「現在」の面
export const STORY_KINDS = [['specialty', '名産'], ['episode', 'エピソード'], ['then', '忠敬の時代'], ['now', '現在']];
export function storiesFromBatch(batch, candidates) {
  const out = [];
  for (const it of batch.items) {
    const c = candidates[it.index - 1];
    const visit = c && c.name === it.place ? c.visit : undefined;
    for (const [key, kind] of STORY_KINDS) {
      const x = it[key];
      if (!x?.body) continue;
      out.push({ place: it.place, visit, kind, title: x.title || '', sub: x.sub || '', body: x.body, sources: x.sources || [] });
    }
  }
  return out;
}

// 札を押したときのシートの中身。then / now が無ければ null(画面は「準備中」)。名産・エピソードは何回目に通ったときの分もすべて
export function placeSheet(stories, name) {
  const mine = stories.filter(x => x.place === name);
  return {
    then: mine.find(x => x.kind === '忠敬の時代') || null,
    now: mine.find(x => x.kind === '現在') || null,
    others: mine.filter(x => x.kind === '名産' || x.kind === 'エピソード'),
  };
}

// ---- 地図の選び方 ----
export const inBounds = (meta, [lon, lat]) => {
  const b = meta?.bounds;
  return !!b && lon >= b.west && lon <= b.east && lat >= b.south && lat <= b.north;
};
// metas: { small: [図…], mid: [図…], large: [図…] }(絵のある図だけ)。
// 今いる所が入っている、いちばん細かい図 { level, meta }。どれにも入らなければ小図
export function bestMap(metas, ll) {
  for (const level of ['large', 'mid', 'small']) {
    const meta = metas[level]?.find(m => inBounds(m, ll));
    if (meta) return { level, meta };
  }
  return { level: 'small', meta: metas.small?.[0] };
}
// 図の段を自分で選んだとき: その段で今いる所が入る図、無ければ中心がいちばん近い図
export function mapIn(metas, level, [lon, lat]) {
  const list = metas[level] || [];
  const d = m => { const b = m.bounds; return ((b.west + b.east) / 2 - lon) ** 2 + ((b.south + b.north) / 2 - lat) ** 2; };
  return list.find(m => inBounds(m, [lon, lat])) || [...list].sort((a, b) => d(a) - d(b))[0];
}

// 同じ段の図(同じ縮尺)を、緯度経度どおりに並べて1枚の地図にする。返す width/height/bounds は toPx にそのまま使える。
// tiles は各図の置き場所(この1枚の地図の px)。図の無い所は空いたまま(和紙の地)
const mercY = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
export function mosaic(frames) {
  const f = frames[0].bounds, kx = frames[0].width / (f.east - f.west), ky = frames[0].height / (mercY(f.north) - mercY(f.south));
  const bounds = {
    west: Math.min(...frames.map(m => m.bounds.west)), east: Math.max(...frames.map(m => m.bounds.east)),
    south: Math.min(...frames.map(m => m.bounds.south)), north: Math.max(...frames.map(m => m.bounds.north)),
  };
  return {
    bounds, width: (bounds.east - bounds.west) * kx, height: (mercY(bounds.north) - mercY(bounds.south)) * ky,
    tiles: frames.map(meta => ({
      meta,
      left: (meta.bounds.west - bounds.west) * kx, top: (mercY(bounds.north) - mercY(meta.bounds.north)) * ky,
      width: (meta.bounds.east - meta.bounds.west) * kx, height: (mercY(meta.bounds.north) - mercY(meta.bounds.south)) * ky,
    })),
  };
}

// ---- 倍速 ----
// speedLog: [{from: "YYYY-MM-DD", mult}] の古い順。その日の倍率は from <= 日 の最後の記録
export function multFor(date, speedLog = []) {
  let m = 1;
  for (const e of speedLog) if (e.from <= date) m = e.mult;
  return m;
}
// 今日から倍率を変える。同じ日に何度変えても記録は1つ
export function setSpeed(speedLog = [], today, mult) {
  const log = speedLog.filter(e => e.from < today);
  if (multFor(today, log) !== mult) log.push({ from: today, mult });
  return log;
}

// ---- 歩数 → 距離 ----
export const stepsToKm = (steps, strideCm, mult = 1) => steps * strideCm / 100000 * mult;
export function dayKm(state, date) {
  const d = state.days[date];
  return d ? stepsToKm(d.steps, state.settings.strideCm, multFor(date, state.settings.speedLog)) : 0;
}
// 旅の始まりから date の日の終わりまで(date を含む)の距離
export function kmThrough(state, date) {
  let km = 0;
  for (const k of Object.keys(state.days)) if (k >= state.settings.startDate && k <= date) km += dayKm(state, k);
  return km;
}

// ---- まだ取り込んでいない日 ----
// その日が終わってから SETTLE_H 時間たって取った値を「確定」とみなす(時計の同期が遅れて夜中の分があとで足されるため)
export const SETTLE_H = 12;
export function isSettled(date, day) {
  if (!day || !day.fetchedAt) return false;
  return day.fetchedAt >= parseDay(addDays(date, 1)).getTime() + SETTLE_H * 3600000;
}
export function missingDays(startDate, today, days) {
  return dayRange(startDate, today).filter(k => !isSettled(k, days[k]));
}
// 取り込む日を、続いている日ごとに・最大 maxDays 日ずつの範囲 {start, end(含まない)} にまとめる
export function fetchRanges(keys, maxDays = 90) {
  const out = [];
  for (const k of [...keys].sort()) {
    const last = out[out.length - 1];
    if (last && last.end === k && daysBetween(last.start, k) < maxDays) last.end = addDays(k, 1);
    else out.push({ start: k, end: addDays(k, 1) });
  }
  return out;
}

// ---- 章 ----
// いま歩いている章。chapters は chapters.json の並び(順に歩く)。km は旅の始まりからの距離。
// 章の歩く長さ = distance_km(船の区間を含む道の長さ)- boat_km(船で渡った区間。無ければ 0)。
// 最後の章の終わりを越えたら、最後の章のまま。start はその章の始まりまでの距離
export function chapterAt(chapters, km) {
  let start = 0;
  for (let i = 0; i < chapters.length; i++) {
    const len = chapters[i].distance_km - (chapters[i].boat_km || 0);
    if (i === chapters.length - 1 || km < start + len) return { index: i, start };
    start += len;
  }
}

// ---- 期間のまとめ ----
// offset: この章の始まりまでの距離(前の章の歩く長さの合計)。章をまたぐ期間は、この章で通った所だけ出す
export function periodSummary(state, route, from, to, offset = 0) {
  const before = kmThrough(state, addDays(from, -1)), after = kmThrough(state, to);
  const wt = route.walkTotal ?? route.total; // 歩いた距離 → 道の上の位置(船の区間は歩かずに越える)
  const a = walkToPos(route, Math.max(0, Math.min(before - offset, wt))), b = walkToPos(route, Math.max(0, Math.min(after - offset, wt)));
  const keys = dayRange(from, to);
  return {
    from, to,
    km: after - before,
    steps: keys.reduce((s, k) => s + (state.days[k]?.steps || 0), 0),
    passed: route.places.filter(p => p.at > a && p.at <= b),
    ferries: (route.boats || []).filter(x => x.toAt > a && x.toAt <= b), // この期間に船で渡った区間
    speedDays: keys.filter(k => state.days[k] && multFor(k, state.settings.speedLog) > 1)
      .map(k => ({ date: k, mult: multFor(k, state.settings.speedLog) })),
  };
}

// カードを出す候補地: いちばん最近通った所。それが船の出口なら、入口の候補地も一緒に(歩数を使わず渡るので、入口に着いた瞬間に出口まで進み、入口のカードが見えなくなるため)。
// candidates は km(縮めたあと)の順。返すのは古い順の配列(0〜2か所)
export function cardPlaces(route, candidates, pos) {
  const last = candidates.filter(c => c.km <= pos + 1e-9).at(-1);
  if (!last) return [];
  const tol = 0.5 * route.scale; // candidates.json の km は小数1桁なので、船の区間の端とは少しずれる
  const ferry = (route.boats || []).find(b => Math.abs(b.toAt - last.km) < tol);
  const entry = ferry && candidates.filter(c => c.km <= ferry.fromAt + tol && c !== last).at(-1);
  return entry && Math.abs(entry.km - ferry.fromAt) < tol ? [entry, last] : [last];
}

// 今いる所: 最後に通った地点と、次の宿泊地(宿泊地・終点)。walked はこの章で歩いた距離(船の区間は数えない)。
// pos は道の上の位置、toNext は次の宿場までの歩く距離、remaining は章の残り(歩く距離)、ferry は着いた所が船の出口のとき、その区間
export function whereAmI(route, walked) {
  const wt = route.walkTotal ?? route.total, w = Math.min(Math.max(walked, 0), wt), pos = walkToPos(route, w);
  const passed = route.places.filter(p => p.at <= pos);
  const next = route.places.find(p => p.at > pos && (p.kind === '宿泊地' || p.kind === '終点'));
  const last = passed[passed.length - 1] || null;
  const ferry = last && (route.boats || []).find(b => Math.abs(b.toAt - last.at) < 1e-6) || null;
  return { pos, walked: w, done: walked >= wt, last, next, toNext: next ? walkBetween(route, pos, next.at) : 0, remaining: wt - w, ferry };
}

// ---- 旅日記 ----
// その日の道のり。a, b はこの章で歩いた距離(その日の始まりと終わり。章をまたいだ日は a が負)。
// from は朝いた所、to は夕方いた所(どちらも最後に通った地点)、passed はその日に通った地点、stay はその日に着いた最後の宿場、
// next は夕方いた所の次の地点、toNext はそこまでの歩く距離
export function dayTrip(route, a, b) {
  const wt = route.walkTotal ?? route.total, clamp = x => Math.min(Math.max(x, 0), wt);
  const pa = walkToPos(route, clamp(a)), pb = walkToPos(route, clamp(b)), eps = 1e-9;
  const at = p => route.places.filter(x => x.at <= p + eps).at(-1) || route.places[0];
  const passed = route.places.filter(p => p.at > pa + eps && p.at <= pb + eps), next = route.places.find(p => p.at > pb + eps) || null;
  return {
    next, toNext: next ? walkBetween(route, pb, next.at) : 0,
    from: a < 0 ? route.places[0] : at(pa), to: at(pb), passed, km: Math.max(0, b - a), newChapter: a < 0 && b >= 0,
    stay: [...passed].reverse().find(p => p.kind === '宿泊地' || p.kind === '終点') || null,
    ferries: (route.boats || []).filter(x => x.toAt > pa + eps && x.toAt <= pb + eps),
  };
}

// 日記の見出し: 「大沢より古河へ」。地点を通らなかった日は「古河より栗橋へ向かう」、歩かなかった日は「古河にとどまる」
export function tripTitle(trip) {
  if (trip.km < 0.05) return `${trip.to.name}にとどまる`;
  if (trip.from === trip.to) return trip.next ? `${trip.to.name}より${trip.next.name}へ向かう` : `${trip.to.name}のあたりを歩く`;
  return `${trip.from.name}より${trip.ferries.length ? '船で' : ''}${trip.to.name}へ`;
}

// 忠敬の一行: その日に着いた宿場(無ければその日に通った最後の地点)を、忠敬がいつ・どうしたか。日付が推定の所は「ごろ」。
// どこも通らなかった日は、この先の地点(ahead: true。毎日同じ一行が続かないように)
export function tadatakaLine(trip) {
  const ahead = !trip.stay && !trip.passed?.length && !!trip.next;
  const p = trip.stay || trip.passed?.at(-1) || (ahead ? trip.next : trip.to);
  if (!p) return null;
  const approx = p.date_certainty && p.date_certainty !== '日記どおり';
  const verb = { 宿泊地: 'に泊まる', 終点: 'に帰り着く', 出発: 'を発つ' }[p.kind] || 'を通る';
  return { when: p.wareki ? `${p.wareki}${approx ? 'ごろ' : ''}` : '', text: `忠敬、${p.old_name || p.name}${verb}`, note: p.note || '', place: p, ahead };
}

// 漢数字(縦書き用)。7820 → 七千八百二十、12345 → 一万二千三百四十五
export function kanjiNum(n) {
  n = Math.round(n);
  if (n === 0) return '〇';
  const d = '〇一二三四五六七八九';
  const small = x => {
    let s = '';
    for (const [u, c] of [[1000, '千'], [100, '百'], [10, '十']]) { const q = Math.floor(x / u); x %= u; if (q) s += (q === 1 ? '' : d[q]) + c; }
    return s + (x ? d[x] : '');
  };
  const oku = Math.floor(n / 1e8), man = Math.floor(n / 1e4) % 1e4, rest = n % 1e4;
  return (oku ? small(oku) + '億' : '') + (man ? small(man) + '万' : '') + (rest ? small(rest) : '');
}
export const kanjiDigits = str => String(str).replace(/\d+/g, m => kanjiNum(Number(m)));

// 日付を和暦の漢数字で(令和八年十二月十三日)。令和より前は西暦
export function warekiOf(key) {
  const [y, m, d] = key.split('-').map(Number);
  const year = key >= '2019-05-01' ? `令和${y === 2019 ? '元' : kanjiNum(y - 2018)}` : kanjiNum(y);
  return `${year}年${kanjiNum(m)}月${kanjiNum(d)}日`;
}
export const weekdayOf = key => '日月火水木金土'[parseDay(key).getDay()];

// 距離を昔の道のりで(一里 = 約3.93km、一町 = 約109m)。「一里半ほど」「十町ほど」
export const RI_KM = 3.9273;
export function riText(km) {
  if (km < 0.05) return '';
  if (km < RI_KM * 0.75) return `${kanjiNum(Math.max(5, Math.round(km / (RI_KM / 36) / 5) * 5))}町ほど`;
  const half = Math.round(km / RI_KM * 2) / 2;
  return `${kanjiNum(Math.floor(half))}里${half % 1 ? '半' : ''}ほど`;
}

// 巻物に出す日: 旅の始まり〜今日で歩いた日か日記を書いた日(日記だけの日は始まりの前でも出す)。古い順
export function diaryDays(state, today) {
  const keys = new Set(Object.keys(state.diary || {}).filter(k => k <= today && state.diary[k]?.text));
  for (const k of Object.keys(state.days)) if (k >= state.settings.startDate && k <= today && state.days[k].steps > 0) keys.add(k);
  return [...keys].sort();
}

// ---- 書き出し・読み込み ----
export const SOURCES = ['all-sources', 'google-wearables', 'google-sources'];
export const DIARY_MAX = 4000; // 1日の日記の字数の上限
export const DEFAULT_SETTINGS = { strideCm: 70, startDate: null, speedLog: [], sourceFamily: 'all-sources' };
export function exportJson(state) {
  return JSON.stringify({ app: 'ino-walk', version: 1, exportedAt: new Date().toISOString(), ...state }, null, 1);
}
// 形を確かめてから state にする。おかしければ例外(今の記録は消さない)
export function importJson(text) {
  const o = JSON.parse(text);
  if (o.app !== 'ino-walk' || o.version !== 1) throw new Error('伊能歩紀の書き出しファイルではありません');
  const s = o.settings || {};
  if (!(s.strideCm > 0 && s.strideCm < 300)) throw new Error('歩幅の値がおかしい');
  if (!/^\d{4}-\d\d-\d\d$/.test(s.startDate)) throw new Error('旅の始まりの日がおかしい');
  if (!Array.isArray(s.speedLog) || !s.speedLog.every(e => /^\d{4}-\d\d-\d\d$/.test(e.from) && e.mult > 0)) throw new Error('倍速の記録がおかしい');
  if (s.sourceFamily !== undefined && !SOURCES.includes(s.sourceFamily)) throw new Error('歩数の出どころの値がおかしい');
  const days = {};
  for (const [k, d] of Object.entries(o.days || {})) {
    if (!/^\d{4}-\d\d-\d\d$/.test(k) || !Number.isFinite(d.steps) || d.steps < 0) throw new Error(`${k} の歩数がおかしい`);
    days[k] = { steps: d.steps, fetchedAt: Number(d.fetchedAt) || 0, src: String(d.src || '') };
  }
  const diary = {}; // 旅日記(無い古いファイルは空)
  for (const [k, d] of Object.entries(o.diary || {})) {
    if (!/^\d{4}-\d\d-\d\d$/.test(k) || typeof d?.text !== 'string') throw new Error(`${k} の日記がおかしい`);
    if (d.text.trim()) diary[k] = { text: d.text.slice(0, DIARY_MAX), at: Number(d.at) || 0 };
  }
  return { settings: { strideCm: s.strideCm, startDate: s.startDate, speedLog: s.speedLog.map(e => ({ from: e.from, mult: e.mult })), sourceFamily: s.sourceFamily || 'all-sources' }, days, diary };
}
