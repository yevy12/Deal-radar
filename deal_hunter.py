import os, sqlite3, requests

SERPAPI_KEY = os.getenv("SERPAPI_KEY")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL")

HOME_AIRPORT = "MSP"
FLIGHT_ABS_MAX = 180     # Alert on any round-trip flight under $180
CRUISE_ABS_NIGHT = 55    # Alert on any cruise under $55/night
CRUISE_MIN_DROP = 35     # Or 35%+ off historical price

conn = sqlite3.connect("deals.db")
conn.execute("CREATE TABLE IF NOT EXISTS alerts_sent (id TEXT PRIMARY KEY, last_price REAL)")

def send_alert(title, price, details, url):
    if not DISCORD_WEBHOOK:
        print(f"[ALERT] {title} | ${price} | {details}")
        return
    requests.post(DISCORD_WEBHOOK, json={
        "content": f"🔥 **CRAZY DEAL: {title}**\nPrice: **${price}** | {details}\n{url}"
    }, timeout=10)

def scan_anywhere_flights():
    res = requests.get("https://serpapi.com/search", params={
        "engine": "google_travel_explore",
        "departure_id": HOME_AIRPORT,
        "currency": "USD",
        "gl": "us",
        "hl": "en",
        "api_key": SERPAPI_KEY,
    }, timeout=20).json()
    dests = res.get("destinations", [])
    print(f"Scanned {len(dests)} flight destinations from {HOME_AIRPORT}")
    for d in dests:
        price = d.get("flight_price")
        name = d.get("name", "Unknown")
        if price and price <= FLIGHT_ABS_MAX:
            deal_id = f"fl-{HOME_AIRPORT}-{name}"
            row = conn.execute("SELECT last_price FROM alerts_sent WHERE id=?", (deal_id,)).fetchone()
            if not row or price < row[0]:
                dates = f"{d.get('start_date', '')} to {d.get('end_date', '')}"
                link = f"https://www.google.com/travel/flights?q=Flights+from+{HOME_AIRPORT}+to+{name.replace(' ', '+')}"
                send_alert(f"{HOME_AIRPORT} → {name}", price, f"{d.get('airline', 'Flight')} • {dates}", link)
                conn.execute("INSERT OR REPLACE INTO alerts_sent VALUES (?, ?)", (deal_id, price))
    conn.commit()

def check_cruise_drops():
    headers = {"X-RapidAPI-Key": RAPIDAPI_KEY}
    drops = requests.get("https://track-cruises-api.p.rapidapi.com/v1/price-drops", headers=headers, timeout=15).json()
    rows = drops.get("data", [])
    print(f"Scanned {len(rows)} cruise price drops")
    for c in rows:
        nights = max(1, c.get("nights", 7))
        price = c.get("price_usd", 9999)
        per_night = price / nights
        drop_pct = c.get("drop_pct", 0)
        if per_night <= CRUISE_ABS_NIGHT or drop_pct >= CRUISE_MIN_DROP:
            deal_id = f"cr-{c.get('id', c.get('itinerary', 'cruise'))}"
            row = conn.execute("SELECT last_price FROM alerts_sent WHERE id=?", (deal_id,)).fetchone()
            if not row or price < row[0]:
                send_alert(c.get("itinerary", "Cruise Deal"), price, f"${per_night:.0f}/night | -{drop_pct:.0f}%", c.get("url", ""))
                conn.execute("INSERT OR REPLACE INTO alerts_sent VALUES (?, ?)", (deal_id, price))
    conn.commit()

if __name__ == "__main__":
    scan_anywhere_flights()
    check_cruise_drops()
