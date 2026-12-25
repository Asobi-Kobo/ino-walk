"""公開せずにスマホで試す: python app/test/phone.py <このPCのLANのIP> [ポート]
app/ と data/ だけを配る。/ を開くと「第1次の旅で仙台まで歩いた」記録を入れてアプリを開く。"""
import http.server, os, sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), '..', '..'))
ENTRY = '''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>伊能歩紀 試し用</title>
<p id="m">仙台から始める準備をしています…</p>
<script type="module">
import * as L from './app/lib.js';
import * as store from './app/store.js';
try {
  const [c] = await (await fetch('app/chapters.json')).json();
  const route = L.buildRoute(await (await fetch('data/chapter1/route.geojson')).json(), c.distance_km);
  let best = [1e9, 0];
  for (let w = 0; w < 800; w += 0.5) {
    const d = L.haversineKm(L.pointAt(route, L.walkToPos(route, w)), [140.873123, 38.256832]);
    if (d < best[0]) best = [d, w];
  }
  const today = L.dayKey();
  await store.save({ settings: { ...L.DEFAULT_SETTINGS, startDate: today }, diary: {},
    days: { [today]: { steps: Math.round(best[1] * 1e5 / 70), fetchedAt: Date.now(), src: 'dev' } } });
  location.replace('app/?dev=1');
} catch (e) { document.getElementById('m').textContent = '開けませんでした: ' + e.message; }
</script>'''.encode()

class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript'}

    def do_GET(self):
        if self.path.split('?')[0] != '/':
            return super().do_GET()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(ENTRY)

    def translate_path(self, path):
        # '..' を解いたあとの実際の場所で見る(.git などは配らない)
        p = os.path.realpath(super().translate_path(path))
        ok = any(p == d or p.startswith(d + os.sep) for d in (os.path.join(ROOT, n) for n in ('app', 'data')))
        return p if ok else os.path.join(ROOT, 'app', '-none-')

    def list_directory(self, path):
        if os.path.exists(os.path.join(path, 'index.html')):
            return super().list_directory(path)
        self.send_error(404)

if __name__ == '__main__':
    host = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8032
    server = http.server.ThreadingHTTPServer((host, port), lambda *a: Handler(*a, directory=ROOT))
    print(f'スマホ(同じ Wi-Fi)で開く: http://{host}:{port}/  止めるには Ctrl+C  PID {os.getpid()}', flush=True)
    server.serve_forever()
