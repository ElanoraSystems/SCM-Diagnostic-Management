"""The executive deck: built from the approved snapshot, role rules as for the other reports, empty slides left out."""
import io

from pptx import Presentation

from apps.assessments.models import Snapshot
from apps.reports import slides
from tests.conftest import api
from tests.test_reports import published, u  # noqa: F401


def titles(blob):
    return [[sh.text_frame.text for sh in s.shapes if sh.has_text_frame and sh.text_frame.text][:3] for s in Presentation(io.BytesIO(blob)).slides]


def test_deck_is_built_from_the_snapshot_and_skips_empty_slides(world, published):
    data = Snapshot.objects.filter(engagement_id=published["id"]).latest("id").data
    blob = slides.deck(data, False)
    deck = Presentation(io.BytesIO(blob))
    n = len(deck.slides)
    assert 3 <= n <= 10
    first = " ".join(titles(blob)[0])
    assert data["engagement"]["client"] in first and "DRAFT" not in first
    assert "DRAFT" in " ".join(titles(slides.deck(data, True))[0])
    flat = " ".join(t for row in titles(blob) for t in row)
    assert "Where the enterprise stands" in flat.replace("WHERE THE ENTERPRISE STANDS", "Where the enterprise stands")
    bare = {**data, "findings": [], "gates": [], "interventions": [], "market": None, "roadmap": None, "envelope": None, "governance": None,
            "limitations": [], "calc": {**data["calc"], "sensitivity": None}}
    assert len(Presentation(io.BytesIO(slides.deck(bare, False))).slides) < n  # nothing is padded


def test_generating_downloading_and_visibility(world, published):
    lead = api(world.lead)
    r = lead.post(u(published, "reports/"), {"type": "slides"}, format="json")
    assert r.status_code == 201, r.content
    rep = r.json()
    assert len(rep["pptx_sha256"]) == 64 and rep["docx_sha256"] == ""
    ok = lead.get(u(published, f"reports/{rep['id']}/download/pptx/"))
    assert ok.status_code == 200 and b"".join(ok.streaming_content)[:2] == b"PK"
    assert lead.get(u(published, f"reports/{rep['id']}/download/pdf/")).status_code == 400  # a deck has no PDF
    other = lead.post(u(published, "reports/"), {"type": "full"}, format="json").json()
    assert lead.get(u(published, f"reports/{other['id']}/download/pptx/")).status_code == 400
    lead.post(u(published, f"reports/{rep['id']}/approve/"), {}, format="json")
    assert u(published, "") and "slides" in [x["type"] for x in api(world.viewer).get(u(published, "reports/")).json()]
