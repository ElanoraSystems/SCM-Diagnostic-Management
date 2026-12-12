"""Qualitative themes: sources, themes, robustness, quotations, triangulation and contradictions."""
from apps.assessments.models import Snapshot
from tests.conftest import api, score_all
from tests.test_assessments import _approve


def u(eng, tail):
    return f"/api/engagements/{eng['id']}/qualitative/{tail}"


def build(a, eng, n_sources=4):
    ids = [a.post(u(eng, "sources/"), {"name": f"Source {i}", "kind": "report", "dated": "Mar 2026", "entries": 5}, format="json").json()["id"]
           for i in range(n_sources)]
    t1 = a.post(u(eng, "themes/"), {"title": "Activity runs ahead of authorisation", "sources": ids[:3]}, format="json").json()
    t2 = a.post(u(eng, "themes/"), {"title": "Awareness converts into donations", "sources": ids[:1]}, format="json").json()
    return ids, t1, t2


def test_themes_are_numbered_and_robust_only_when_enough_sources_carry_them(world, eng):
    a = api(world.assessor)
    ids, t1, t2 = build(a, eng)  # 4 sources, 70% needs ceil(2.8) = 3
    assert (t1["code"], t2["code"]) == ("T1", "T2")
    pack = a.get(u(eng, "")).json()["pack"]
    assert pack["robust_needed"] == 3
    by = {t["code"]: t for t in pack["themes"]}
    assert by["T1"]["robust"] and by["T1"]["carried_by"] == 3 and not by["T2"]["robust"]
    assert pack["robust"] == 1
    assert a.put(u(eng, ""), {"robust_share": "0.25"}, format="json").status_code == 200  # need 1 of 4
    assert a.get(u(eng, "")).json()["pack"]["robust"] == 2
    assert a.put(u(eng, ""), {"robust_share": "5"}, format="json").status_code == 400
    assert a.patch(u(eng, f"themes/{t1['id']}/"), {"sources": [9999]}, format="json").status_code == 400  # not this assessment's source
    # removing a source takes it out of every theme
    assert a.delete(u(eng, f"sources/{ids[0]}/")).status_code == 204
    assert ids[0] not in {t["id"]: t for t in a.get(u(eng, "")).json()["pack"]["themes"]}[t1["id"]]["sources"]
    assert api(world.reviewer).post(u(eng, "themes/"), {"title": "x"}, format="json").status_code == 403


def test_quotes_triangulation_and_contradictions(world, eng):
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    ids, t1, t2 = build(a, eng)
    q = a.post(u(eng, f"themes/{t1['id']}/quotes/"), {"text": "Equipment on site does not on its own make a business operational", "attributed_to": "Monitoring report", "source": ids[0]}, format="json")
    assert q.status_code == 201, q.content
    assert a.post(u(eng, f"themes/{t1['id']}/quotes/"), {"text": "x", "source": 9999}, format="json").status_code == 400
    tri = a.post(u(eng, "triangulation/"), {"finding": "7 of 11 active sites lack a certificate", "themes": [t1["id"]], "verdict": "explains",
                                            "indicator_codes": ["D10-G"], "adds": "People collect because donations arrive"}, format="json")
    assert tri.status_code == 201, tri.content
    assert a.post(u(eng, "triangulation/"), {"finding": "x", "verdict": "maybe"}, format="json").status_code == 400
    assert a.post(u(eng, "triangulation/"), {"finding": "x", "verdict": "confirms", "indicator_codes": ["ZZ-9"]}, format="json").status_code == 400
    a.post(u(eng, "triangulation/"), {"finding": "Awareness is a strength", "themes": [t2["id"]], "verdict": "confirms"}, format="json")
    c = a.post(u(eng, "contradictions/"), {"topic": "Market access", "said": "No beneficiary feared where to sell", "said_source": "Evaluation",
                                           "record": "Stock waits at the hub", "reading": "Confidence was read as market access"}, format="json")
    assert c.status_code == 201, c.content
    assert a.post(u(eng, "contradictions/"), {"topic": "x"}, format="json").status_code == 400  # needs both sides
    pack = a.get(u(eng, "")).json()["pack"]
    assert pack["verdicts"] == {"confirms": 1, "explains": 1, "qualifies": 0, "contradicts": 0} and pack["unresolved"] == 1
    assert pack["triangulation"][0]["theme_codes"] == ["T1"] and len(pack["themes"][0]["quotes"]) == 1
    assert a.patch(u(eng, f"contradictions/{c.json()['id']}/"), {"resolved": True}, format="json").json()["resolved"] is True
    # deleting a theme removes it from findings that cited it
    assert a.delete(u(eng, f"themes/{t1['id']}/")).status_code == 204
    assert a.get(u(eng, "")).json()["pack"]["triangulation"][0]["themes"] == []


def test_qualitative_pack_reaches_snapshot_and_report(world, eng):
    from apps.reports import builder
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    assert a.get(u(eng, "")).json()["pack"] is None
    ids, t1, _ = build(a, eng)
    a.post(u(eng, f"themes/{t1['id']}/quotes/"), {"text": "Tools still wrapped", "attributed_to": "Site visit note"}, format="json")
    a.post(u(eng, "triangulation/"), {"finding": "Index is low", "themes": [t1["id"]], "verdict": "confirms"}, format="json")
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert data["qualitative"]["themes"][0]["quotes"]
    heads = [b["text"] for b in builder.full_report(data, False).blocks if b["t"] in ("h1", "h2")]
    assert "Qualitative diagnostic" in heads and "How the narrative tests the numbers" in heads
    builder.full_report({k: v for k, v in data.items() if k != "qualitative"}, False)  # older snapshots still render
