"""Weekly sneaker price check: StockX lowest asks for my favorites in my sizes, via Apify."""
import datetime, html, json, os, time, urllib.request

ACTOR = "scrapifier~stockx-scraper"
TOKEN = os.environ["APIFY_TOKEN"]
API = "https://api.apify.com/v2"
cfg = json.load(open("favorites.json"))
SIZES = cfg["sizes"]


def call(method, path, body=None):
    req = urllib.request.Request(f"{API}{path}{'&' if '?' in path else '?'}token={TOKEN}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


# 1. Run the scraper on each favorite's product page, with per-size market data.
run = call("POST", f"/acts/{ACTOR}/runs", {
    "startUrls": [{"url": f"https://stockx.com/{s}"} for s in cfg["slugs"]],
    "includeSizeMarket": True, "includeProductDetails": False,
    "currency": "USD", "country": "US", "maxItems": len(cfg["slugs"]) + 5,
})["data"]
for _ in range(120):  # up to ~20 min
    time.sleep(10)
    run = call("GET", f"/actor-runs/{run['id']}")["data"]
    if run["status"] not in ("READY", "RUNNING"):
        break
if run["status"] != "SUCCEEDED":
    raise SystemExit(f"Apify run ended {run['status']}")
items = call("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=true&format=json")

# 2. Reduce to what the dashboard shows.
by_slug = {i.get("urlKey"): i for i in items}
history = json.load(open("data/history.json")) if os.path.exists("data/history.json") else {}
today = datetime.date.today().isoformat()
rows = []
for s in cfg["slugs"]:
    i = by_slug.get(s, {})
    asks = {}
    for v in i.get("sizes") or []:
        if str(v.get("size")) in SIZES and v.get("lowestAsk"):
            asks[str(v["size"])] = v["lowestAsk"]
    low = min(asks.items(), key=lambda kv: kv[1]) if asks else None
    prev = history.get(s, [])
    last = prev[-1]["low"] if prev and prev[-1]["date"] != today else None
    if low:
        prev = [h for h in prev if h["date"] != today] + [{"date": today, "low": low[1]}]
        history[s] = prev[-26:]
    rows.append({"slug": s, "name": i.get("title") or s.replace("-", " ").title(),
                 "img": (i.get("imageUrl") or "").split("?")[0], "retail": i.get("retailPrice"),
                 "asks": asks, "low": low, "last": last})
os.makedirs("data", exist_ok=True)
json.dump(history, open("data/history.json", "w"), indent=1)
json.dump({"updated": today, "rows": rows}, open("data/latest.json", "w"), indent=1)

# 3. Build the page.
def money(v): return "—" if v is None else f"${v:,.0f}"

def row(r):
    e = html.escape
    low, ret = r["low"], r["retail"]
    deal = low and ret and low[1] <= ret
    under = f' <span class="tag">{round(100 - 100 * low[1] / ret)}% under retail</span>' if deal else ""
    move = ""
    if low and r["last"]:
        d = low[1] - r["last"]
        move = f'<span class="{"dn" if d < 0 else "up"}">{"▼" if d < 0 else "▲"} ${abs(d):,.0f} vs last week</span>' if d else '<span class="mute">no change</span>'
    sizes = " · ".join(f'{z}: {money(r["asks"].get(z))}' for z in SIZES)
    img = f'<img src="{e(r["img"])}?w=240" alt="" loading="lazy">' if r["img"] else '<div class="noimg"></div>'
    link = (f'<a href="https://stockx.com/{e(r["slug"])}?size={low[0]}" target="_blank" rel="noopener">'
            f'Buy size {low[0]} on StockX</a>') if low else '<span class="mute">No asks in your sizes</span>'
    return (f'<article class="card{" deal" if deal else ""}">{img}<div><h3>{e(r["name"])}</h3>'
            f'<p class="low">{money(low[1]) if low else "—"}{under}</p><p class="mute">Retail {money(ret)} · {sizes}</p>'
            f'<p>{move}</p><p>{link}</p></div></article>')

rows.sort(key=lambda r: (r["low"] is None, (r["low"][1] / r["retail"]) if r["low"] and r["retail"] else 9))
deals = sum(1 for r in rows if r["low"] and r["retail"] and r["low"][1] <= r["retail"])
os.makedirs("site", exist_ok=True)
open("site/index.html", "w").write(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Sneaker watch</title><style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#111315);--ink:light-dark(#14161a,#eceef0);--mute:light-dark(#6a7078,#9aa0a8);--rule:light-dark(#e6e8eb,#262a2f);--deal:light-dark(#0a7a3d,#3fcf7f);--dealbg:light-dark(#eef8f2,#12261b)}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,sans-serif}}
main{{max-width:1100px;margin:auto;padding:32px 16px}}h1{{margin:0;font-size:36px}}.mute{{color:var(--mute);font-size:14px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin-top:20px}}
.card{{display:grid;grid-template-columns:110px 1fr;gap:12px;padding:12px;border:1px solid var(--rule);border-radius:10px}}
.card.deal{{background:var(--dealbg);border-color:var(--deal)}}img,.noimg{{width:110px;height:80px;object-fit:contain;background:#fff;border-radius:6px}}
h3{{margin:0 0 4px;font-size:15px}}p{{margin:2px 0}}.low{{font-size:22px;font-weight:700}}.tag{{color:var(--deal);font-size:13px}}
.dn{{color:var(--deal);font-size:13px}}.up{{color:#c0392b;font-size:13px}}a{{color:inherit}}
</style></head><body><main><h1>Sneaker watch</h1>
<p class="mute">Lowest StockX ask in sizes {" / ".join(SIZES)} · {deals} at or below retail · updated {today}</p>
<div class="grid">{"".join(row(r) for r in rows)}</div></main></body></html>""")
print(f"{len(items)} items, {sum(1 for r in rows if r['low'])} priced, {deals} deals")
print("sample sizes:", [v.get("size") for v in (items[0].get("sizes") or [])][:20] if items else None)
