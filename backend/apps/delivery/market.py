"""Market mapping: how far each site is from the buyers that could take its material, whether the area generates enough
to live on, and what each site must collect to break even. Estimates only: distances are straight-line x a road factor."""
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt

from apps.core import validate as cv

DEFAULT_ROAD_FACTOR, DEFAULT_NEAR, DEFAULT_FAR = Decimal("1.3"), 30, 100


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 6371.0088 * 2 * asin(sqrt(a))


def road_km(lat1, lon1, lat2, lon2, factor):
    return haversine_km(lat1, lon1, lat2, lon2) * float(factor)


def model_dict(m):
    if m is None:
        return {"road_factor": str(DEFAULT_ROAD_FACTOR), "near_km": DEFAULT_NEAR, "far_km": DEFAULT_FAR, "capture_pct": None, "price_per_kg": None,
                "target_income_monthly": None, "operating_cost_monthly": None, "price_source": "", "note": "", "saved": False}
    d = {k: getattr(m, k) for k in ("road_factor", "capture_pct", "price_per_kg", "target_income_monthly", "operating_cost_monthly")}
    return {**{k: (None if v is None else str(v)) for k, v in d.items()}, "near_km": m.near_km, "far_km": m.far_km,
            "price_source": m.price_source, "note": m.note, "saved": True}


def clean_model(data, m):
    if "road_factor" in data:
        f = cv.decimal(data["road_factor"], "road_factor", lo=Decimal("1"), hi=Decimal("3"))
        if f is None:
            cv.fail("road_factor", "Enter a factor between 1 and 3.")
        m.road_factor = f.quantize(Decimal("0.01"))
    for f in ("near_km", "far_km"):
        if f in data:
            setattr(m, f, cv.integer(data[f], f, 1, 5000, blank_ok=False))
    if m.near_km >= m.far_km:
        cv.fail("far_km", "The far limit must be greater than the near limit.")
    if "capture_pct" in data:
        m.capture_pct = cv.decimal(data["capture_pct"], "capture_pct", hi=Decimal("100"))
    for f in ("price_per_kg", "target_income_monthly", "operating_cost_monthly"):
        if f in data:
            setattr(m, f, cv.decimal(data[f], f, hi=Decimal("99999999")))
    for f, n in (("price_source", 300), ("note", 4000)):
        if f in data:
            setattr(m, f, cv.text(data[f], f, n))
    return m


def market_map(eng, today=None):
    """Distances, supply and break-even for a programme's sites. None when there are no sites."""
    from .models import Buyer, MarketModel, SupplyArea

    sites = list(eng.programme_sites.all())
    if not sites:
        return None
    mm = MarketModel.objects.filter(engagement=eng).first()
    cfg = model_dict(mm)
    factor, near, far = Decimal(cfg["road_factor"]), cfg["near_km"], cfg["far_km"]
    buyers = list(Buyer.objects.filter(engagement=eng))
    located_buyers = [b for b in buyers if b.lat is not None and b.lon is not None]
    specialist = [b for b in located_buyers if b.kind == "specialist"]
    areas = {a.name.strip().lower(): a for a in SupplyArea.objects.filter(engagement=eng)}

    price, cap = (Decimal(cfg["price_per_kg"]) if cfg["price_per_kg"] else None), (Decimal(cfg["capture_pct"]) if cfg["capture_pct"] else None)
    need = None
    if price and (cfg["target_income_monthly"] or cfg["operating_cost_monthly"]):
        goal = Decimal(cfg["target_income_monthly"] or 0) + Decimal(cfg["operating_cost_monthly"] or 0)
        need = float(goal / price / 1000)  # tonnes a month to cover the target income and running costs at that price

    rows = []
    for x in sites:
        r = {"id": x.pk, "name": x.name, "district": x.district, "municipality": x.municipality, "lat": x.lat, "lon": x.lon,
             "grade": x.geocode_grade, "located": x.lat is not None and x.lon is not None, "nearest": None, "km": None, "band": "not_located",
             "nearest_any": None, "km_any": None, "supply_t_month": None, "need_t_month": need, "enough_supply": None}
        if r["located"]:
            if specialist:
                d, i = min((road_km(x.lat, x.lon, b.lat, b.lon, factor), i) for i, b in enumerate(specialist))
                r["nearest"], r["km"] = specialist[i].name, round(d)
                r["band"] = "near" if d <= near else "mid" if d <= far else "far"
            else:
                r["band"] = "no_buyer"
            if located_buyers:
                d, i = min((road_km(x.lat, x.lon, b.lat, b.lon, factor), i) for i, b in enumerate(located_buyers))
                r["nearest_any"], r["km_any"] = located_buyers[i].name, round(d)
        area = areas.get((x.municipality or "").strip().lower())
        if area is not None and cap is not None:
            r["supply_t_month"] = round(float(area.tonnes_per_year * cap / 100 / 12), 2)
            if need is not None:
                r["enough_supply"] = r["supply_t_month"] >= need
        rows.append(r)
    counts = {k: sum(r["band"] == k for r in rows) for k in ("near", "mid", "far", "no_buyer", "not_located")}
    kinds = dict(Buyer.KINDS)
    by_district = {}
    for b in buyers:
        row = by_district.setdefault(b.district or "Unassigned", {"district": b.district or "Unassigned", **{k: 0 for k in kinds}})
        row[b.kind] += 1
    grades = {g: sum(1 for x in sites if x.geocode_grade == g) for g in ("A", "B", "C")}
    return {"model": cfg, "near_km": near, "far_km": far, "rows": rows, "counts": counts, "need_t_month": None if need is None else round(need, 2),
            "enough_supply": sum(1 for r in rows if r["enough_supply"] is True), "supply_tested": sum(1 for r in rows if r["enough_supply"] is not None),
            "buyers": {"total": len(buyers), "located": len(located_buyers), "specialist": len(specialist),
                       "unsourced": sum(1 for b in buyers if not b.source), "by_district": sorted(by_district.values(), key=lambda t: t["district"]),
                       "kinds": [{"code": c, "label": n} for c, n in Buyer.KINDS]},
            "geocode": {"grades": grades, "ungraded": sum(1 for x in sites if x.lat is not None and not x.geocode_grade)},
            "limits": ["Distances are straight-line distance multiplied by the road factor; they are estimates, not routed journeys.",
                       "A search for buyers can miss informal buyers.",
                       "Site positions graded B or C are approximate (a village or the nearest town)."]}
