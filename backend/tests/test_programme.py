"""Programme Edition: its own methodology, engagement creation, site register and report section."""
from apps.assessments.models import Engagement, Snapshot
from apps.methodology.models import Indicator, MethodologyVersion
from tests.conftest import api
from tests.test_assessments import _approve


def mk(world, **kw):
    body = {"name": "Youth e-waste programme", "client": world.client.pk, "tier": 2, "edition": "programme",
            "segments": ["PRG"], "fte": 12, "turnover_zar": "1500000"}
    body.update(kw)
    return api(world.lead).post("/api/engagements/", body, format="json")


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/{tail}"


def test_programme_engagement_uses_its_own_methodology_and_never_becomes_the_default(world):
    r = mk(world)
    assert r.status_code == 201, r.content
    e = r.json()
    assert e["edition"] == "programme" and e["methodology"].startswith("P") and e["reference"].startswith("G-")
    prog = MethodologyVersion.objects.get(code=e["methodology"])
    assert not prog.is_default
    assert Indicator.objects.filter(version=prog).count() == 72
    assert Indicator.objects.filter(version=prog, fri_member=True).exists()
    plain = api(world.lead).post("/api/engagements/", {"name": "Acme", "client": world.client.pk, "tier": 2, "fte": 5,
                                                         "turnover_zar": "100000", "segments": ["S2"]}, format="json").json()
    assert plain["edition"] == "enterprise" and not plain["methodology"].startswith("P")


def test_site_register_crud_validation_and_rollup(world):
    e = mk(world).json()
    a = api(world.assessor)
    r = a.post(u(e, "programme-sites/"), {"name": "Soweto hub", "district": "Johannesburg", "activity": "trading",
                                          "authorisations": {"saps": {"status": "granted"}, "municipal": {"status": "granted"}, "waste": {"status": "applied"}},
                                          "barriers": ["permits"], "distance_to_buyer_km": 40, "inspected": True}, format="json")
    assert r.status_code == 201, r.content
    s1 = r.json()
    assert s1["authorised"] is False
    a.post(u(e, "programme-sites/"), {"name": "Tembisa hub", "district": "Ekurhuleni", "activity": "equipped",
                                      "authorisations": {"saps": {"status": "granted"}, "municipal": {"status": "not_required"}, "waste": {"status": "granted"}},
                                      "barriers": ["offtake", "transport"], "distance_to_buyer_km": 90}, format="json")
    assert a.post(u(e, "programme-sites/"), {"name": "x", "activity": "bogus"}, format="json").status_code == 400
    assert a.post(u(e, "programme-sites/"), {"name": "x", "barriers": ["nope"]}, format="json").status_code == 400
    assert api(world.reviewer).post(u(e, "programme-sites/"), {"name": "y"}, format="json").status_code == 403
    body = a.get(u(e, "programme-sites/")).json()
    ro = body["rollup"]
    assert (ro["total"], ro["equipped"], ro["trading"], ro["authorised"], ro["inspected"]) == (2, 2, 1, 1, 1)
    assert ro["trading_without_authorisation"] == ["Soweto hub"]
    assert {b["code"]: b["sites"] for b in ro["barriers"]}["permits"] == 1
    assert a.patch(u(e, f"programme-sites/{s1['id']}/"), {"authorisations": {"waste": {"status": "granted", "ref": "WML-1"}}}, format="json").json()["authorised"] is True
    assert a.delete(u(e, f"programme-sites/{s1['id']}/")).status_code == 204


def test_enterprise_assessment_has_no_site_register(world, eng):
    assert api(world.assessor).post(u(eng, "programme-sites/"), {"name": "x"}, format="json").status_code == 400


def test_programme_assessment_scores_approves_and_reports_sites(world):
    from apps.reports import builder
    e = mk(world).json()
    a = api(world.assessor)
    for ind in Indicator.objects.filter(version__code=e["methodology"]):
        r = a.put(u(e, f"responses/{ind.code}/"), {"score": 2, "grade": "B", "target": 3, "rationale": "test"}, format="json")
        assert r.status_code == 200, (ind.code, r.content)
    a.post(u(e, "programme-sites/"), {"name": "Soweto hub", "district": "Johannesburg", "activity": "trading",
                                      "barriers": ["permits"]}, format="json")
    assert _approve(world, e["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=e["id"]).latest("id").data
    assert data["calc"]["ehi"] is not None and data["site_rollup"]["total"] == 1
    heads = [b["text"] for b in builder.full_report(data, False).blocks if b["t"] in ("h1", "h2")]
    assert "Programme sites" in heads and "Programme index" in heads
    for build in (builder.risk_report, builder.technical_annexure):
        build(data, False)


def test_delivery_rules_tolerate_the_programme_methodology(world):
    from apps.delivery import services as ds
    e = mk(world).json()
    eng = Engagement.objects.get(pk=e["id"])
    assert ds.readiness(eng) == "Not applicable"


def test_screens_load_for_a_programme_engagement(world):
    e = mk(world).json()
    a = api(world.assessor)
    m = a.get(f"/api/methodology/current/?engagement={e['id']}")
    assert m.status_code == 200 and {d["code"] for d in m.json()["domains"]} >= {"P01", "P12"}
    for tail in ("dashboard/", "risk/", "progress/", "responses/", "movement/", "gates/"):
        r = a.get(u(e, tail))
        assert r.status_code in (200, 404), (tail, r.status_code, r.content[:200])


def test_programme_index_blends_maturity_and_sites_and_is_held_by_the_headline(world):
    from apps.assessments import services as asvc
    from apps.delivery import services as ds
    e = mk(world).json()
    a = api(world.assessor)
    assert not api(world.assessor).get(u(e, "dashboard/")).json()["programme_score"]["available"]  # nothing yet
    for ind in Indicator.objects.filter(version__code=e["methodology"]):
        a.put(u(e, f"responses/{ind.code}/"), {"score": 3, "grade": "B", "target": 4, "rationale": "t"}, format="json")
    assert not a.get(u(e, "dashboard/")).json()["programme_score"]["available"]  # no sites yet
    a.post(u(e, "programme-sites/"), {"name": "A", "district": "D1", "activity": "trading", "authorisations": {k: {"status": "granted"} for k in ("saps", "municipal", "waste")}, "inspected": True}, format="json")
    a.post(u(e, "programme-sites/"), {"name": "B", "district": "D1", "activity": "planned", "barriers": ["permits"]}, format="json")
    ps = a.get(u(e, "dashboard/")).json()["programme_score"]
    assert ps["available"]
    assert ps["site_parts"] == {"authorised": 50.0, "trading": 50.0, "barrier_free": 50.0} and ps["site_index"] == 50.0
    expected = round(0.7 * ps["maturity"] + 0.3 * 50, 1)
    assert ps["index"] == expected and ps["inspected_share"] == 50.0
    eng = Engagement.objects.get(pk=e["id"])
    calc = asvc.compute(eng)
    calc = {**calc, "headline_display": "Vulnerable"}  # a capped headline holds the class down
    held = ds.programme_score(eng, calc)
    assert held["capped"] and held["class"] == "Vulnerable"
    assert ds.programme_score(eng, {**calc, "headline_display": None})["available"] is False


def test_authorisations_and_barriers_are_configurable_per_methodology_version(world):
    e = mk(world).json()
    a, adm = api(world.assessor), api(world.madmin)
    vid = MethodologyVersion.objects.get(code=e["methodology"]).pk
    assert a.post(u(e, "programme-sites/"), {"name": "S1", "authorisations": {"mining": {"status": "granted"}}}, format="json").status_code == 400
    cfg = {"authorisations": [{"code": "mining", "label": "Mining right"}, {"code": "fire", "label": "Fire certificate"}],
           "barriers": [{"code": "roads", "label": "No access road"}]}
    assert api(world.assessor).patch(f"/api/settings/versions/{vid}/", {"programme_config": cfg}, format="json").status_code == 403
    r = adm.patch(f"/api/settings/versions/{vid}/", {"programme_config": cfg}, format="json")
    assert r.status_code == 200, r.content
    body = a.get(u(e, "programme-sites/")).json()
    assert [x["code"] for x in body["authorisations"]] == ["mining", "fire"] and body["barrier_options"][0]["code"] == "roads"
    s1 = a.post(u(e, "programme-sites/"), {"name": "S1", "barriers": ["roads"],
                                           "authorisations": {"mining": {"status": "granted", "ref": "M-1"}, "fire": {"status": "granted"}}},
                format="json")
    assert s1.status_code == 201, s1.content
    assert s1.json()["authorised"] is True and s1.json()["authorisations"]["mining"]["ref"] == "M-1"
    assert a.post(u(e, "programme-sites/"), {"name": "S2", "barriers": ["permits"]}, format="json").status_code == 400  # old barrier gone
    assert [x["label"] for x in a.get(u(e, "programme-sites/")).json()["rollup"]["auth_granted"]] == ["Mining right", "Fire certificate"]
    # a code still in use cannot be removed; malformed config is refused
    bad = adm.patch(f"/api/settings/versions/{vid}/", {"programme_config": {"barriers": [{"code": "x", "label": "X"}]}}, format="json")
    assert bad.status_code == 400 and "roads" in str(bad.json())
    for junk in ({"authorisations": []}, {"authorisations": [{"code": "Bad Code", "label": "x"}]},
                 {"barriers": [{"code": "a", "label": "x"}, {"code": "a", "label": "y"}]}):
        assert adm.patch(f"/api/settings/versions/{vid}/", {"programme_config": junk}, format="json").status_code == 400
    ent = api(world.madmin).get("/api/settings/versions/").json()
    assert any(v["programme"] for v in ent) and any(not v["programme"] for v in ent)
