"""Weekly sneaker price check: StockX lowest asks for my favorites in my sizes, via Apify."""
import datetime, json, os, time, urllib.request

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
os.makedirs("data", exist_ok=True)
history = json.load(open("data/history.json")) if os.path.exists("data/history.json") else {}
today = datetime.date.today().isoformat()
rows = []
for s in cfg["slugs"]:
    i = by_slug.get(s, {})
    sizes = {}
    for v in i.get("sizes") or []:
        z = str(v.get("size"))
        if z in SIZES:
            sizes[z] = {"ask": v.get("lowestAsk"), "last": v.get("lastSale"), "avg90": v.get("averagePrice90Days"), "asks": v.get("numberOfAsks")}
    asks = {z: d["ask"] for z, d in sizes.items() if d["ask"]}
    low = min(asks.items(), key=lambda kv: kv[1]) if asks else None
    h = [x for x in history.get(s, []) if x["date"] != today]
    prev = h[-1]["low"] if h else None
    if low:
        h.append({"date": today, "low": low[1]})
    history[s] = h[-26:]
    rows.append({"slug": s, "name": i.get("title") or s.replace("-", " ").title(), "brand": i.get("brand") or "",
                 "img": (i.get("imageUrl") or "").split("?")[0], "retail": i.get("retailPrice"),
                 "sizes": sizes, "low": low, "prev": prev, "history": history[s]})
json.dump(history, open("data/history.json", "w"), indent=1)
data = {"updated": today, "sizes": SIZES, "rows": rows}
json.dump(data, open("data/latest.json", "w"), indent=1)

# 3. Build the page from the template.
os.makedirs("site", exist_ok=True)
page = open("template.html").read().replace("/*DATA*/null", json.dumps(data).replace("</", "<\\/"))
open("site/index.html", "w").write(page)
print(f"{len(items)} items, {sum(1 for r in rows if r['low'])} priced")
