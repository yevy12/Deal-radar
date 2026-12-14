import os, sqlite3, requests

SERPAPI_KEY = os.getenv("SERPAPI_KEY")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL")

HOME_AIRPORT = "MSP"
FLIGHT_ABS_MAX = 220     # Alert on any round-trip flight under $220
CRUISE_ABS_NIGHT = 65    # Alert on any cruise under $65/night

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
            dates = f"{d.get('start_date', '')} to {d.get('end_date', '')}"
            link = f"https://www.google.com/travel/flights?q=Flights+from+{HOME_AIRPORT}+to+{name.replace(' ', '+')}"
            send_alert(f"{HOME_AIRPORT} → {name}", price, f"{d.get('airline', 'Flight')} • {dates}", link)

def check_cruises():
    headers = {
        "X-RapidAPI-Key": RAPIDAPI_KEY,
        "X-RapidAPI-Host": "cruise-pricing-api1.p.rapidapi.com",
    }
    res = requests.get(
        "https://cruise-pricing-api1.p.rapidapi.com/cruises",
        headers=headers,
        params={"locale": "en_US", "sort": "price_euro", "limit": "10"},
        timeout=15,
    ).json()
    print("CRUISE RAW:", res)
    rows = res.get("data", [])
    print(f"Scanned {len(rows)} cheapest cruises")
    for c in rows:
        nights = max(1, c.get("duration", 7))
        price = c.get("price", 9999)
        per_night = price / nights
        if per_night <= CRUISE_ABS_NIGHT:
            title = f"{nights}-Nt {c.get('title', 'Cruise')} ({c.get('ship_name', '')})"
            dep = (c.get("departure_date") or "")[:10]
            link = f"https://www.google.com/search?q={c.get('company', '')}+{c.get('ship_name', '')}+{dep}+cruise".replace(" ", "+")
            send_alert(title, f"{price:.0f}", f"${per_night:.0f}/night • Departs {dep}", link)

if __name__ == "__main__":
    scan_anywhere_flights()
    check_cruises()

