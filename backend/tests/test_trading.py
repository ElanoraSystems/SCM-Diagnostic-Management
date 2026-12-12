"""Trading status and revenue tile: a status with its basis, and revenue only from months that have a recorded figure."""
import datetime as dt

from apps.assessments.models import Snapshot
from apps.delivery.models import MaterialFlow
from apps.reports import builder
from tests.conftest import api, score_all
from tests.test_assessments import _approve
from tests.test_programme import mk


def u(eng, tail=""):
    return f"/api/engagements/{eng['id']}/{tail}"


def sale(eng, month, amount):
    MaterialFlow.objects.create(engagement_id=eng["id"], period=dt.date(2026, month, 1), material="pet", tonnes_in=1, sales_zar=amount)


def test_status_basis_and_validation(world, eng):
    a = api(world.assessor)
    assert a.get(u(eng, "dashboard/")).json()["trading"] is None  # nothing recorded
    assert a.patch(u(eng), {"trading_status": "flying"}, format="json").status_code == 400
    assert a.patch(u(eng), {"trading_status": "trading", "trading_basis": "inspected"}, format="json").status_code == 400  # needs a date
    assert a.patch(u(eng), {"trading_status": "trading", "trading_basis": "guess"}, format="json").status_code == 400
    r = a.patch(u(eng), {"trading_status": "trading"}, format="json").json()
    assert r["trading_basis"] == "reported"
    t = a.get(u(eng, "dashboard/")).json()["trading"]
    assert t["status_label"] == "Trading" and t["confirmed"] is False and any("not been confirmed" in n for n in t["notes"])
    assert any("No sales figures" in n for n in t["notes"])
    r = a.patch(u(eng), {"trading_status": "trading", "trading_basis": "inspected", "trading_as_at": "2026-12-01"}, format="json").json()
    assert r["trading_basis"] == "inspected" and a.get(u(eng, "dashboard/")).json()["trading"]["confirmed"] is True
    assert a.patch(u(eng), {"trading_status": ""}, format="json").json()["trading_basis"] == ""  # clearing clears the basis
    assert api(world.reviewer).patch(u(eng), {"trading_status": "trading"}, format="json").status_code == 403


def test_revenue_ignores_months_without_a_figure(world, eng):
    a = api(world.assessor)
    for m, amt in ((1, 1000), (2, 2000), (4, 6000), (5, 3000)):
        sale(eng, m, amt)
    MaterialFlow.objects.create(engagement_id=eng["id"], period=dt.date(2026, 3, 1), material="pet", tonnes_in=1)  # no sales figure
    a.patch(u(eng), {"trading_status": "trading", "trading_basis": "inspected", "trading_as_at": "2026-06-01", "turnover_zar": "120000"}, format="json")
    t = a.get(u(eng, "dashboard/")).json()["trading"]
    assert t["months_recorded"] == 4 and t["revenue_total"] == "12000.00"
    assert t["latest_month"] == "2026-05-01" and t["latest_revenue"] == "3000.00"
    assert t["average_monthly"] == "3666.67" and t["average_over"] == 3  # April, May and February: the three latest months with figures
    assert any("differ from the declared" in n for n in t["notes"])  # 3,667 x 12 = 44,000 against 120,000


def test_programmes_have_no_trading_tile_and_reports_carry_it(world, eng):
    p = mk(world).json()
    assert "trading" not in api(world.assessor).get(u(p, "dashboard/")).json() or api(world.assessor).get(u(p, "dashboard/")).json()["trading"] is None
    score_all(world.assessor, eng["id"])
    sale(eng, 1, 5000)
    api(world.assessor).patch(u(eng), {"trading_status": "trial"}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert data["trading"]["status"] == "trial"
    text = " ".join(str(b) for b in builder.full_report(data, False).blocks)
    assert "Trial trading" in text and "R5,000 over 1 month with figures" in text
    old = {k: v for k, v in data.items() if k != "trading"}
    for build in (builder.full_report, builder.funder_brief, builder.investment_case):
        build(old, False)
