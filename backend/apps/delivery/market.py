"""Market mapping: how far each site is from the buyers that could take its material, whether the area generates enough
to live on, and what each site must collect to break even. Estimates only: distances are straight-line x a road factor."""
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt

from apps.core import validate as cv

DEFAULT_ROAD_FACTOR, DEFAULT_NEAR, DEFAULT_FAR = Decimal("1.3"), 30, 100
# Scenario lists used until the engagement enters its own. They are test points, not findings.
DEFAULT_CAPTURE, DEFAULT_LOADS = ["1", "2.5", "5"], [250, 500, 1000, 1500]
D = Decimal


def hub_sites(eng):
    """The places the market is mapped from: a programme's registered sites, or an enterprise's own site or sites."""
    from .services import is_programme

    return list(eng.programme_sites.all()) if is_programme(eng) else list(eng.sites.all())


def _nums(v, field, lo, hi, maxn, whole=False):
    """A list of numbers from a list or a comma-separated string: validated, unique, ascending."""
    if v in (None, "", []):
        return []
    items = v if isinstance(v, list) else str(v).replace(";", ",").split(",")
    out = []
    for it in items:
        if str(it).strip() == "":
            continue
        n = cv.decimal(str(it).strip(), field, lo=lo, hi=hi)
        if whole and n != n.to_integral_value():
            cv.fail(field, "Use whole numbers.")
        out.append(n)
    if len(out) > maxn:
        cv.fail(field, f"At most {maxn} values.")
    out = sorted(set(out))
    return [str(int(n)) if whole else format(n.normalize(), "f") for n in out]


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = radians(lat1), radians(lat2)
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 6371.0088 * 2 * asin(sqrt(a))


def road_km(lat1, lon1, lat2, lon2, factor):
    return haversine_km(lat1, lon1, lat2, lon2) * float(factor)


def model_dict(m):
    if m is None:
        return {"road_factor": str(DEFAULT_ROAD_FACTOR), "near_km": DEFAULT_NEAR, "far_km": DEFAULT_FAR, "capture_pct": None, "price_per_kg": None,
                "target_income_monthly": None, "operating_cost_monthly": None, "price_source": "", "note": "", "saved": False,
                "cost_per_km": None, "trips_per_month": None, "purchase_price_per_kg": None, "target_volume_kg_monthly": None,
                "capture_scenarios": DEFAULT_CAPTURE, "price_points": [], "load_sizes": [str(n) for n in DEFAULT_LOADS]}
    d = {k: getattr(m, k) for k in ("road_factor", "capture_pct", "price_per_kg", "target_income_monthly", "operating_cost_monthly",
                                    "cost_per_km", "trips_per_month", "purchase_price_per_kg", "target_volume_kg_monthly")}
    return {**{k: (None if v is None else str(v)) for k, v in d.items()}, "near_km": m.near_km, "far_km": m.far_km,
            "price_source": m.price_source, "note": m.note, "saved": True,
            "capture_scenarios": list(m.capture_scenarios or DEFAULT_CAPTURE), "price_points": list(m.price_points or []),
            "load_sizes": list(m.load_sizes or [str(n) for n in DEFAULT_LOADS])}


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
    for f, hi in (("cost_per_km", "9999"), ("purchase_price_per_kg", "999999"), ("target_volume_kg_monthly", "99999999")):
        if f in data:
            setattr(m, f, cv.decimal(data[f], f, hi=Decimal(hi)))
    if "trips_per_month" in data:
        m.trips_per_month = cv.decimal(data["trips_per_month"], "trips_per_month", hi=Decimal("1000"))
    if "capture_scenarios" in data:
        m.capture_scenarios = _nums(data["capture_scenarios"], "capture_scenarios", D(0), D(100), 6)
    if "price_points" in data:
        m.price_points = _nums(data["price_points"], "price_points", D(0), D(999999), 6)
    if "load_sizes" in data:
        m.load_sizes = _nums(data["load_sizes"], "load_sizes", D(1), D(1000000), 8, whole=True)
    for f, n in (("price_source", 300), ("note", 4000)):
        if f in data:
            setattr(m, f, cv.text(data[f], f, n))
    return m


def _f(x, nd=2):
    return None if x is None else round(float(x), nd)


def area_context(area):
    """What the area's people figures say, with the one derived number: material generated per person. None when no figure is entered."""
    if area is None or (area.population is None and area.households is None and area.poverty_pct is None):
        return None
    per_person = (round(float(area.tonnes_per_year) * 1000 / area.population, 2) if area.population else None)
    return {"area": area.name, "population": area.population, "households": area.households,
            "persons_per_household": round(area.population / area.households, 1) if area.population and area.households else None,
            "poverty_pct": None if area.poverty_pct is None else float(area.poverty_pct), "source": area.context_source,
            "kg_per_person_year": per_person, "tonnes_per_year": float(area.tonnes_per_year)}


def hub_economics(r, area, cfg):
    """What one site's market looks like in rand and kilograms: capture scenarios by price, the cost of a trip by load,
    and the monthly load that covers the costs entered. Arithmetic on the entered assumptions only: a figure that
    needs an input that is blank is left out, never estimated."""
    price = D(cfg["price_per_kg"]) if cfg["price_per_kg"] else None
    purchase = D(cfg["purchase_price_per_kg"] or 0)
    rate = D(cfg["cost_per_km"]) if cfg["cost_per_km"] else None
    trips = D(cfg["trips_per_month"]) if cfg["trips_per_month"] else D(1)
    prices = [D(p) for p in cfg["price_points"]] or ([price] if price else [])
    out = {"km": r["km"], "trip_cost": None, "loads": [], "supply": [], "break_even": [], "base_break_even_kg": None, "ratio": None,
           "includes_transport": False, "ambition": None,
           "generation_t_year": None if area is None else _f(area.tonnes_per_year), "generation_basis": "" if area is None else area.basis}
    trip = None
    if rate is not None and r["km"] is not None:
        trip = D(r["km"]) * 2 * rate  # a round trip
        out["trip_cost"] = _f(trip)
        out["loads"] = [{"kg": int(k), "per_kg": _f(trip / D(k))} for k in cfg["load_sizes"]]
    if area is not None:
        for pct in cfg["capture_scenarios"]:
            t_year = area.tonnes_per_year * D(pct) / 100
            t_month = t_year / 12
            out["supply"].append({"pct": float(D(pct)), "tonnes_year": _f(t_year), "tonnes_month": _f(t_month),
                                  "gross": [{"price": _f(p), "amount": _f(t_month * 1000 * p, 0)} for p in prices]})
    base = D(cfg["target_income_monthly"] or 0) + D(cfg["operating_cost_monthly"] or 0)
    fixed = base + (trip * trips if trip is not None else 0)
    out["includes_transport"] = trip is not None
    if fixed > 0:
        for p in prices:
            margin = p - purchase
            out["break_even"].append({"price": _f(p), "kg": _f(fixed / margin, 0) if margin > 0 else None})
        if price is not None and price - purchase > 0:
            out["base_break_even_kg"] = _f(fixed / (price - purchase), 0)
            cap = D(cfg["capture_pct"]) if cfg["capture_pct"] else None
            if area is not None and cap is not None and out["base_break_even_kg"]:
                kg = area.tonnes_per_year * cap / 100 / 12 * 1000
                out["ratio"] = _f(kg / D(str(out["base_break_even_kg"])), 1)
    if cfg["target_income_monthly"] and cfg["target_volume_kg_monthly"] and D(cfg["target_volume_kg_monthly"]) > 0:
        implied = D(cfg["target_income_monthly"]) / D(cfg["target_volume_kg_monthly"])
        out["ambition"] = {"implied_price": _f(implied), "reference_price": _f(price),
                           "times_reference": None if not price else _f(implied / price, 1),
                           "kg_needed": None if not price else _f(D(cfg["target_income_monthly"]) / price, 0)}
    return out


def market_map(eng, today=None):
    """Distances, supply, break-even and hub economics for a programme's sites, or for an enterprise's own site. None when there are none."""
    from .models import Buyer, MarketModel, SupplyArea
    from .services import is_programme

    sites = hub_sites(eng)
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
        r["context"] = area_context(area)
        r["economics"] = hub_economics(r, area, cfg)
        rows.append(r)
    counts = {k: sum(r["band"] == k for r in rows) for k in ("near", "mid", "far", "no_buyer", "not_located")}
    kinds = dict(Buyer.KINDS)
    by_district = {}
    for b in buyers:
        row = by_district.setdefault(b.district or "Unassigned", {"district": b.district or "Unassigned", **{k: 0 for k in kinds}})
        row[b.kind] += 1
    grades = {g: sum(1 for x in sites if x.geocode_grade == g) for g in ("A", "B", "C")}
    return {"scope": "programme" if is_programme(eng) else "hub", "model": cfg, "near_km": near, "far_km": far, "rows": rows, "counts": counts, "need_t_month": None if need is None else round(need, 2),
            "enough_supply": sum(1 for r in rows if r["enough_supply"] is True), "supply_tested": sum(1 for r in rows if r["enough_supply"] is not None),
            "buyers": {"total": len(buyers), "located": len(located_buyers), "specialist": len(specialist),
                       "unsourced": sum(1 for b in buyers if not b.source), "by_district": sorted(by_district.values(), key=lambda t: t["district"]),
                       "kinds": [{"code": c, "label": n} for c, n in Buyer.KINDS]},
            "geocode": {"grades": grades, "ungraded": sum(1 for x in sites if x.lat is not None and not x.geocode_grade)},
            "limits": ["Distances are straight-line distance multiplied by the road factor; they are estimates, not routed journeys.",
                       "A search for buyers can miss informal buyers.",
                       "Site positions graded B or C are approximate (a village or the nearest town)."]}
