"""stories の文と出典ページ・Wikipedia の文を見比べて、写しに近い文を出す。

使い方: python -X utf8 data/check_copy.py <取得したページの置き場(リポジトリの外)> [--no-fetch]
判定: 句読点・空白を除いた続きの一致が RUN 字以上、または、本文の1文の4文字組の
      CONTAIN 以上が出典の1文に含まれる、または、内容語の ORDER 以上が出典の近い2文に同じ順で出る
(語だけ置きかえた文)。最後の比べは、その本文の出典と地点名の記事とだけ。事実が同じなら似ることもあるので、人が読んで決める。
shortcut: PDF と画像の中の文は読めない。語順を大きく入れかえた写しも拾えない。PDF の出典が増えたら pdftotext を足す。
"""
import collections, concurrent.futures as cf, glob, gzip, hashlib, html, json, os, re, sys, time
import unicodedata, urllib.parse, urllib.request
from html.parser import HTMLParser

RUN, CONTAIN, MINLEN, N = 15, 0.5, 20, 4
ORDER, ORDER_MIN = 0.8, 12  # 内容語が同じ順に出る割合と、調べる文の内容語の数
UA = {"User-Agent": "ino-walk-copy-check/1.0", "Accept-Encoding": "gzip"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def norm(s):
    s = unicodedata.normalize("NFKC", s)
    return "".join(c for c in s if unicodedata.category(c)[0] in "LN")


assert norm("伊能、 忠敬。(1800)") == "伊能忠敬1800"


class Text(HTMLParser):
    BLOCK = {"p", "div", "li", "br", "td", "th", "tr", "h1", "h2", "h3", "h4", "dd", "dt", "table", "section"}
    SKIP = {"script", "style", "sup"}

    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in self.SKIP
        if tag in self.BLOCK:
            self.out.append("\n")
        if tag == "meta" and dict(attrs).get("name") == "description":
            self.out.append("\n" + (dict(attrs).get("content") or "") + "\n")

    def handle_endtag(self, tag):
        self.skip -= tag in self.SKIP and self.skip > 0
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def get(url):
    p = urllib.parse.urlsplit(url)
    url = urllib.parse.urlunsplit(p._replace(path=urllib.parse.quote(p.path, safe="/%:@,()!*'+&="),
                                             query=urllib.parse.quote(p.query, safe="=&%+:/,")))
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        raw, ctype = r.read(5_000_000), r.headers.get_content_charset()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    if raw[:4] == b"%PDF":
        raise ValueError("PDF")
    m = re.search(rb"charset=[\"']?([\w-]+)", raw[:3000])
    return raw.decode(ctype or (m.group(1).decode() if m else "utf-8"), "replace")


def page_text(url):
    t = Text()
    t.feed(get(url))
    return html.unescape("".join(t.out))


def plain(wikitext):
    s = re.sub(r"<!--.*?-->|<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", wikitext, flags=re.S)
    s = re.sub(r"\{\{(?:読み仮名|ruby|Ruby)\|([^|{}]*)\|[^{}]*\}\}", r"\1", s)
    s = re.sub(r"\[\[(?:ファイル|File|画像):[^|\]]*\|(?:[^|\[\]]*\|)*", "\n", s)
    s = re.sub(r"\[\[(?:[^|\[\]]*\|)?([^\[\]]*)\]\]", r"\1", s)
    s = re.sub(r"\{\{[^{}|]*\||\{\{|\}\}", "\n", s)  # テンプレートは中の文を残す
    return html.unescape(re.sub(r"<[^>]+>|'{2,}|\[https?://\S+ ?|\]", "", s))


assert plain("[[伊能忠敬|忠敬]]は'''測量'''した<ref>x</ref>。") == "忠敬は測量した。"


def fetch_wiki(cache, urls):
    """Wikipedia は50件ずつまとめて取る。"""
    todo = {urllib.parse.unquote(urllib.parse.urlsplit(u).path[6:]): u for u in urls
            if not os.path.exists(cache_path(cache, u))}
    titles = list(todo)
    for i in range(0, len(titles), 50):
        rest, got = titles[i:i + 50], {}
        while rest:  # 大きいと一部の本文が次に回るので、残りを取り直す
            q = urllib.parse.urlencode({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                                        "titles": "|".join(rest), "redirects": 1, "format": "json", "formatversion": 2})
            for n in range(4):
                try:
                    res = json.loads(get("https://ja.wikipedia.org/w/api.php?" + q))["query"]
                    break
                except Exception as e:
                    if n == 3:
                        raise
                    print(e, flush=True)
                    time.sleep(30)
            alias = {t: t for t in rest}
            for key in ("normalized", "redirects"):
                step = {x["from"]: x["to"] for x in res.get(key, [])}
                alias = {t: step.get(a, a) for t, a in alias.items()}
            pages = {p["title"]: p for p in res["pages"]}
            left = []
            for t in rest:
                p = pages.get(alias[t].split("#")[0], {})
                if "revisions" in p:
                    got[t] = plain(p["revisions"][0]["slots"]["main"]["content"])
                elif "missing" in p or "invalid" in p or not p:
                    got[t] = ""
                else:
                    left.append(t)
            if len(left) == len(rest):
                break
            rest = left
            time.sleep(2)
        for t, text in got.items():
            with open(cache_path(cache, todo[t]), "w", encoding="utf-8") as f:
                f.write(todo[t] + "\n" + text)
        time.sleep(2)


def cache_path(cache, url):
    return os.path.join(cache, hashlib.sha1(url.encode()).hexdigest()[:16] + ".txt")


def fetch_all(cache, urls):
    def one(url):
        path = cache_path(cache, url)
        if os.path.exists(path):
            return
        try:
            text = page_text(url)
        except Exception:  # 読めない出典は空にして、最後に数える
            text = ""
        with open(path, "w", encoding="utf-8") as f:
            f.write(url + "\n" + text)

    wiki = "https://ja.wikipedia.org/wiki/"
    with cf.ThreadPoolExecutor(8) as ex:
        rest = ex.map(one, [u for u in urls if not u.startswith(wiki)])
        fetch_wiki(cache, [u for u in urls if u.startswith(wiki)])
        list(rest)


def load():
    """(本文, [場所id], 出典URL, 地名) を本文ごとに1つにまとめる。"""
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "chapter*", "stories", "*.json"))):
        ch = os.path.basename(os.path.dirname(os.path.dirname(f)))
        with open(f, encoding="utf-8") as fh:
            batch = json.load(fh)
        for it in batch["items"]:
            for field, v in it.items():
                if isinstance(v, dict) and v.get("body"):
                    r = out.setdefault(v["body"], {"ids": [], "urls": set(), "names": set()})
                    r["ids"].append(f"{ch}#{os.path.basename(f)[:-5]}#{it['index']}#{field}")
                    r["urls"].update(v.get("sources", []))
                    r["names"].update(x for x in (it.get("place"), it.get("old_name")) if x)
    return out


def sentences(text):
    return [s for s in re.split(r"[。\n!?！？]", text) if s.strip()]


def grams(s):
    return {s[i:i + N] for i in range(len(s) - N + 1)}


def words(s):
    """内容語(漢字2字組・カタカナ語・数字)の並び。助詞や語尾は見ない。"""
    out = []
    for w in re.findall(r"[一-龥々]+|[ァ-ヴー]{2,}|\d+", unicodedata.normalize("NFKC", s)):
        out += [w[i:i + 2] for i in range(len(w) - 1)] if len(w) > 2 and "一" <= w[0] <= "龥" else [w]
    return out


def lcs(a, b):
    d = [0] * (len(b) + 1)
    for x in a:
        p = 0
        for j, y in enumerate(b, 1):
            p, d[j] = d[j], p + 1 if x == y else max(d[j], d[j - 1])
    return d[-1]


assert words("青森県の中心都市") == ["青森", "森県", "中心", "心都", "都市"]
assert lcs(words("千葉県で1位、全国で5位"), words("農業は千葉県内1位で全国5位")) == 7


def same_order(body, urls, texts, cache_wins={}):
    """語だけ置きかえた文: 1文の内容語の ORDER 以上が、出典の隣り合う2文に同じ順で出る。"""
    for u in urls:
        if u not in cache_wins:
            ss = [w for w in map(words, sentences(texts[u])) if w]
            cache_wins[u] = [(a + b, set(a + b)) for a, b in zip(ss, ss[1:] + [[]]) if len(a + b) <= 400]
    for s in sentences(body):
        t = words(s)
        if len(t) < ORDER_MIN:
            continue
        for u in urls:
            for w, have in cache_wins[u]:
                if sum(x in have for x in t) >= ORDER * len(t) and (k := lcs(t, w) / len(t)) >= ORDER:
                    yield {"type": "order", "ratio": round(k, 2), "text": s, "url": u}
                    break
            else:
                continue
            break


def main():
    cache = os.path.abspath(sys.argv[1])
    os.makedirs(cache, exist_ok=True)
    stories = load()
    urls = sorted({u for r in stories.values() for u in r["urls"]}
                  | {"https://ja.wikipedia.org/wiki/" + n for r in stories.values() for n in r["names"]})
    if "--no-fetch" not in sys.argv:
        fetch_all(cache, urls)
    # 置き場の中身はすべて比べる(手で足した資料も含む)
    src, index, joined, unread, texts = [], collections.defaultdict(list), {}, [], {}
    for f in glob.glob(os.path.join(cache, "*.txt")):
        with open(f, encoding="utf-8") as fh:
            url, _, text = fh.read().partition("\n")
        if not url.startswith("http"):  # 1行目がURLでないファイル(作業メモ等)は比べない
            continue
        if not text.strip():
            unread.append(url)
            continue
        texts[url] = text
        # かっこ書き(読みがな等)を抜いた形でも比べる
        for t in (text, re.sub(r"[（(][^（()）\n]{0,60}[)）]", "", text)):
            for s in sentences(t):
                n = norm(s)
                if len(n) >= N:
                    for g in grams(n):
                        index[g].append(len(src))
                    src.append((url, n))
        joined[url] = norm(text) + "\x00" + norm(re.sub(r"[（(][^（()）\n]{0,60}[)）]", "", text))
    big = "\x00".join(joined.values())
    found = []
    for body, r in stories.items():
        nb, hits = norm(body), []
        i = 0
        while i + RUN <= len(nb):
            if nb[i:i + RUN] in big:
                j = i + RUN
                while j < len(nb) and nb[i:j + 1] in big:
                    j += 1
                run = nb[i:j]
                hits.append({"type": "run", "len": len(run), "text": run,
                             "url": next(u for u, t in joined.items() if run in t)})
                i = j
            else:
                i += 1
        for s in sentences(body):
            n = norm(s)
            if len(n) < MINLEN:
                continue
            g = grams(n)
            c = collections.Counter(k for x in g for k in set(index.get(x, ())))
            if c:
                k, hit = c.most_common(1)[0]
                if hit / len(g) >= CONTAIN:
                    hits.append({"type": "near", "ratio": round(hit / len(g), 2), "text": s,
                                 "url": src[k][0], "source": src[k][1]})
        own = r["urls"] | {"https://ja.wikipedia.org/wiki/" + n for n in r["names"]}
        hits += same_order(body, sorted(own & texts.keys()), texts)
        if hits:
            found.append({"ids": r["ids"], "body": body, "hits": hits})
    with open(os.path.join(cache, "result.json"), "w", encoding="utf-8") as fh:
        json.dump({"found": found, "unread": unread}, fh, ensure_ascii=False, indent=1)
    print(f"本文 {len(stories)} / 読めた出典 {len(joined)} / 読めなかった {len(unread)} / 当たった本文 {len(found)}"
          f" (続きの一致 {sum(any(h['type'] == 'run' for h in x['hits']) for x in found)},"
          f" 言い換え {sum(any(h['type'] == 'near' for h in x['hits']) for x in found)},"
          f" 語順 {sum(any(h['type'] == 'order' for h in x['hits']) for x in found)})")


if __name__ == "__main__":
    main()
