"""Enterprise to programme link: a host site points at the enterprise assessment of the business that runs it."""
from apps.assessments.models import Snapshot
from tests.conftest import api, score_all
from tests.test_assessments import _approve
from tests.test_programme import mk, u


def test_a_site_links_to_one_enterprise_assessment(world, eng):
    p = mk(world).json()
    a = api(world.assessor)
    site = a.post(u(p, "programme-sites/"), {"name": "Acme Recyclers", "district": "Mopani"}, format="json").json()
    assert site["enterprise"] is None
    body = a.get(u(p, "programme-sites/")).json()
    assert [x["id"] for x in body["linkable"]] == [eng["id"]]  # programmes are not offered, and nor is the programme itself
    r = a.patch(u(p, f"programme-sites/{site['id']}/"), {"enterprise": eng["id"]}, format="json")
    assert r.status_code == 200, r.content
    link = r.json()["enterprise"]
    assert link["id"] == eng["id"] and link["ehi"] is None and link["name_mismatch"] is False
    # a second site cannot claim the same assessment
    other = a.post(u(p, "programme-sites/"), {"name": "Second"}, format="json").json()
    assert a.patch(u(p, f"programme-sites/{other['id']}/"), {"enterprise": eng["id"]}, format="json").status_code == 400
    # bad targets
    for bad in (p["id"], 999999, "x", True):
        assert a.patch(u(p, f"programme-sites/{other['id']}/"), {"enterprise": bad}, format="json").status_code == 400, bad
    # name check
    renamed = a.patch(u(p, f"programme-sites/{site['id']}/"), {"host_site": "Totally Different Ltd"}, format="json").json()
    assert renamed["enterprise"]["name_mismatch"] is True
    assert api(world.reviewer).patch(u(p, f"programme-sites/{site['id']}/"), {"enterprise": None}, format="json").status_code == 403
    assert a.patch(u(p, f"programme-sites/{site['id']}/"), {"enterprise": None}, format="json").json()["enterprise"] is None


def test_another_tenants_assessment_cannot_be_linked(world, eng):
    p = mk(world).json()
    from apps.assessments.models import Engagement
    from apps.core.models import Organisation
    foreign = Organisation.objects.create(name="Other SCM", kind="consultancy")
    Engagement.objects.filter(pk=eng["id"]).update(tenant=foreign)
    a = api(world.assessor)
    site = a.post(u(p, "programme-sites/"), {"name": "S"}, format="json").json()
    assert a.patch(u(p, f"programme-sites/{site['id']}/"), {"enterprise": eng["id"]}, format="json").status_code == 400


def test_link_reaches_programme_and_enterprise_reports(world, eng):
    from apps.reports import builder
    score_all(world.assessor, eng["id"])
    p = mk(world).json()
    a = api(world.assessor)
    site = a.post(u(p, "programme-sites/"), {"name": "Acme Recyclers", "district": "Mopani", "activity": "equipped",
                                             "gating_issue": "Waiting for the municipal permit.", "barriers": ["permits"]}, format="json").json()
    a.patch(u(p, f"programme-sites/{site['id']}/"), {"enterprise": eng["id"]}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    ent = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert ent["programme_context"][0]["programme"] == p["name"] and ent["programme_context"][0]["missing_authorisations"]
    doc = builder.full_report(ent, False)
    assert "Programme context" in [b["text"] for b in doc.blocks if b["t"] == "h1"]
    text = " ".join(str(b) for b in doc.blocks)
    assert "Waiting for the municipal permit." not in text and "permits" not in ent["programme_context"][0].get("barriers", [])
    assert "gating_issue" not in ent["programme_context"][0]
    assert a.get(u(p, "programme-sites/")).json()["rollup"]["linked"][0]["headline"] == ent["calc"]["headline_display"]


def test_a_draft_enterprise_shows_no_figures_in_the_programme(world, eng):
    score_all(world.assessor, eng["id"])
    p = mk(world).json()
    a = api(world.assessor)
    site = a.post(u(p, "programme-sites/"), {"name": "Acme Recyclers"}, format="json").json()
    link = a.patch(u(p, f"programme-sites/{site['id']}/"), {"enterprise": eng["id"]}, format="json").json()["enterprise"]
    assert link["approved"] is False and link["ehi"] is None and link["headline"] is None
