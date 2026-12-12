"""Per-site compliance tracker: readings over time, movement, stuck cases, expiries, next step."""
import datetime as dt

from apps.assessments.models import Engagement, Snapshot
from apps.delivery import services as ds
from apps.delivery.models import SiteEvent
from tests.test_programme import mk, u
from tests.conftest import api
from tests.test_assessments import _approve


def site(a, e, **kw):
    r = a.post(u(e, "programme-sites/"), {"name": "Giyani", "district": "Mopani", **kw}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def test_every_change_writes_a_dated_reading_and_movement_is_derived_from_them(world):
    e = mk(world).json()
    a = api(world.assessor)
    s1 = site(a, e, authorisations={"saps": {"status": "applied"}}, primary_blocker="permits", as_at="2026-04-10")
    sid = s1["id"]
    assert a.patch(u(e, f"programme-sites/{sid}/"), {"name": "Giyani"}, format="json").status_code == 200
    assert SiteEvent.objects.filter(site_id=sid).count() == 1  # nothing tracked changed: no new reading
    a.patch(u(e, f"programme-sites/{sid}/"), {"authorisations": {"saps": {"status": "granted", "expires": "2027-01-31"}},
                                              "gating_issue": "Building plans pending", "as_at": "2026-09-20"}, format="json")
    t = a.get(u(e, "compliance/")).json()["tracker"]
    row = t["rows"][0]
    assert row["trajectory"] == "progressed" and row["readings"] == 2 and row["next_step"]
    assert t["trajectory"]["progressed"] == 1 and row["gating_issue"] == "Building plans pending"
    hist = a.get(u(e, f"programme-sites/{sid}/history/")).json()["events"]
    assert [h["on"] for h in hist] == ["2026-04-10", "2026-09-20"]
    a.patch(u(e, f"programme-sites/{sid}/"), {"authorisations": {"municipal": {"status": "refused"}, "saps": {"status": "expired"}},
                                              "update_note": "SAPS certificate lapsed", "as_at": "2026-10-30"}, format="json")
    row = a.get(u(e, "compliance/")).json()["tracker"]["rows"][0]
    assert row["trajectory"] == "regressed"


def test_stuck_expiring_unauthorised_and_next_step_follow_the_sites_own_sequence(world):
    e = mk(world).json()
    a = api(world.assessor)
    old = (dt.date.today() - dt.timedelta(days=200)).isoformat()
    soon = (dt.date.today() + dt.timedelta(days=30)).isoformat()
    s1 = site(a, e, activity="trading", primary_blocker="permits", sequence=["waste", "saps", "municipal"],
              authorisations={"saps": {"status": "granted", "expires": soon}}, as_at=old)
    a.patch(u(e, f"programme-sites/{s1['id']}/"), {"update_note": "Still waiting", "as_at": dt.date.today().isoformat()}, format="json")
    t = a.get(u(e, "compliance/")).json()["tracker"]
    row = t["rows"][0]
    assert row["stuck"] and row["days_in_blocker"] >= 200 and t["stuck"] == ["Giyani"]
    assert row["next_step"] == "Waste"  # the site's own order, not the generic one
    assert t["expiring"][0]["code"] == "saps" and row["operating_unauthorised"] and t["operating_unauthorised"] == ["Giyani"]
    assert t["blockers"][0]["sites"] == 1
    bad = a.patch(u(e, f"programme-sites/{s1['id']}/"), {"sequence": ["waste", "waste"]}, format="json")
    assert bad.status_code == 400
    assert a.patch(u(e, f"programme-sites/{s1['id']}/"), {"primary_blocker": "nope"}, format="json").status_code == 400
    assert api(world.reviewer).get(u(e, "compliance/")).status_code == 200  # staff may read
    assert api(world.viewer).get(u(e, "compliance/")).status_code in (403, 404)


def test_tracker_reaches_snapshot_and_report_and_is_absent_for_enterprise(world, eng):
    from apps.reports import builder
    assert api(world.assessor).get(u(eng, "compliance/")).json()["tracker"] is None
    e = mk(world).json()
    a = api(world.assessor)
    from apps.methodology.models import Indicator
    for ind in Indicator.objects.filter(version__code=e["methodology"]):
        a.put(u(e, f"responses/{ind.code}/"), {"score": 2, "grade": "B", "target": 3, "rationale": "t"}, format="json")
    site(a, e, activity="trading", primary_blocker="permits", gating_issue="Awaiting plans")
    assert _approve(world, e["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=e["id"]).latest("id").data
    assert data["compliance"]["rows"][0]["name"] == "Giyani"
    heads = [b["text"] for b in builder.full_report(data, False).blocks if b["t"] in ("h1", "h2")]
    assert "Site compliance tracker" in heads
    builder.full_report({k: v for k, v in data.items() if k != "compliance"}, False)
