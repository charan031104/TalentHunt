"""Dated public reference rates. No job or user data leaves the app."""
from datetime import datetime, timezone
import math
from xml.etree import ElementTree
import httpx

FEED = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"


def quote(native, target):
    if not target or native == target:
        return None
    try:
        response = httpx.get(FEED, timeout=5)
        response.raise_for_status()
        day = ElementTree.fromstring(response.content).find(".//*[@time]")
        if day is None:
            return None
        stamp = day.attrib["time"]
        age = datetime.now(timezone.utc).date() - datetime.fromisoformat(stamp).date()
        if not 0 <= age.days <= 7:
            return None
        rates = {row.attrib["currency"]: float(row.attrib["rate"]) for row in day}
        rates["EUR"] = 1.0
        rate = rates[target] / rates[native]
        if math.isfinite(rate) and rate > 0:
            return dict(native=native, target=target, date=stamp, rate=rate)
    except (httpx.HTTPError, ElementTree.ParseError, KeyError, ValueError, ArithmeticError):
        return None
