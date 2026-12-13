"""Market mapping: site positions, buyers, distance bands, supply and break-even."""
from apps.assessments.models import Snapshot
from apps.delivery.market import haversine_km
from tests.conftest import api
from tests.test_assessments import _approve
from tests.test_programme import mk, u


def test_haversine_is_close_to_a_known_distance():
    assert abs(haversine_km(-26.2041, 28.0473, -25.7479, 28.2293) - 54) < 3  # Johannesburg to Pretoria


def _site(a, e, name, lat, lon, **kw):
    r = a.post(u(e, "programme-sites/"), {"name": name, "district": "D1", "lat": lat, "lon": lon, "geocode_grade": "B", **kw}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def test_distance_bands_use_specialist_buyers_and_the_configured_limits(world):
    e = mk(world).json()
    a = api(world.assessor)
    near = _site(a, e, "Near", -25.75, 28.23)
    mid = _site(a, e, "Mid", -26.20, 28.05)
    far = _site(a, e, "Far", -33.9, 18.4)
    _site(a, e, "Nowhere", None, None)
    assert a.get(u(e, "market/")).json()["map"]["counts"]["no_buyer"] == 3  # no buyer recorded yet
    assert a.post(u(e, "market/buyers/"), {"name": "Scrap yard", "kind": "buy_back", "lat": -25.75, "lon": 28.23}, format="json").status_code == 201
    r = a.post(u(e, "market/buyers/"), {"name": "E-waste Co", "kind": "specialist", "lat": -25.74, "lon": 28.24, "source": "Search, Dec 2026"}, format="json")
    assert r.status_code == 201, r.content
    m = a.get(u(e, "market/")).json()["map"]
    by = {x["name"]: x for x in m["rows"]}
    assert by["Near"]["band"] == "near" and by["Near"]["km"] <= 5
    assert by["Mid"]["band"] == "mid" and by["Far"]["band"] == "far" and by["Nowhere"]["band"] == "not_located"
    assert m["counts"] == {"near": 1, "mid": 1, "far": 1, "no_buyer": 0, "not_located": 1}
    assert m["buyers"]["specialist"] == 1 and m["buyers"]["unsourced"] == 1
    r = a.put(u(e, "market/"), {"near_km": 70, "far_km": 90}, format="json")  # limits are configurable
    assert r.status_code == 200
    by = {x["name"]: x for x in a.get(u(e, "market/")).json()["map"]["rows"]}
    assert by["Mid"]["band"] in ("near", "mid")
    assert a.put(u(e, "market/"), {"near_km": 90, "far_km": 50}, format="json").status_code == 400
    assert a.patch(u(e, f"programme-sites/{near['id']}/"), {"lat": 95}, format="json").status_code == 400
    assert a.post(u(e, "market/buyers/"), {"name": "x", "lat": -25.0}, format="json").status_code == 400  # both coordinates or neither
    assert api(world.reviewer).post(u(e, "market/buyers/"), {"name": "x"}, format="json").status_code == 403


def test_supply_and_break_even_follow_the_assumptions(world):
    e = mk(world).json()
    a = api(world.assessor)
    _site(a, e, "S1", -25.75, 28.23, municipality="Alpha")
    _site(a, e, "S2", -26.2, 28.05, municipality="Beta")
    a.post(u(e, "market/supply/"), {"name": "alpha", "tonnes_per_year": "9000", "basis": "Model"}, format="json")
    a.post(u(e, "market/supply/"), {"name": "Beta", "tonnes_per_year": "100"}, format="json")
    assert a.post(u(e, "market/supply/"), {"name": "x"}, format="json").status_code == 400
    a.put(u(e, "market/"), {"capture_pct": "2.5", "price_per_kg": "4.50", "target_income_monthly": "6000", "price_source": "Pilot price"}, format="json")
    m = a.get(u(e, "market/")).json()["map"]
    assert m["need_t_month"] == round(6000 / 4.5 / 1000, 2) == 1.33
    by = {x["name"]: x for x in m["rows"]}
    assert by["S1"]["supply_t_month"] == 18.75 and by["S1"]["enough_supply"] is True  # 9000 t x 2.5% / 12
    assert by["S2"]["enough_supply"] is False and m["enough_supply"] == 1 and m["supply_tested"] == 2


def test_market_reaches_snapshot_and_report(world):
    from apps.methodology.models import Indicator
    from apps.reports import builder
    e = mk(world).json()
    a = api(world.assessor)
    for ind in Indicator.objects.filter(version__code=e["methodology"]):
        a.put(u(e, f"responses/{ind.code}/"), {"score": 2, "grade": "B", "target": 3, "rationale": "t"}, format="json")
    _site(a, e, "Near", -25.75, 28.23)
    a.post(u(e, "market/buyers/"), {"name": "E-waste Co", "kind": "specialist", "lat": -25.74, "lon": 28.24, "district": "D1"}, format="json")
    assert _approve(world, e["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=e["id"]).latest("id").data
    assert data["market"]["counts"]["near"] == 1
    heads = [b["text"] for b in builder.full_report(data, False).blocks if b["t"] in ("h1", "h2")]
    assert "Market mapping" in heads
    builder.full_report({k: v for k, v in data.items() if k not in ("market", "market_buyers")}, False)  # older snapshots still render


def test_programme_report_prints_each_areas_context_once(world):
    from apps.reports import builder
    e = mk(world).json()
    a = api(world.assessor)
    _site(a, e, "S1", -25.75, 28.23, municipality="Alpha")
    _site(a, e, "S2", -25.8, 28.2, municipality="Alpha")
    a.post(u(e, "market/supply/"), {"name": "Alpha", "tonnes_per_year": "1000", "population": 100000, "poverty_pct": "40", "context_source": "Census 2022"}, format="json")
    a.put(u(e, "market/"), {"capture_pct": "2.5", "price_per_kg": "4.5", "target_income_monthly": "6000"}, format="json")
    data = {"market": a.get(u(e, "market/")).json()["map"], "engagement": {"reference": "x", "client": "c"}}
    from apps.reports.builder import Doc
    doc = Doc("t", "c", data, False)
    builder.market_section(doc, data)
    text = " ".join(str(b.get("text", "")) for b in doc.blocks)
    assert text.count("100,000 people") == 1 and "10 kg per person a year" in text
