"""Spend and unit costs: lines in any currency, counts to divide by, honest limits."""
from decimal import Decimal as D

from apps.assessments.models import Snapshot
from tests.conftest import api, score_all
from tests.test_assessments import _approve
from tests.test_programme import mk


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


def line(a, eng, **kw):
    r = a.post(u(eng, "spend/lines/"), kw, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def test_lines_convert_currency_and_validate(world, eng):
    a = api(world.assessor)
    usd = line(a, eng, phase="spent", category="Activity", description="Equipment", currency="USD", amount_original="1000", fx_rate="16.22")
    assert D(usd["amount_zar"]) == D("16220.00")
    zar = line(a, eng, phase="spent", category="Indirect", description="Staff", amount_original="5000", fx_rate="99")
    assert D(zar["amount_zar"]) == D("5000.00") and zar["fx_rate"] is None  # rand needs no rate
    assert a.post(u(eng, "spend/lines/"), {"phase": "spent", "description": "x", "currency": "USD", "amount_original": "10"}, format="json").status_code == 400
    assert a.post(u(eng, "spend/lines/"), {"phase": "spent", "description": "x", "amount_original": "-5"}, format="json").status_code == 400
    assert a.post(u(eng, "spend/lines/"), {"phase": "later", "description": "x", "amount_original": "5"}, format="json").status_code == 400
    assert a.post(u(eng, "spend/lines/"), {"phase": "spent", "description": "x", "currency": "USD", "amount_original": "999999999999", "fx_rate": "999999"},
                  format="json").status_code == 400  # too large once converted
    p = a.patch(u(eng, f"spend/lines/{usd['id']}/"), {"fx_rate": "17"}, format="json").json()
    assert D(p["amount_zar"]) == D("17000.00")
    assert api(world.reviewer).post(u(eng, "spend/lines/"), {"phase": "spent", "description": "x", "amount_original": "1"}, format="json").status_code == 403
    assert a.delete(u(eng, f"spend/lines/{zar['id']}/")).status_code == 204


def test_summary_shares_burn_rate_unit_costs_and_quality(world, eng):
    a = api(world.assessor)
    assert a.get(u(eng, "spend/")).json()["summary"] is None
    line(a, eng, phase="budget", category="All", description="Approved grant", amount_original="2000000", source="Grant agreement")
    line(a, eng, phase="spent", category="Activity", description="Delivery", amount_original="600000", verified=True, source="Ledger")
    line(a, eng, phase="spent", category="Indirect", description="Staff and office", amount_original="400000", assumed=True)
    line(a, eng, phase="uncommitted", category="Contingency", description="Contingency", amount_original="500000")
    a.post(u(eng, "spend/bases/"), {"name": "Enterprises supported", "count": 20, "source": "Programme records"}, format="json")
    a.post(u(eng, "spend/bases/"), {"name": "Self-reported jobs", "count": 5, "source": "Grant close report"}, format="json")
    assert a.post(u(eng, "spend/bases/"), {"name": "bad", "count": 0}, format="json").status_code == 400
    sm = a.get(u(eng, "spend/")).json()["summary"]
    assert sm["burn_rate"] == 50.0 and {x["category"]: x["share"] for x in sm["shares"]} == {"Activity": 60.0, "Indirect": 40.0}
    ent = next(x for x in sm["unit_costs"] if x["basis"] == "Enterprises supported")
    assert ent["costs"]["Spent"] == "50000" and ent["costs"]["Uncommitted"] == "25000" and not ent["small"]
    jobs = next(x for x in sm["unit_costs"] if x["basis"] == "Self-reported jobs")
    assert jobs["costs"]["Spent"] == "200000" and jobs["small"]
    q = sm["quality"]
    assert D(q["unverified_spent"]) == D("400000") and D(q["assumed_spent"]) == D("400000") and q["without_source"] == 2


def test_programme_bases_come_from_the_site_register_and_report_renders(world):
    from apps.reports import builder
    from apps.methodology.models import Indicator
    e = mk(world).json()
    a = api(world.assessor)
    for ind in Indicator.objects.filter(version__code=e["methodology"]):
        a.put(u(e, f"responses/{ind.code}/"), {"score": 2, "grade": "B", "target": 3, "rationale": "t"}, format="json")
    a.post(u(e, "programme-sites/"), {"name": "A", "activity": "trading"}, format="json")
    a.post(u(e, "programme-sites/"), {"name": "B", "activity": "equipped"}, format="json")
    line(a, e, phase="spent", category="Activity", description="Containers", amount_original="200000", source="Ledger")
    line(a, e, phase="spent", category="Indirect", description="Management", amount_original="100000", source="Ledger")
    names = {b["name"]: b["count"] for b in a.get(u(e, "spend/")).json()["bases"]}
    assert names["Host sites registered"] == 2 and names["Sites trading"] == 1
    assert _approve(world, e["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=e["id"]).latest("id").data
    assert data["spend"]["unit_costs"][0]["costs"]["Spent"] == "150000"
    heads = [b["text"] for b in builder.full_report(data, False).blocks if b["t"] in ("h1", "h2")]
    assert "Spend and unit costs" in heads and "Unit costs" in heads
    builder.full_report({k: v for k, v in data.items() if k != "spend"}, False)  # older snapshots still render
