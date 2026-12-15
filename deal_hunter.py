import os, json, requests
from datetime import datetime, timezone

SERPAPI_KEY = os.getenv("SERPAPI_KEY")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL")

HOME_AIRPORT = "MSP"
FLIGHT_ABS_MAX = 220
CRUISE_ABS_NIGHT = 75
MIN_CRUISE_NIGHTS = 4

LINES = ["royal-caribbean", "carnival", "norwegian"]
deals_out = []

def send_alert(title, price, details, url):
    if not DISCORD_WEBHOOK:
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
    for i, d in enumerate(res.get("destinations", [])):
        price = d.get("flight_price")
        name = d.get("name", "Unknown")
        if not price:
            continue
        dates = f"{d.get('start_date', '')} – {d.get('end_date', '')}"
        link = f"https://www.google.com/travel/flights?q=Flights+from+{HOME_AIRPORT}+to+{name.replace(' ', '+')}"
        deals_out.append({
            "id": f"fl-{i}", "type": "flight",
            "title": f"{HOME_AIRPORT} → {name}",
            "provider": d.get("airline", "Flight"),
            "dates": dates, "price": round(price),
            "median": round(price * 1.4), "metricValue": 3000,
            "tags": ["Google Explore"], "history": [round(price * 1.3), round(price)],
            "bookingUrl": link, "notes": f"Live fare from {HOME_AIRPORT}."
        })
        if price <= FLIGHT_ABS_MAX:
            send_alert(f"{HOME_AIRPORT} → {name}", price, f"{d.get('airline', 'Flight')} • {dates}", link)

def check_cruises():
    now = datetime.now(timezone.utc)
    company = LINES[(now.day * 2 + (0 if now.hour < 12 else 1)) % len(LINES)]
    headers = {
        "X-RapidAPI-Key": RAPIDAPI_KEY,
        "X-RapidAPI-Host": "cruise-pricing-api1.p.rapidapi.com",
    }
    res = requests.get(
        "https://cruise-pricing-api1.p.rapidapi.com/cruises",
        headers=headers,
        params={"company": company, "locale": "en_US", "sort": "price_euro", "limit": "100"},
        timeout=20,
    ).json()

    best_by_route = {}
    for i, c in enumerate(res.get("data", [])):
        nights = max(1, c.get("duration", 7))
        if nights < MIN_CRUISE_NIGHTS:
            continue
        price = c.get("price", 9999)
        per_night = price / nights
        ship = c.get("ship_name", "")
        raw_title = c.get("title", "Cruise")
        route_key = f"{raw_title}|{ship}".lower()

        if route_key in best_by_route and per_night >= best_by_route[route_key][0]:
            continue

        dep = (c.get("departure_date") or "")[:10]
        title = f"{nights}-Nt {raw_title} ({ship})"
        link = c.get("itinerary_url") or f"https://www.google.com/search?q={ship}+cruise".replace(" ", "+")
        notes = f"${per_night:.0f}/night • Departs {dep}"
        best_by_route[route_key] = (per_night, {
            "id": f"cr-{i}", "type": "cruise",
            "title": title,
            "provider": f"{c.get('company', company).title()} • {ship}",
            "dates": dep, "price": round(price),
            "median": round(price * 1.35), "metricValue": nights,
            "tags": [company.replace("-", " ").title()], "history": [round(price * 1.3), round(price)],
            "bookingUrl": link, "notes": notes
        }, price, link, notes, title)

    cruises = sorted(best_by_route.values(), key=lambda x: x[0])
    for per_night, item, price, link, notes, title in cruises[:25]:
        deals_out.append(item)
        if per_night <= CRUISE_ABS_NIGHT:
            send_alert(title, f"{price:.0f}", notes, link)

if __name__ == "__main__":
    scan_anywhere_flights()
    check_cruises()
    with open("deals.json", "w") as f:
        json.dump(deals_out, f, indent=2)
    print(f"Saved {len(deals_out)} live deals to deals.json")
