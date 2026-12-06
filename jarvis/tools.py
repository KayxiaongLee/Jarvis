"""Buddy's tools: the only actions the model may take. There is no general command line.

Results are kept short on purpose. On this laptop the model reads about 50 tokens
per second, so every 100 words of search results adds roughly 3 seconds before
Buddy can answer.
"""

import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import urlparse

import httpx

SCHEMAS = [
    {"type": "function", "function": {
        "name": "web_search",
        "description": "Search the web for facts, definitions, people, places or anything you are not sure of.",
        "parameters": {"type": "object", "required": ["query"], "properties": {
            "query": {"type": "string", "description": "Short search query"}}}}},
    {"type": "function", "function": {
        "name": "news",
        "description": "Find news from the past week: current events, sports results, releases, anything recent.",
        "parameters": {"type": "object", "required": ["query"], "properties": {
            "query": {"type": "string", "description": "Short news search query"}}}}},
    {"type": "function", "function": {
        "name": "read_page",
        "description": "Read the main text of a web page found by web_search or news, when the snippet is not enough.",
        "parameters": {"type": "object", "required": ["url"], "properties": {
            "url": {"type": "string", "description": "The page number shown in the search results, e.g. 2"}}}}},
    {"type": "function", "function": {
        "name": "get_weather",
        "description": "Weather now and the forecast for the next few days.",
        "parameters": {"type": "object", "required": [], "properties": {
            "place": {"type": "string", "description": "City name. Leave empty for the user's home city."},
            "day": {"type": "string", "description": "today, tomorrow, a weekday name, or YYYY-MM-DD"}}}}},
    {"type": "function", "function": {
        "name": "get_time",
        "description": "The current time and date in another city or country (time zones). "
                       "Use this for any 'what time is it in ...' question, never get_weather.",
        "parameters": {"type": "object", "required": ["place"], "properties": {
            "place": {"type": "string", "description": "City or country IN ENGLISH, even if the user "
                      "asked in Chinese (东京 -> Tokyo), e.g. London, New York, America, Japan"}}}}},
    {"type": "function", "function": {
        "name": "use_camera",
        "description": "Look through your camera (your eyes) to see what is in front of you right now. "
                       "Use it when asked what you can see, what someone is holding, wearing or showing you, "
                       "or to look at something. Not for facts about the world: that is web_search.",
        "parameters": {"type": "object", "required": [], "properties": {
            "question": {"type": "string", "description": "What to find out from the picture"}}}}},
    {"type": "function", "function": {
        "name": "get_price",
        "description": "Live price of a stock, market index, commodity, cryptocurrency or exchange rate. "
                       "Use this for any price question instead of web_search.",
        "parameters": {"type": "object", "required": ["symbol"], "properties": {
            "symbol": {"type": "string", "description":
                       "Yahoo Finance ticker (AAPL, NVDA, TSLA, 0700.HK, 600519.SS) or a common name: "
                       "nasdaq, nasdaq 100, s&p 500, dow, gold, silver, oil, bitcoin, ethereum, usd/cny"}}}}},
]

NO_CAMERA = ("Your camera isn't available right now. Tell the user, in your own words, that you "
             "can't see at the moment. Do not guess what is in front of you.")

# Everyday names for prices -> Yahoo Finance tickers. Yahoo's own name search is
# unreachable from this connection, so common ones are listed here.
PRICE_NAMES = {
    "nasdaq": "^IXIC", "nasdaq composite": "^IXIC", "nasdaq 100": "^NDX", "nasdaq-100": "^NDX",
    "s&p 500": "^GSPC", "s&p": "^GSPC", "sp500": "^GSPC", "dow": "^DJI", "dow jones": "^DJI",
    "ftse": "^FTSE", "ftse 100": "^FTSE", "nikkei": "^N225", "hang seng": "^HSI", "shanghai": "000001.SS",
    "gold": "GC=F", "silver": "SI=F", "oil": "CL=F", "crude oil": "CL=F", "brent": "BZ=F",
    "bitcoin": "BTC-USD", "btc": "BTC-USD", "ethereum": "ETH-USD", "eth": "ETH-USD",
    "usd/cny": "CNY=X", "usd to cny": "CNY=X", "usd/rmb": "CNY=X", "dollar to yuan": "CNY=X",
    "eur/usd": "EURUSD=X", "gbp/usd": "GBPUSD=X", "usd/jpy": "JPY=X", "usd/zar": "ZAR=X",
}

# Countries spanning several time zones: give the main ones rather than one guess.
# (Kaylum asked "What is the time right now in America?" and got New York's weather.)
MULTI_ZONE = {
    "america": "usa", "usa": "usa", "us": "usa", "u.s.": "usa", "the us": "usa", "the usa": "usa",
    "united states": "usa", "the united states": "usa", "the states": "usa", "美国": "usa",
    "canada": "canada", "加拿大": "canada", "australia": "australia", "澳大利亚": "australia",
    "russia": "russia", "俄罗斯": "russia", "brazil": "brazil", "巴西": "brazil",
    "mexico": "mexico", "墨西哥": "mexico", "indonesia": "indonesia",
}
ZONES = {
    "usa": [("New York (Eastern)", "America/New_York"), ("Chicago (Central)", "America/Chicago"),
            ("Denver (Mountain)", "America/Denver"), ("Los Angeles (Pacific)", "America/Los_Angeles")],
    "canada": [("Toronto", "America/Toronto"), ("Vancouver", "America/Vancouver")],
    "australia": [("Sydney", "Australia/Sydney"), ("Perth", "Australia/Perth")],
    "russia": [("Moscow", "Europe/Moscow"), ("Vladivostok", "Asia/Vladivostok")],
    "brazil": [("São Paulo", "America/Sao_Paulo"), ("Manaus", "America/Manaus")],
    "mexico": [("Mexico City", "America/Mexico_City"), ("Tijuana", "America/Tijuana")],
    "indonesia": [("Jakarta", "Asia/Jakarta"), ("Bali", "Asia/Makassar")],
}

# Open-Meteo weather codes, in words.
WEATHER_WORDS = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "freezing fog",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers",
    81: "showers", 82: "heavy showers", 85: "snow showers", 86: "heavy snow showers",
    95: "thunderstorms", 96: "thunderstorms with hail", 99: "thunderstorms with hail",
}


class Tools:
    def __init__(self, cfg: dict):
        t = cfg.get("tools", {})
        self.home_city = t.get("home_city") or ""
        self.results = t.get("search_results", 3)
        self.page_chars = t.get("page_chars", 1500)
        # Web requests use the system proxy (the VPN) like a browser would.
        self.pages: dict[str, str] = {}  # Page number -> web address, from the last searches.
        # Takes a photo and returns the JPEG; raises CameraError if it can't. The XIAO bridge
        # plugs this in (bridge.snapshot). None on the laptop alone: no camera there.
        self.camera = None
        self.http = httpx.Client(timeout=12, follow_redirects=True,
                                 headers={"User-Agent": "Mozilla/5.0 (desk-buddy)"})

    def run(self, name: str, args: dict) -> str:
        try:
            if name == "web_search":
                return self.web_search(**args)
            if name == "news":
                return self.news(**args)
            if name == "read_page":
                return self.read_page(**args)
            if name == "get_weather":
                return self.get_weather(**args)
            if name == "get_price":
                return self.get_price(**args)
            if name == "get_time":
                return self.get_time(**args)
            if name == "use_camera":
                # Brain.reply handles a working camera itself (the picture goes straight to the
                # model). Reaching here means there was no camera or it failed.
                return NO_CAMERA
            return f"There is no tool called {name}."
        except Exception as e:
            return f"The {name} tool failed: {type(e).__name__}: {str(e)[:150]}"

    # ---- Prices (Yahoo Finance's free chart service, no account needed) ----
    def get_price(self, symbol: str) -> str:
        key = " ".join(symbol.lower().replace("price", "").split())
        ticker = PRICE_NAMES.get(key, symbol.strip().upper())
        # Yahoo is reachable only some of the time through the VPN (and blocked without it),
        # so try both of its servers briefly. A web-search fallback was tried and dropped:
        # it rarely had the number and could take 30+ seconds.
        result, unknown = None, False
        for host in ("query1", "query2"):
            try:
                r = self.http.get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{ticker}",
                                  params={"range": "1d", "interval": "1d"}, timeout=5)
                result = (r.json().get("chart") or {}).get("result")
                unknown = r.status_code == 404
                if result or unknown:
                    break
            except (httpx.HTTPError, ValueError):
                continue
        if not result:
            if unknown:
                return f"No price found for '{symbol}'. Try its exact ticker symbol."
            return ("The live price service didn't respond. Tell the user you couldn't get the "
                    "live price right now and suggest asking again in a minute. Do not guess a price.")
        m = result[0]["meta"]
        price, prev = m.get("regularMarketPrice"), m.get("chartPreviousClose")
        name = m.get("shortName") or m.get("longName") or ticker
        when = datetime.fromtimestamp(m["regularMarketTime"]).strftime("%d %b %H:%M") \
            if m.get("regularMarketTime") else "unknown time"
        out = f"{name} ({ticker}): {price:,.2f} {m.get('currency', '')}, as of {when} (laptop's local time)"
        if prev:
            change = price - prev
            way = "up" if change >= 0 else "down"
            out += f"; {way} {abs(change):,.2f} ({abs(change) / prev:.2%}) from the previous close of {prev:,.2f}"
        return out + ". Source: Yahoo Finance."

    # ---- Search ----
    # Fastest sources first, measured from this connection (5 Dec 2026). "auto" lets the
    # library try several more; it is slower, so it is the fallback.
    SOURCES = {"text": ("google", "auto"), "news": ("yahoo", "auto")}
    SEARCH_BUDGET_S = 12  # Stop trying new sources after this long.

    def _search(self, kind: str, query: str, **kwargs) -> list[dict]:
        """The free search sources fail now and then from this connection, so try a few."""
        import time

        from ddgs import DDGS
        from ddgs.exceptions import DDGSException

        start = time.perf_counter()
        for backend in self.SOURCES[kind]:
            if time.perf_counter() - start > self.SEARCH_BUDGET_S:
                break
            try:
                hits = getattr(DDGS(timeout=6), kind)(query, max_results=self.results,
                                                      backend=backend, **kwargs)
                if hits:
                    return hits
            except DDGSException:
                continue
        return []

    def web_search(self, query: str) -> str:
        return self._format_hits(self._search("text", query), "href") or "No results."

    def news(self, query: str) -> str:
        hits = self._search("news", query, timelimit="w")
        return self._format_hits(hits, "url", dated=True) or "No news found from the past week."

    def read_page(self, url: str) -> str:
        import trafilatura

        url = self.pages.get(str(url).strip().strip("[]# ").removeprefix("page").strip(), str(url))
        if not url.startswith(("http://", "https://")):
            return "Unknown page number. Use a page number from the latest search results."
        html = self.http.get(url).text
        text = trafilatura.extract(html, include_comments=False, include_tables=False) or ""
        text = " ".join(text.split())
        if not text:
            return "Could not read any text on that page."
        return text[: self.page_chars] + (" ..." if len(text) > self.page_chars else "")

    def _format_hits(self, hits: list[dict], url_key: str, dated: bool = False) -> str:
        # Web addresses are long and slow for the model to read, so each result gets a short
        # page number instead; read_page turns the number back into the address.
        lines = []
        for h in hits:
            url = h.get(url_key) or ""
            n = str(len(self.pages) + 1)
            self.pages[n] = url
            body = " ".join((h.get("body") or "").split())[:180]
            site = urlparse(url).netloc.removeprefix("www.")
            when = _when(h) if dated else ""
            lines.append(f"- page {n}: {h.get('title', '').strip()} ({when}{site}): {body}")
        return "\n".join(lines)

    # ---- Places (Open-Meteo's geocoding, no account needed) ----
    def _find_place(self, place: str) -> dict | None:
        """Look a place up by name: coordinates, country and time zone."""
        # Chinese names (北京) are only found when searching in Chinese. Several places often
        # share a name, so take the one with the most people (the big city, not a village).
        lang = "zh" if re.search(r"[㐀-鿿]", place) else "en"
        found = self.http.get("https://geocoding-api.open-meteo.com/v1/search",
                              params={"name": place, "count": 5, "language": lang}).json().get("results")
        return max(found, key=lambda r: r.get("population") or 0) if found else None

    # ---- Time in other places (time zones from the laptop's own clock) ----
    def get_time(self, place: str = "") -> str:
        from zoneinfo import ZoneInfo

        here = datetime.now().astimezone()
        place = (place or "").strip()
        if not place:
            return f"Here it is {here:%H:%M} ({_twelve(here)}) on {here:%A %d %B}."
        zones = ZONES.get(MULTI_ZONE.get(place.lower().strip(" ?.")))
        if zones is None:
            g = self._find_place(place)
            if not g or not g.get("timezone"):
                return f"Could not find a place called {place}."
            where = ", ".join(p for p in (g["name"], g.get("country")) if p)
            zones = [(where, g["timezone"])]
        lines = []
        for where, tz in zones:
            t = datetime.now(ZoneInfo(tz))
            gap = (t.utcoffset() - here.utcoffset()).total_seconds() / 3600
            unit = "hour" if abs(gap) == 1 else "hours"
            rel = ("the same time as here" if gap == 0 else
                   f"{abs(gap):g} {unit} {'ahead of' if gap > 0 else 'behind'} here")
            lines.append(f"{where}: {t:%H:%M} ({_twelve(t)}) on {t:%A %d %B}, {rel}.")
        return "\n".join(lines)

    # ---- Weather (Open-Meteo, no account needed) ----
    def get_weather(self, place: str = "", day: str = "today") -> str:
        place = (place or self.home_city).strip()
        if not place:
            return "No place given and no home city is set. Ask which city."
        g = self._find_place(place)
        if not g:
            return f"Could not find a place called {place}."
        fc = self.http.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": g["latitude"], "longitude": g["longitude"], "timezone": "auto", "forecast_days": 7,
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        }).json()
        where = ", ".join(p for p in (g["name"], g.get("admin1"), g.get("country")) if p)
        target = _parse_day(day, date.fromisoformat(fc["daily"]["time"][0]))
        d = fc["daily"]
        if target.isoformat() not in d["time"]:
            return f"{where}: no forecast for {target:%A %d %B}; only the next 7 days are available."
        i = d["time"].index(target.isoformat())
        out = (f"{where}, {target:%A %d %B}: {WEATHER_WORDS.get(d['weather_code'][i], 'mixed weather')}, "
               f"high {d['temperature_2m_max'][i]:.0f}°C, low {d['temperature_2m_min'][i]:.0f}°C, "
               f"chance of rain {d['precipitation_probability_max'][i]}%.")
        if i == 0:
            c = fc["current"]
            out += (f" Right now: {c['temperature_2m']:.0f}°C, "
                    f"{WEATHER_WORDS.get(c['weather_code'], 'mixed')}, wind {c['wind_speed_10m']:.0f} km/h.")
        return out


def _twelve(t: datetime) -> str:
    """5:57 am style."""
    return f"{t.hour % 12 or 12}:{t:%M} {'am' if t.hour < 12 else 'pm'}"


def _when(h: dict) -> str:
    try:
        return datetime.fromisoformat(h["date"].replace("Z", "+00:00")).strftime("%d %b") + ", "
    except (KeyError, ValueError, AttributeError):
        return ""


def _parse_day(day: str, today: date) -> date:
    """Understands today, tomorrow, 明天, a weekday, YYYY-MM-DD, or "Sunday 06 December"."""
    day = (day or "today").strip().lower()
    iso = re.search(r"\d{4}-\d{2}-\d{2}", day)
    if iso:
        try:
            return date.fromisoformat(iso.group())
        except ValueError:
            pass
    months = ["january", "february", "march", "april", "may", "june", "july", "august",
              "september", "october", "november", "december"]
    m = re.search(r"(\d{1,2})\s*(?:st|nd|rd|th)?\s+(" + "|".join(months) + r")", day)
    if m:
        try:
            d = date(today.year, months.index(m.group(2)) + 1, int(m.group(1)))
            return d if d >= today else d.replace(year=today.year + 1)
        except ValueError:
            pass
    if "day after tomorrow" in day or "后天" in day:
        return today + timedelta(days=2)
    if "tomorrow" in day or "明天" in day:
        return today + timedelta(days=1)
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    for i, name in enumerate(days):
        if name in day:
            return today + timedelta(days=(i - today.weekday()) % 7)
    return today


def describe_call(name: str, args: dict) -> str:
    return f"{name}({json.dumps(args, ensure_ascii=False)})"
