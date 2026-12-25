// 画面。計算は lib.js、保存は store.js、歩数は health.js。
import * as L from './lib.js';
import * as store from './store.js';
import * as health from './health.js';

const $ = id => document.getElementById(id);
const DEV = new URLSearchParams(location.search).has('dev');
const fmtKm = km => `${km < 10 ? km.toFixed(1) : Math.round(km).toLocaleString()} km`;
const fmtDay = k => { const d = L.parseDay(k); return `${d.getMonth() + 1}/${d.getDate()}`; };
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);

let state, chapters, chapter, chapterIdx = -1, chapterStart = 0, route, stories, candidates, mapName = 'small', autoMap = true, period = 'week';
let diaryDate = null; // 旅日記の欄で開いている日(null なら今日)
const metas = {};
const routes = {}; // 章ごとの道(旅日記で前の章の日を見るときにも使う)
const getRoute = i => routes[i] ||= fetch(chapters[i].route).then(r => r.json()).then(g => L.buildRoute(g, chapters[i].distance_km));

// ---- 歩数の取り込み ----
async function importMissing(fetcher, src) {
  const today = L.dayKey();
  const keys = L.missingDays(state.settings.startDate, today, state.days);
  if (!keys.length) return say('取り込む日はありません');
  say(`${keys.length} 日分を取り込んでいます…`);
  const steps = await fetcher(keys);
  const now = Date.now();
  for (const k of keys) state.days[k] = { steps: steps[k] || 0, fetchedAt: now, src };
  await store.save(state);
  say(`${keys.length} 日分を取り込みました(${new Date(now).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })})`);
  render();
}
const googleFetcher = keys => health.fetchSteps(keys, state.settings.sourceFamily);

// 開発用: 日付から決まる仮の歩数(何度やっても同じ値)
const devFetcher = async keys => Object.fromEntries(keys.map(k => {
  const h = [...k].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 9973, 7);
  return [k, k === L.dayKey() ? 4820 : 3000 + (h * 37) % 11000];
}));

async function importFromGoogle(auto) {
  const btn = $('importBtn');
  btn.disabled = true;
  try {
    await health.initAuth();
    if (!auto) say('Google にログインしています…');
    await health.login();
    await importMissing(googleFetcher, 'google');
  } catch (e) {
    say(auto ? '「歩数を取り込む」を押してください' : e.message);
  } finally { btn.disabled = false; }
}
const say = msg => { $('syncMsg').textContent = msg; };
const whereNow = () => L.whereAmI(route, L.kmThrough(state, L.dayKey()) - chapterStart); // いまの章の中での位置

// ---- 表示 ----
function render() {
  const today = L.dayKey(), s = state.settings;
  const total = L.kmThrough(state, today), at = L.chapterAt(chapters, total);
  if (at.index !== chapterIdx) { loadChapter(at.index).then(render).catch(e => say(`章を開けませんでした: ${e.message}`)); return; } // 次の章に進んだ(または最初)
  chapterStart = at.start;
  const w = whereNow();

  const t = state.days[today];
  $('todaySteps').textContent = t ? t.steps.toLocaleString() : '—';
  $('todayNote').textContent = t ? `今日(${new Date(t.fetchedAt).toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })}まで)` : '今日';
  $('placeName').textContent = w.last ? w.last.name : route.places[0].name;
  $('chapterTitle').textContent = w.ferry ? `${chapter.title} ・ ${w.ferry.from || '船の出発地'}から船で渡った` : chapter.title; // 船の出口に着いたとき

  // 倍速
  const mult = L.multFor(today, s.speedLog);
  document.querySelectorAll('#speedBtns button').forEach(b => b.setAttribute('aria-pressed', Number(b.dataset.mult) === mult));
  $('speedNote').textContent = mult === 1 ? '歩いたぶんだけ進みます' : `今日は歩いた ${mult} 倍進みます`;

  // 今週
  const ws = L.weekStart(today), week = L.dayRange(ws, L.addDays(ws, 6));
  const kms = week.map(k => L.dayKm(state, k)), max = Math.max(5, ...kms);
  $('weekTotal').textContent = fmtKm(kms.reduce((a, b) => a + b, 0));
  $('weekBars').innerHTML = week.map((k, i) => {
    const m = state.days[k] ? L.multFor(k, s.speedLog) : 1;
    return `<div class="bar${k === today ? ' today' : ''}" title="${fmtDay(k)} ${fmtKm(kms[i])}">
      <span class="x">${m > 1 ? `${m}×` : ''}</span>
      <div class="t"><div class="f" style="height:${kms[i] / max * 100}%"></div></div>
      <span>${'月火水木金土日'[i]}</span></div>`;
  }).join('');

  // 章
  const pct = Math.min(100, w.walked / route.walkTotal * 100);
  $('chapterName').textContent = chapter.title;
  $('chapterPct').textContent = `${Math.floor(pct)}%`;
  $('chapterFill').style.width = `${pct}%`;
  $('chapterBar').setAttribute('aria-valuenow', Math.floor(pct));
  $('chapterDone').textContent = `${fmtKm(w.walked)} 歩いた`;
  $('chapterTotal').textContent = `全 ${fmtKm(route.walkTotal)}${route.boatKm ? `(船 ${fmtKm(route.boatKm)} は歩かず渡る)` : ''}`;

  // 次の宿場
  if (w.next) {
    $('nextName').textContent = w.next.name;
    $('nextDist').textContent = `あと ${fmtKm(w.toNext)}`;
    const steps = Math.ceil(w.toNext * 100000 / s.strideCm / mult);
    $('nextSub').textContent = `約 ${steps.toLocaleString()} 歩${mult > 1 ? `(${mult}倍速)` : ''}・${w.next.kind}`;
  } else {
    $('nextName').textContent = '';
    $('nextDist').textContent = w.done ? '章を歩き終えました' : '';
    $('nextSub').textContent = w.done ? '次の章は準備中です' : '';
  }

  renderStories(w);
  renderDiary();
  renderPeriod();
  renderMap(w);

  $('stride').value = s.strideCm;
  $('startDate').value = s.startDate;
  $('source').value = s.sourceFamily;
}

// いちばん最近通った候補地(candidates.json)のカード。名産・話がまだ無い所は地名だけ
function renderStories(w) {
  const places = L.cardPlaces(route, candidates, w.pos); // 船の出口に着いたら、入口のカードも残す
  if (!places.length) { $('stories').innerHTML = '<div class="story empty">最初の町に着くと、ここにカードが出ます</div>'; return; }
  $('stories').innerHTML = places.map(place => {
    const list = stories.filter(x => x.place === place.name && (x.visit == null || x.visit === place.visit) && (x.kind === '名産' || x.kind === 'エピソード'));
    return list.length
      ? list.map(x => `<button type="button" class="story" data-i="${stories.indexOf(x)}">
        <span class="k">${esc(place.name)}の${esc(x.kind)}</span><h3>${esc(x.title)}</h3><p>${esc(x.sub || '')}</p></button>`).join('')
      : `<div class="story"><span class="k">${place.visit > 1 ? 'ふたたび' : ''}着いた所</span><h3>${esc(place.name)}</h3><p>名産とエピソードは準備中です</p></div>`;
  }).join('');
}

function renderPeriod() {
  const today = L.dayKey();
  let from = L.weekStart(today), to = today;
  if (period === 'month') from = today.slice(0, 8) + '01';
  if (period === 'custom') { from = $('pFrom').value || from; to = $('pTo').value || to; }
  if (from > to) [from, to] = [to, from];
  const r = L.periodSummary(state, route, from, to, chapterStart);
  $('periodOut').innerHTML = `
    <p class="meta">${fmtDay(from)} 〜 ${fmtDay(to)}</p>
    <p><span class="big">${fmtKm(r.km)}</span>  ${r.steps.toLocaleString()} 歩</p>
    ${r.passed.length ? `<p>通った所:</p><ol>${r.passed.map(p => `<li>${esc(p.name)}${p.kind === '宿泊地' ? '(宿)' : ''}</li>`).join('')}</ol>` : '<p class="meta">通った地名はありません</p>'}
    ${r.speedDays.length ? `<p class="meta">倍速を使った日: ${r.speedDays.map(d => `${fmtDay(d.date)}(${d.mult}×)`).join('、')}</p>` : ''}`;
}

// ---- 旅日記 ----
// その日の道のり(その日の始まりと終わりの距離から。章をまたいだ日は、終わりの章の出発から)
async function tripOn(date) {
  const before = L.kmThrough(state, L.addDays(date, -1)), after = L.kmThrough(state, date), at = L.chapterAt(chapters, after);
  const r = await getRoute(at.index);
  return { ...L.dayTrip(r, before - at.start, after - at.start), chapter: chapters[at.index], chapterIndex: at.index };
}
const fmtLong = k => { const d = L.parseDay(k); return `${d.getMonth() + 1}月${d.getDate()}日(${L.weekdayOf(k)})`; };
const sentence = s => s ? `${s.replace(/[。.\s]+$/, '')}。` : '';
// 忠敬の一行(横書き)。旅の始まりの前の日は出さない
function tadaText(t, date) {
  const line = L.tadatakaLine(t);
  if (!line || date < state.settings.startDate) return '';
  return `${line.ahead ? `${t.next.name}まで あと ${fmtKm(t.toNext)}。` : ''}${line.when ? `${line.when}、` : ''}${sentence(line.text)}${sentence(line.note)}`;
}
function titleOf(t, date) {
  if (date < state.settings.startDate) return '旅立ちの前';
  if (!state.days[date]) return `${t.to.name}にて`; // まだ歩数を取り込んでいない日
  return L.tripTitle(t);
}

let diaryTok = 0;
async function renderDiary() {
  const today = L.dayKey(), d = diaryDate || today, tok = ++diaryTok;
  $('diaryDate').textContent = `${fmtLong(d)}${d === today ? '・今日' : ''}`;
  $('diaryPrev').disabled = d <= state.settings.startDate;
  $('diaryNext').disabled = d >= today;
  const ta = $('diaryText');
  if (ta.dataset.day !== d) { ta.value = state.diary[d]?.text || ''; ta.dataset.day = d; $('diaryMsg').textContent = '日記はこの端末の中だけにしまいます'; }
  const t = await tripOn(d);
  if (tok !== diaryTok) return; // 待つ間に別の日に移った
  const day = state.days[d], ri = L.riText(t.km);
  $('tripTitle').textContent = titleOf(t, d);
  $('tripMeta').textContent = day ? (day.steps ? `${day.steps.toLocaleString()} 歩・${fmtKm(t.km)}${ri ? `(${ri})` : ''}` : '歩かなかった日')
    : d < state.settings.startDate ? '' : 'まだ歩数を取り込んでいない日';
  $('tripTada').textContent = tadaText(t, d);
}

// 書くたびにしまう(少し待ってまとめて)。日記は state.diary に、歩数の記録と一緒に端末の中だけに置く
let saveTimer, dirty = false;
function onDiaryInput() {
  dirty = true;
  const ta = $('diaryText'), d = ta.dataset.day;
  if (ta.value.trim()) state.diary[d] = { text: ta.value, at: Date.now() }; else delete state.diary[d];
  $('diaryMsg').textContent = '書いています…';
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveDiary, 600);
}
async function saveDiary() {
  clearTimeout(saveTimer);
  if (!dirty) return;
  dirty = false;
  try {
    await store.save(state);
    $('diaryMsg').textContent = `しまいました(${new Date().toLocaleTimeString('ja-JP', { hour: '2-digit', minute: '2-digit' })})。この端末の中だけにあります`;
  } catch (e) { $('diaryMsg').textContent = `しまえませんでした: ${e.message}`; }
}
function moveDiary(n) {
  const today = L.dayKey(), next = L.addDays(diaryDate || today, n);
  if (next > today) return;
  saveDiary();
  diaryDate = next === today ? null : next;
  renderDiary();
}

// 巻物: 縦書きで、右の古い日から左の新しい日へ。開いたときは、いちばん新しい日(左の端)を見せる
async function openScroll() {
  const today = L.dayKey(), keys = L.diaryDays(state, today), parts = ['<div class="daisen">伊能歩紀 旅日記</div>'];
  let lastCh = -1;
  for (const k of keys) {
    const t = await tripOn(k), before = k < state.settings.startDate, text = state.diary[k]?.text || '', steps = state.days[k]?.steps || 0;
    if (!before && t.chapterIndex !== lastCh) { parts.push(`<div class="chap">${esc(t.chapter.title)}</div>`); lastCh = t.chapterIndex; }
    const line = before ? null : L.tadatakaLine(t), ri = L.riText(t.km);
    parts.push(`<article class="dan" tabindex="0" data-day="${k}" aria-label="${fmtLong(k)}の日記">
      <p class="d">${L.warekiOf(k)}・${L.weekdayOf(k)}</p>
      <p class="t">${esc(titleOf(t, k))}</p>
      ${before ? '' : `<p class="w">${steps ? `${L.kanjiNum(steps)}歩` : '歩かず'}${ri ? `、${ri}` : ''}</p>`}
      ${line ? `<p class="tj">${line.ahead ? 'この先 ' : ''}${esc(L.kanjiDigits(line.when))} ${esc(line.text)}${line.note ? ` ${esc(L.kanjiDigits(line.note))}` : ''}</p>` : ''}
      <p class="me${text ? '' : ' none'}">${text ? esc(text) : '(記さず)'}</p>
      ${t.stay && steps ? `<span class="seal" aria-hidden="true">${esc(t.stay.name)}</span>` : ''}
    </article>`);
  }
  if (!keys.length) parts.push('<p class="empty">まだ旅日記はありません。歩いた日と書いた日が、ここに並びます。</p>');
  const em = $('emaki');
  em.innerHTML = parts.join('');
  $('scrollDlg').showModal();
  em.scrollLeft = -em.scrollWidth; // 縦書きの巻物は右が始まり。左の端(いちばん新しい日)へ
}

// ---- 地図(絵の上に、緯度経度から道・人形・札を重ねる。座標の式は maps/*.json) ----
const merc = lat => Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
function toPx(m, [lon, lat]) {
  const b = m.bounds;
  return [(lon - b.west) / (b.east - b.west) * m.width, (merc(b.north) - merc(lat)) / (merc(b.north) - merc(b.south)) * m.height];
}

// 今いる所の図・中心に出す。図を選ぶたびと、歩数を取り込むたびに呼ぶ
const ZOOM = { small: 3, mid: 1.6, large: 1 }; // 小図は日本全体なので、拡大して今いる所のまわりを出す
async function renderMap(w) {
  const pos = w.pos, here = L.pointAt(route, pos);
  let m;
  if (autoMap) ({ level: mapName, meta: m } = L.bestMap(metas, here));
  else m = L.mapIn(metas, mapName, here);
  document.querySelectorAll('.tabs .chip').forEach(x => x.setAttribute('aria-pressed', x.dataset.map === mapName));
  const name = mapName;
  const box = $('map'), inner = $('mapInner');
  const frame = m; // 今いる所の図(大きさの基準と、外にいるときの真ん中)
  m = L.mosaic(metas[name]); // 同じ段の絵のある図を全部並べた1枚。道・札・人形はこの上に描く
  const frameW = box.clientWidth * ZOOM[name], frameH = frameW * frame.height / frame.width; // 図1枚の画面での大きさ
  inner.style.width = `${frameW * m.width / frame.width}px`;
  inner.style.aspectRatio = `${m.width} / ${m.height}`; // 絵が読みこまれる前から高さを決め、真ん中に動かせるようにする
  box.classList.toggle('large', name === 'large'); // 大図の枠の高さは style.css の .map.large
  box.style.height = name === 'large' ? '' : `${Math.min(frameH, box.clientWidth * 0.95)}px`;
  if (inner.dataset.level !== name) placeTiles(m, name, frameW, frameH);
  const svg = $('mapSvg');
  svg.setAttribute('viewBox', `0 0 ${m.width} ${m.height}`);
  const u = m.width / (inner.clientWidth || 400); // 画面の 1px にあたる絵の px
  const pts = line => line.map(c => toPx(m, c).map(v => v.toFixed(1)).join(',')).join(' ');
  // 札は出発・終点・宿泊地(泊数の多い順)。画面で重なる札は出さない(拡大した図でだけ出る)
  const [fx, fy] = toPx(m, here), inside = L.inBounds(m, here); // 絵のある図の枠でなく、並べた1枚の地図の中なら人形を出す(枠の間は下に敷いた中図・小図の上に出る)
  // 人形と今いる所の地名はいちばん先に場所を取り、札がかぶらないようにする
  const placeName = w.last ? w.last.name : route.places[0].name;
  // 大図の札は、どの画面の幅でも同じになるように幅 390 の座標で選ぶ(名前の置き場所がその札をよけている)
  const tu = name === 'large' ? m.tiles[0].width / 390 : u;
  const tagged = L.routeTags(route.places, c => toPx(m, c).map(v => v / tu), L.hereSlots(fx / tu, fy / tu, placeName))
    .map(t => ({ p: t.p, x: t.sx * tu, y: t.sy * tu }))
    .filter(t => t.x >= 0 && t.y >= 0 && t.x <= m.width && t.y <= m.height);
  svg.innerHTML = `
    <polyline points="${pts(route.line)}" fill="none" stroke="#fbf4e2" stroke-width="${4 * u}" stroke-linejoin="round" opacity=".8"/>
    <polyline points="${pts(route.line)}" fill="none" stroke="#8f2a1a" stroke-width="${1.6 * u}" stroke-dasharray="${5 * u} ${4 * u}" stroke-linejoin="round" opacity=".7"/>
    <polyline points="${pts(L.lineUpTo(route, pos))}" fill="none" stroke="#c8402a" stroke-width="${3.2 * u}" stroke-linejoin="round" stroke-linecap="round"/>
    ${route.boats.map(b => `<polyline points="${pts(L.lineBetween(route, b.fromAt, b.toAt))}" fill="none" stroke="#2f6f9a" stroke-width="${3 * u}" stroke-dasharray="${2 * u} ${5 * u}" stroke-linecap="round"/>`).join('')}
    ${tagged.map(({ x, y }) => { return `<circle cx="${x}" cy="${y}" r="${3.5 * u}" fill="#c8402a" stroke="#2b2118" stroke-width="${u}"/>`; }).join('')}
    ${inside ? `<g transform="translate(${fx} ${fy}) scale(${1.5 * u})"><g class="walker">${FIGURE}</g></g>` : ''}`;
  inner.querySelectorAll('.tag, .here, .ship, .name, .mark').forEach(e => e.remove());
  if (name === 'large') placeNames(m); // 大図の絵に名前の字は無い。ここで重ねる
  for (const { p, x, y } of tagged) {
    const el = document.createElement('button');
    el.type = 'button';
    el.className = 'tag';
    el.textContent = p.name;
    el.setAttribute('aria-label', `${p.name}の昔と今`);
    el.style.left = `${x / m.width * 100}%`;
    el.style.top = `${y / m.height * 100}%`;
    el.onclick = () => openPlace(p, tagged);
    inner.appendChild(el);
  }
  // 名前の置き場所は幅 390 の画面で出る札をよけて決めてある。旅人のまわりや別の幅で札の出方が違うときは、名前の方を隠す
  const tagRects = [...inner.querySelectorAll('.tag')].map(e => e.getBoundingClientRect());
  for (const el of inner.querySelectorAll('.name')) {
    const r = el.firstChild.getBoundingClientRect();
    if (tagRects.some(t => L.overlaps(r, t))) el.hidden = true;
  }
  for (const b of route.boats) { // 船の区間の真ん中に「船」(この図に入っているときだけ)
    const [x, y] = toPx(m, L.pointAt(route, (b.fromAt + b.toAt) / 2));
    if (x < 0 || y < 0 || x > m.width || y > m.height) continue;
    const el = document.createElement('div');
    el.className = 'ship';
    el.textContent = `船 ${Math.round(b.len)}km`;
    el.title = '歩数を使わず船で渡る区間';
    const put = f => { const [px, py] = toPx(m, L.pointAt(route, b.fromAt + (b.toAt - b.fromAt) * f));
      el.style.left = `${px / m.width * 100}%`; el.style.top = `${py / m.height * 100}%`; };
    const others = [...inner.querySelectorAll('.ship')].map(e => e.getBoundingClientRect());
    inner.appendChild(el);
    put(.5);
    // ほかの船の札に重なるときは、区間の中で重ならない所へずらす
    for (const f of [1 / 3, 2 / 3, .2, .8, 0, 1]) {
      if (!others.some(o => L.overlaps(el.getBoundingClientRect(), o))) break;
      put(f);
    }
  }
  $('mapNote').hidden = inside;
  $('mapNoteText').textContent = `今いる所(${placeName}あたり)は、この図の外です`;
  if (!inside) { // 近い図を真ん中に
    const b = frame.bounds, [cx, cy] = toPx(m, [(b.west + b.east) / 2, (b.south + b.north) / 2]);
    box.scrollLeft = cx / u - box.clientWidth / 2;
    box.scrollTop = cy / u - box.clientHeight / 2;
    return;
  }
  // 旅人の絵の下に入る名前は、透けて重なるので、旅人がいる間だけ隠す
  const walker = svg.querySelector('.walker').getBoundingClientRect();
  const shown = [...inner.querySelectorAll('.name:not([hidden])')].map(e => ({ e, r: e.firstChild.getBoundingClientRect() }))
    .filter(n => !(n.e.hidden = L.overlaps(n.r, walker, 3))); // 3px は絵のまわりの透明な分
  // 地名の字。同じ名前の赤い札か地図の名前が画面に出ているときは、二重になるので書かない
  const near = r => Math.abs(r.x + r.width / 2 - walker.x - walker.width / 2) < box.clientWidth / 2 - r.width / 2
    && Math.abs(r.y + r.height / 2 - walker.y - walker.height / 2) < box.clientHeight / 2 - r.height / 2;
  const tagEls = [...inner.querySelectorAll('.tag')].map(e => ({ e, r: e.getBoundingClientRect() }));
  const named = [...tagEls, ...shown].some(x => L.samePlace(x.e.textContent, placeName) && near(x.r));
  if (!named) {
    const el = document.createElement('div');
    el.className = 'here';
    el.textContent = placeName; // 旅人の右に、地名だけを筆で縦に書く
    el.setAttribute('aria-label', `いまここ ${placeName}`);
    el.style.left = `${fx / m.width * 100}%`;
    el.style.top = `${(fy - 46 * u) / m.height * 100}%`;
    inner.appendChild(el);
    // 右・左・上・下のうち、赤い札、次に名前への重なりが少ない所へ。それでも下になる札と名前は、旅人がいる間だけ隠す
    const covered = list => { const r = el.getBoundingClientRect(); return list.filter(n => L.overlaps(r, n.r)); };
    let best = '', score = Infinity;
    for (const side of ['', 'left', 'up', 'down']) {
      el.className = `here ${side}`;
      const s = covered(tagEls).length * 100 + covered(shown).length;
      if (s < score) { best = side; score = s; }
    }
    el.className = `here ${best}`;
    for (const t of covered(tagEls)) { t.e.remove(); tagged.splice(tagged.findIndex(x => x.p.name === t.e.textContent), 1); } // 近くの名前は次に近い札に付く
    for (const n of covered(shown)) n.e.hidden = true;
  }
  // 今いる所を真ん中に
  box.scrollLeft = fx / u - box.clientWidth / 2;
  box.scrollTop = fy / u - box.clientHeight / 2;
}

// 大図の名前(城・神社・山・川・町)を地図に重ねる。置き場所は旅ごとに maps/edo_style.py が決めた data/name_places.json。
// 文がある名前は押せる。字は小さいので、押せる範囲は広げる。赤い札(上に重なる)が先に拾う
let names = { list: [], places: {}, kinds: {}, notes: {} };
let down = null; // 指を置いた所と、そのときの地図の位置(動かしたかを見る)
const at = e => ({ x: e.clientX, y: e.clientY, left: $('map').scrollLeft, top: $('map').scrollTop });
// しるしの絵: [幅(幅 390 の画面の px), 足もとの位置(上から %)]。絵は maps/edo_detail.py が描き出す
const MARK = { castle: [16, 70], shrine: [13, 70], dot: [4, 50], fuda: [5.6, 50] };
function placeNames(mo) {
  const inner = $('mapInner'), scale = $('map').clientWidth / 390; // 字の大きさは幅 390 の画面の px で決めてある
  for (const [name, [lon, lat, fs, style, icon, mlon, mlat]] of Object.entries(names.places[chapter.id] || {})) {
    if (icon) { // 片方の旅だけ名前が出る所のしるし(絵には描いていない)
      const [ix, iy] = toPx(mo, [mlon, mlat]), img = document.createElement('img');
      img.className = `mark ${icon}`; img.src = `maps/mark-${icon}.png`; img.alt = '';
      img.style.left = `${ix / mo.width * 100}%`; img.style.top = `${iy / mo.height * 100}%`;
      img.style.width = `${MARK[icon][0] * scale}px`;
      img.style.transform = `translate(-50%, -${MARK[icon][1]}%)`;
      inner.insertBefore(img, $('mapSvg'));
    }
    const [x, y] = toPx(mo, [lon, lat]);
    if (x < 0 || y < 0 || x > mo.width || y > mo.height) continue;
    const note = names.notes[name], kind = names.kinds[name];
    const el = document.createElement(note ? 'button' : 'div');
    el.className = ['name', ['', 'card', 'flat'][style], kind === '川' && 'river'].filter(Boolean).join(' ');
    el.style.left = `${x / mo.width * 100}%`;
    el.style.top = `${y / mo.height * 100}%`;
    el.style.setProperty('--fs', `${fs * scale}px`);
    el.append(Object.assign(document.createElement('span'), { textContent: name }));
    if (note) {
      el.type = 'button';
      el.setAttribute('aria-label', `${name}(${kind})の忠敬の時代`);
      el.note = { ...note, name, kind };
      el.onclick = e => {
        if (e.detail === 0) return openNote(el.note); // キーボードや読み上げから
        if (!down || !L.isTap(down, at(e))) return; // 地図を動かした
        // 押せる範囲が重なる所は、指にいちばん近い字の名前
        const rects = [...inner.querySelectorAll('button.name:not([hidden])')]
          .map(b => ({ note: b.note, hit: b.getBoundingClientRect(), text: b.firstChild.getBoundingClientRect() }));
        openNote(L.nearestName({ x: e.clientX, y: e.clientY }, rects)?.note || el.note);
      };
    }
    inner.insertBefore(el, $('mapSvg')); // 道の線と旅人は名前の上
  }
}
// 名前を押したとき: 赤い札と同じシートに「忠敬の時代」だけを出す
function openNote(n) {
  $('placeKind').textContent = n.kind;
  $('placeName2').textContent = n.name;
  document.querySelectorAll('#placeDlg [data-side]').forEach(b => {
    b.hidden = b.dataset.side !== 'then';
    b.setAttribute('aria-pressed', b.dataset.side === 'then');
    b.onclick = null;
  });
  $('placeSide').replaceChildren(block('', n.body, n.sources.map(s => s.url)));
  $('placeOthers').replaceChildren(...nearBlocks(L.nearNameNotes(n.name, names.list, names.notes, names.places[chapter.id] || {})));
  $('placeDlg').showModal();
}

// 図の四辺のなじませ(rects は上に重なる順。0 番がいちばん上)。下の図に覆われている辺は、重なりの幅ぶん下の図に溶かす。
// どの図も無い辺は、下に敷いた絵へ openPx だけ溶かす。ぴったり接する辺は触らない(make_maps.py が境目の色をそろえてある)
function featherMask(rects, i, openPx, mo) {
  const r = rects[i], e = 2, R = r.left + r.width, B = r.top + r.height;
  const hit = (x, y) => rects.some((o, j) => j !== i && x >= o.left && x < o.left + o.width && y >= o.top && y < o.top + o.height);
  const lower = rects.filter((o, j) => j > i && o.left < R && o.left + o.width > r.left && o.top < B && o.top + o.height > r.top);
  const open = pt => {
    const [x, y] = pt(0.5);
    if (x < 0 || y < 0 || x > mo.width || y > mo.height) return false; // 表示範囲の外周に下地を透かさない
    return [1, 2, 3, 4, 5].filter(k => hit(...pt(k / 6))).length < 3;
  };
  // 辺のほぼ全体を覆う下の図だけを数える(角でかすかに重なるだけの図は、辺を溶かさない)
  const wide = (o, h) => (h ? Math.min(o.top + o.height, B) - Math.max(o.top, r.top) >= r.height / 2 : Math.min(o.left + o.width, R) - Math.max(o.left, r.left) >= r.width / 2);
  const depth = (cond, d, h) => Math.max(0, ...lower.filter(o => cond(o) && wide(o, h)).map(d));
  const g = [
    ['to right', r.width, depth(o => o.left < r.left - e, o => Math.min(o.left + o.width, R) - r.left, true), open(f => [r.left - e, r.top + r.height * f])],
    ['to left', r.width, depth(o => o.left + o.width > R + e, o => R - Math.max(o.left, r.left), true), open(f => [R + e, r.top + r.height * f])],
    ['to bottom', r.height, depth(o => o.top < r.top - e, o => Math.min(o.top + o.height, B) - r.top, false), open(f => [r.left + r.width * f, r.top - e])],
    ['to top', r.height, depth(o => o.top + o.height > B + e, o => B - Math.max(o.top, r.top), false), open(f => [r.left + r.width * f, B + e])],
  ].map(([dir, len, d, isOpen]) => d > e ? `linear-gradient(${dir}, transparent, #000 ${Math.min(50, d / len * 100)}%)`
    : isOpen && openPx ? `linear-gradient(${dir}, transparent, #000 ${openPx}px)` : null).filter(Boolean).join(',');
  return g ? { maskImage: g, webkitMaskImage: g, maskComposite: 'intersect', webkitMaskComposite: 'source-in' } : {};
}

// 図の絵を並べる。絵は、見えている所とそのまわり(図1枚ぶん)に来たときに読みこむ
let tileWatch;
function placeTiles(mo, level, frameW, frameH) {
  const inner = $('mapInner');
  inner.dataset.level = level;
  inner.querySelectorAll('.tile').forEach(e => e.remove());
  tileWatch?.disconnect();
  tileWatch = new IntersectionObserver(es => es.forEach(e => {
    if (!e.isIntersecting) return;
    e.target.src = e.target.dataset.src;
    tileWatch.unobserve(e.target);
  }), { root: $('map'), rootMargin: `${Math.round(frameH)}px ${Math.round(frameW)}px` });
  const add = (r, src, cls, alt, style) => {
    const img = document.createElement('img');
    img.className = cls;
    img.alt = alt;
    img.dataset.src = src;
    // 大図は 1px 大きく置く。画面の細かさが 2.625 倍などの端末では、境目が小数の画素になり、下の海が細い線に透ける。
    // 中図は図どうしが重なるので、伸ばすと重なりの字や線が二重にぶれる
    const grow = level === 'large' ? '1px' : '0px';
    Object.assign(img.style, { left: `${r.left / mo.width * 100}%`, top: `${r.top / mo.height * 100}%`,
      width: `calc(${r.width / mo.width * 100}% + ${grow})`, height: `calc(${r.height / mo.height * 100}% + ${grow})` }, style);
    inner.prepend(img); // あとに足した絵ほど下になる
    tileWatch.observe(img);
  };
  const dir = meta => meta.src.replace(/[^/]*$/, '');
  mo.tiles.forEach((t, i) => add(t, dir(t.meta) + t.meta.image, 'tile', `${t.meta.title}の絵地図`, featherMask(mo.tiles, i, level === 'small' ? 0 : 36, mo)));
  // 中図に絵の無い所が白地にならないよう、小図のぼかした下地を敷く(色は make_maps.py で段をまたいでそろえてある)。
  // 大図には敷かない: 引きのばした中図の字と山が大きく出て、名前も二重になる。陸のある所は全部大図があり、残りの海は .sea(style.css)で出す
  if (level === 'large') {
    const sea = document.createElement('div');
    sea.className = 'tile sea';
    inner.prepend(sea);
  }
  if (level !== 'mid') return;
  const b = mo.bounds, kx = mo.width / (b.east - b.west), ky = mo.height / (merc(b.north) - merc(b.south));
  for (const meta of metas.small || []) {
    const s = meta.bounds;
    add({ left: (s.west - b.west) * kx, top: (merc(b.north) - merc(s.north)) * ky, width: (s.east - s.west) * kx, height: (merc(s.north) - merc(s.south)) * ky },
      dir(meta) + (meta.soft || meta.image), 'tile under', '', {});
  }
}

// この札の近くで、大図に出せていない名前
function nearNames(stop, tags) { // tags は画面に今出ている札(旅人のまわりは消えるので、次に近い札に付く)
  return L.nearbyNotes(stop, tags, names.list, names.notes, names.places[chapter.id] || {});
}

// 赤札を押したとき: その土地の「忠敬の時代」と「現在」の2面、名産・エピソード
const srcList = sources => {
  const div = document.createElement('div');
  div.className = 'src';
  if (sources?.length) {
    const labels = L.sourceLabels(sources, siteNames);
    div.append('出典:', ...sources.map((s, i) => {
      const a = document.createElement('a');
      if (/^https?:\/\//.test(s)) { a.href = s; a.target = '_blank'; a.rel = 'noopener'; }
      a.textContent = labels[i];
      return a;
    }));
  }
  return div;
};
const block = (title, body, sources) => {
  const d = document.createElement('div'), h = document.createElement('h3'), p = document.createElement('p');
  h.textContent = title; p.textContent = body;
  d.append(...(title ? [h] : []), p, srcList(sources));
  return d;
};
const nearBlocks = list => list.map(n => block(`近くの名前: ${n}`, names.notes[n].body, names.notes[n].sources.map(s => s.url)));
function openPlace(p, tags) {
  const sheet = L.placeSheet(stories, p.name);
  $('placeKind').textContent = p.kind === '宿泊地' ? `宿場${p.nights > 1 ? `・${p.nights}泊` : ''}` : p.kind;
  $('placeName2').textContent = p.name + (p.old_name && p.old_name !== p.name ? `(${p.old_name})` : '');
  const show = side => {
    document.querySelectorAll('#placeDlg [data-side]').forEach(b => b.setAttribute('aria-pressed', b.dataset.side === side));
    const x = sheet[side];
    $('placeSide').replaceChildren(x ? block(x.title, x.body, x.sources)
      : block('', side === 'then' ? '忠敬が通ったころ(江戸後期)のこの土地の話は、準備中です。' : 'この土地の今の話は、準備中です。'));
  };
  document.querySelectorAll('#placeDlg [data-side]').forEach(b => { b.hidden = false; b.onclick = () => show(b.dataset.side); });
  show('then');
  $('placeOthers').replaceChildren(...sheet.others.map(x => block(`${x.kind}: ${x.title}`, x.body, x.sources)),
    ...nearBlocks(nearNames(p.name, tags)));
  $('placeDlg').showModal();
}
// 水墨淡彩の旅人(菅笠・墨の羽織・朱の風呂敷包み・杖、右へ歩く)。絵は walker.png(32x42 単位、足もとが原点で上から38単位)
const FIGURE = `<image href="walker.png" x="-16" y="-38" width="32" height="42"/>`;

// ---- 操作 ----
async function update(fn) { fn(state.settings); await store.save(state); render(); }

// 名前の置き場所・説明文・出典のサイト名。読めなくても地図は使える(名前が出ない・出典が URL のホスト名になるだけ)
let siteNames = {};
async function loadNames() {
  const get = u => fetch(u).then(r => r.json());
  const [{ places }, at, { notes }, sites] = await Promise.all(['../data/places_detail.json', '../data/name_places.json', '../data/place_notes.json', '../data/site_names.json'].map(get));
  names = { list: places, places: at, notes, kinds: Object.fromEntries(places.map(p => [p.name, p.kind])) };
  siteNames = sites;
}

function bind() {
  $('map').addEventListener('pointerdown', e => { down = at(e); }, true);
  $('importBtn').onclick = () => DEV ? importMissing(devFetcher, 'dev').catch(e => say(e.message)) : importFromGoogle(false);
  document.querySelectorAll('.tabs .chip').forEach(b => b.onclick = () => {
    mapName = b.dataset.map;
    autoMap = false;
    renderMap(whereNow());
  });
  // 向きを変えたときも今いる所を真ん中に。スマホのアドレスバーの出入り(高さだけの変化)では、見ている場所を動かさない
  let width = innerWidth;
  addEventListener('resize', () => { if (route && innerWidth !== width) { width = innerWidth; renderMap(whereNow()); } });
  $('mapHereBtn').onclick = () => { autoMap = true; renderMap(whereNow()); };
  document.querySelectorAll('#speedBtns button').forEach(b => b.onclick = () =>
    update(s => { s.speedLog = L.setSpeed(s.speedLog, L.dayKey(), Number(b.dataset.mult)); }));
  document.querySelectorAll('#periodBtns button').forEach(b => b.onclick = () => {
    period = b.dataset.period;
    document.querySelectorAll('#periodBtns button').forEach(x => x.setAttribute('aria-pressed', x === b));
    $('customRange').hidden = period !== 'custom';
    renderPeriod();
  });
  $('pFrom').onchange = $('pTo').onchange = renderPeriod;
  $('stories').onclick = e => {
    const x = stories[e.target.closest('.story[data-i]')?.dataset.i];
    if (!x) return;
    $('dlgTag').textContent = `${x.place}の${x.kind}`;
    $('dlgTitle').textContent = x.title;
    $('dlgBody').textContent = x.body;
    $('dlgSrc').replaceChildren(srcList(x.sources));
    $('storyDlg').showModal();
  };
  $('stride').onchange = e => { const v = Number(e.target.value); if (v >= 30 && v <= 150) update(s => { s.strideCm = v; }); else render(); };
  $('startDate').onchange = e => e.target.value && update(s => { s.startDate = e.target.value; });
  $('source').onchange = e => update(s => { s.sourceFamily = e.target.value; });
  $('refetchBtn').onclick = async () => {
    for (const d of Object.values(state.days)) d.fetchedAt = 0; // 次の取り込みで全部の日を取り直す
    await store.save(state);
    say('次に取り込むとき、全部の日を取り直します');
  };
  $('compareBtn').onclick = compareSources;
  // 旅日記
  $('diaryText').oninput = onDiaryInput;
  $('diaryText').onblur = saveDiary;
  $('diaryPrev').onclick = () => moveDiary(-1);
  $('diaryNext').onclick = () => moveDiary(1);
  $('scrollBtn').onclick = () => { saveDiary(); openScroll().catch(e => say(`巻物を開けませんでした: ${e.message}`)); };
  $('emaki').addEventListener('wheel', e => { // マウスのホイールでも横に送る
    if (Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
    e.currentTarget.scrollLeft -= e.deltaY;
    e.preventDefault();
  }, { passive: false });
  const pickDay = e => { // 巻物の日を押すと、その日を書き直す
    const k = e.target.closest('.dan')?.dataset.day;
    if (!k) return;
    diaryDate = k === L.dayKey() ? null : k;
    $('scrollDlg').close();
    renderDiary();
    document.querySelector('.diary').scrollIntoView({ behavior: 'smooth', block: 'start' });
    $('diaryText').focus({ preventScroll: true });
  };
  $('emaki').onclick = pickDay;
  $('emaki').onkeydown = e => { if (e.key === 'Enter') pickDay(e); };
  $('exportBtn').onclick = () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([L.exportJson(state)], { type: 'application/json' }));
    a.download = `ino-walk-${L.dayKey()}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  $('importFile').onchange = async e => {
    const f = e.target.files[0];
    e.target.value = '';
    if (!f) return;
    try {
      const next = L.importJson(await f.text());
      if (!confirm(`${Object.keys(next.days).length} 日分の記録を読み込みます。今の記録は置きかわります。よいですか?`)) return;
      state = next; $('diaryText').dataset.day = ''; await store.save(state); render(); say('読み込みました');
    } catch (err) { alert(`読み込めませんでした: ${err.message}`); }
  };
  if (DEV) {
    $('devPanel').hidden = false;
    $('devFill').onclick = () => importMissing(devFetcher, 'dev');
    $('devBack').onclick = () => update(s => { s.startDate = L.addDays(L.dayKey(), -10); });
    $('devClear').onclick = async () => { if (confirm('記録をすべて消します')) { state = fresh(); $('diaryText').dataset.day = ''; await store.save(state); render(); } };
  }
}

// 出どころごとの直近14日の歩数を並べる(スマホのアプリとのずれを調べる用。保存はしない)
async function compareSources() {
  const keys = L.dayRange(L.addDays(L.dayKey(), -13), L.dayKey());
  try {
    await health.initAuth(); await health.login();
    const cols = L.SOURCES;
    const res = [];
    for (const c of cols) res.push(await health.fetchSteps(keys, c));
    $('compareOut').innerHTML = `<table><tr><th>日</th><th>すべて</th><th>時計だけ</th><th>Google</th></tr>
      ${keys.reverse().map(k => `<tr><td>${fmtDay(k)}</td>${res.map(r => `<td>${r[k].toLocaleString()}</td>`).join('')}</tr>`).join('')}</table>
      <p class="meta">スマホの Google Health アプリの数に近い列を「歩数の出どころ」に選んでください。</p>`;
  } catch (e) { $('compareOut').textContent = e.message; }
}

const fresh = () => ({ settings: { ...L.DEFAULT_SETTINGS, startDate: L.dayKey() }, days: {}, diary: {} });

// 章のデータ(道・候補地・名産と話・図)を読んで、画面の「いまの章」にする。章の図の一覧が同じ(maps/index.json)なら図は読み直さない
const mapCache = {};
async function loadChapter(i) {
  const c = chapters[i];
  const [r, cands, batches] = await Promise.all([
    getRoute(i),
    fetch(c.candidates).then(r => r.json()),
    Promise.all((c.story_batches || []).map(u => fetch(u).then(r => r.json()))),
  ]);
  if (!mapCache[c.maps]) { // 図の一覧(絵のある図だけ。app/make_maps.py が作る)を読み、図ごとの JSON を読む
    const index = await (await fetch(c.maps)).json(), dir = c.maps.replace(/[^/]*$/, ''), m = {};
    await Promise.all(Object.entries(index).map(async ([level, files]) => {
      m[level] = await Promise.all(files.map(async f => ({ ...await (await fetch(dir + f)).json(), src: dir + f })));
    }));
    mapCache[c.maps] = m;
  }
  for (const k of Object.keys(metas)) delete metas[k];
  Object.assign(metas, mapCache[c.maps]);
  chapter = c; route = r; chapterIdx = i;
  stories = batches.flatMap(b => L.storiesFromBatch(b, cands));
  candidates = cands.map(x => ({ ...x, km: x.km * route.scale })).sort((a, b) => a.km - b.km);
  $('mapInner').dataset.level = ''; // 絵を並べ直す
  autoMap = true;
}

// 地図の下の使い方は、開いた最初の3回だけ出す(1回目は読み飛ばしやすく、3回あれば覚える)。あとは「＊地図の絵」の中で読める
function hintOnce() {
  try {
    const seen = Number(localStorage.getItem('mapHint')) || 0;
    if (seen >= 3) document.querySelector('.map-hint').hidden = true;
    else localStorage.setItem('mapHint', seen + 1);
  } catch { /* 保存できないときは、毎回出す */ }
}

async function main() {
  [state, chapters] = await Promise.all([store.load(), fetch('chapters.json').then(r => r.json())]);
  if (!state) { state = fresh(); await store.save(state); }
  state.diary ||= {}; // 旅日記より前の記録
  bind();
  await loadNames().catch(e => console.warn('地図の名前を読めませんでした', e));
  render(); // 最初に、いま歩いている章を読む
  hintOnce();
  if (!DEV) importFromGoogle(true);
  else say('開発用: 「歩数を取り込む」で仮の歩数を入れます');
  if ('serviceWorker' in navigator && !DEV) navigator.serviceWorker.register('sw.js');
}
main().catch(e => say(`開けませんでした: ${e.message}`));
