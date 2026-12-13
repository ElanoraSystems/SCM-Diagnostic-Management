"""Market and economics for a single hub: the same market module, fed from an enterprise's own site."""
from apps.assessments.models import Snapshot
from tests.conftest import api, score_all
from tests.test_assessments import _approve
from tests.test_programme import mk


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


KM27 = 27 / 111.19508  # degrees of latitude for 27 km at a road factor of 1


def _hub(a, eng):
    r = a.post(u(eng, "market/hub/"), {"name": "Kgapane hub", "municipality": "Greater Letaba", "district": "Mopani",
                                       "lat": -23.5, "lon": 30.0, "geocode_grade": "B"}, format="json")
    assert r.status_code == 201, r.content
    a.post(u(eng, "market/buyers/"), {"name": "Specialist", "kind": "specialist", "lat": -23.5 + KM27, "lon": 30.0, "source": "Search"}, format="json")
    a.post(u(eng, "market/supply/"), {"name": "greater letaba", "tonnes_per_year": "1653", "basis": "Municipal generation model"}, format="json")
    return r.json()


def test_hub_economics_work_through_the_entered_assumptions(world, eng):
    a = api(world.assessor)
    _hub(a, eng)
    assert a.put(u(eng, "market/"), {"road_factor": "1", "cost_per_km": "6", "trips_per_month": "1", "capture_pct": "2.5", "price_per_kg": "4.5",
                                     "target_income_monthly": "5890", "operating_cost_monthly": "1000", "load_sizes": "100, 500",
                                     "price_points": "2, 4.5, 8"}, format="json").status_code == 200
    m = a.get(u(eng, "market/")).json()["map"]
    assert m["scope"] == "hub" and len(m["rows"]) == 1
    r = m["rows"][0]
    e = r["economics"]
    assert r["km"] == 27 and e["trip_cost"] == 324.0 and e["includes_transport"]
    assert {x["kg"]: x["per_kg"] for x in e["loads"]} == {100: 3.24, 500: 0.65}
    assert e["base_break_even_kg"] == 1603.0  # (5890 + 1000 + 324) / 4.50
    cap = {x["pct"]: x for x in e["supply"]}
    assert cap[2.5]["tonnes_year"] == 41.33 and cap[2.5]["tonnes_month"] == 3.44
    assert [g["amount"] for g in cap[2.5]["gross"]] == [6888.0, 15497.0, 27550.0]  # at R2, R4.50 and R8
    assert [b["kg"] for b in e["break_even"]] == [3607.0, 1603.0, 902.0]
    assert e["ratio"] == 2.1
    # buying the material changes the break-even; the ambition check compares the income wanted with the volume wanted
    a.put(u(eng, "market/"), {"purchase_price_per_kg": "1", "target_volume_kg_monthly": "100", "target_income_monthly": "30000"}, format="json")
    e = a.get(u(eng, "market/")).json()["map"]["rows"][0]["economics"]
    assert e["base_break_even_kg"] == round((30000 + 1000 + 324) / 3.5)
    assert e["ambition"]["implied_price"] == 300.0 and e["ambition"]["times_reference"] == 66.7


def test_a_figure_needing_a_blank_input_is_left_out_not_guessed(world, eng):
    a = api(world.assessor)
    _hub(a, eng)
    e = a.get(u(eng, "market/")).json()["map"]["rows"][0]["economics"]
    assert e["trip_cost"] is None and e["loads"] == [] and e["break_even"] == [] and e["ratio"] is None and e["ambition"] is None
    assert [x["pct"] for x in e["supply"]] == [1.0, 2.5, 5.0] and e["supply"][0]["gross"] == []  # default scenarios, no price yet
    a.put(u(eng, "market/"), {"cost_per_km": "6"}, format="json")  # a rate but no distance to a buyer
    a.delete(u(eng, f"market/buyers/{a.get(u(eng, 'market/')).json()['buyers'][0]['id']}/"))
    e = a.get(u(eng, "market/")).json()["map"]["rows"][0]["economics"]
    assert e["trip_cost"] is None


def test_hub_inputs_are_validated_and_roles_respected(world, eng):
    a = api(world.assessor)
    hub = _hub(a, eng)
    for body in ({"cost_per_km": "-1"}, {"capture_scenarios": "1,2,3,4,5,6,7"}, {"capture_scenarios": "150"}, {"load_sizes": "10.5"},
                 {"price_points": "abc"}, {"trips_per_month": "-2"}):
        assert a.put(u(eng, "market/"), body, format="json").status_code == 400, body
    assert a.put(u(eng, "market/"), {"capture_scenarios": "5, 1, 1, 2.5"}, format="json").status_code == 200
    assert a.get(u(eng, "market/")).json()["model"]["capture_scenarios"] == ["1", "2.5", "5"]  # sorted and unique
    assert a.post(u(eng, "market/hub/"), {"name": "x", "lat": 95, "lon": 30}, format="json").status_code == 400
    assert a.post(u(eng, "market/hub/"), {"name": "x", "geocode_grade": "Z"}, format="json").status_code == 400
    assert a.patch(u(eng, f"market/hub/{hub['id']}/"), {"municipality": "Elsewhere"}, format="json").status_code == 200
    assert api(world.reviewer).post(u(eng, "market/hub/"), {"name": "y"}, format="json").status_code == 403
    assert a.delete(u(eng, f"market/hub/{hub['id']}/")).status_code == 204
    assert a.get(u(eng, "market/")).json()["map"] is None


def test_a_programme_keeps_its_sites_on_the_site_register(world):
    e = mk(world).json()
    assert api(world.assessor).post(u(e, "market/hub/"), {"name": "x"}, format="json").status_code == 400


def test_hub_market_reaches_the_snapshot_and_both_reports(world, eng):
    from apps.reports import builder
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    _hub(a, eng)
    a.put(u(eng, "market/"), {"road_factor": "1", "cost_per_km": "6", "capture_pct": "2.5", "price_per_kg": "4.5", "target_income_monthly": "5890",
                              "operating_cost_monthly": "1000"}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert data["market"]["scope"] == "hub"
    for build in (builder.full_report, builder.funder_brief):
        doc = build(data, False)
        heads = [b["text"] for b in doc.blocks if b["t"] in ("h1", "h2")]
        assert "Market and economics" in heads and "Kgapane hub (Greater Letaba)" in heads
        assert "scenarios, not forecasts" in " ".join(str(b) for b in doc.blocks)
        build({k: v for k, v in data.items() if k != "market"}, False)  # older snapshots still render


def test_municipal_context_is_validated_derived_and_reported(world, eng):
    from apps.reports import builder
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    _hub(a, eng)
    area = a.get(u(eng, "market/")).json()["supply"][0]
    url = u(eng, f"market/supply/{area['id']}/")
    assert a.get(u(eng, "market/")).json()["supply"][0]["context"] is None  # nothing entered, nothing shown
    for bad in ({"poverty_pct": "101"}, {"poverty_pct": "-1"}, {"population": "-5"}, {"population": "abc"}, {"population": 100, "households": 200}):
        assert a.patch(url, bad, format="json").status_code == 400, bad
    r = a.patch(url, {"population": 245000, "households": 61250, "poverty_pct": "63.4", "context_source": "Census 2022"}, format="json")
    assert r.status_code == 200, r.content
    c = r.json()["context"]
    assert c["persons_per_household"] == 4.0 and c["poverty_pct"] == 63.4 and c["kg_per_person_year"] == 6.75  # 1,653 t / 245,000 people
    assert api(world.reviewer).patch(url, {"population": 1}, format="json").status_code == 403
    a.put(u(eng, "market/"), {"capture_pct": "2.5", "price_per_kg": "4.5"}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert data["market"]["rows"][0]["context"]["population"] == 245000
    text = " ".join(str(b) for b in builder.full_report(data, False).blocks)
    assert "245,000 people" in text and "63.4% of people living in poverty" in text and "6.75 kg per person a year" in text and "Source: Census 2022." in text
    old = {**data, "market": {**data["market"], "rows": [{k: v for k, v in r.items() if k != "context"} for r in data["market"]["rows"]]}}
    builder.full_report(old, False)
