"""Photo plates: open, captioned photos are printed in the full report; nothing else is."""
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.assessments.models import Snapshot
from apps.reports import builder, render
from tests.conftest import api, score_all
from tests.test_assessments import _approve


def png(w=60, h=40, exif=False):
    b = io.BytesIO()
    im = Image.new("RGB", (w, h), (30, 120, 60))
    if exif:
        ex = Image.Exif()
        ex[0x010F] = "Camera owner Jane Doe"
        im.save(b, format="JPEG", exif=ex)
    else:
        im.save(b, format="PNG")
    return b.getvalue()


def up(a, eng, name="sorting.png", data=None, **meta):
    body = {"title": "Sorting area", "kind": "photo", "access": "open", "caption": "Sorting tables at the hub", "file": SimpleUploadedFile(name, data or png())}
    body.update(meta)
    return a.post(f"/api/engagements/{eng['id']}/evidence/", body, format="multipart")


def test_only_open_captioned_images_can_be_plates(world, eng):
    a = api(world.assessor)
    ok = up(a, eng, plate="true")
    assert ok.status_code == 201, ok.content
    assert ok.json()["plate"] is True and ok.json()["plate_problem"] is None
    assert up(a, eng, plate="true", access="confidential").status_code == 400
    assert up(a, eng, plate="true", caption="").status_code == 400
    assert up(a, eng, plate="true", kind="document").status_code == 400
    # kept in the register without being a plate, then promoted
    kept = up(a, eng, access="confidential").json()
    assert kept["plate"] is False and "Open" in kept["plate_problem"]
    url = f"/api/engagements/{eng['id']}/evidence/{kept['id']}/"
    assert a.patch(url, {"plate": True}, format="json").status_code == 400
    assert a.patch(url, {"plate": "maybe"}, format="json").status_code == 400
    assert api(world.viewer).patch(url, {"caption": "x"}, format="json").status_code in (403, 404)
    assert a.patch(url, {"caption": "x" * 301}, format="json").status_code == 400


def test_plates_reach_the_report_without_gps_and_survive_older_snapshots(world, eng):
    score_all(world.assessor, eng["id"])
    a = api(world.assessor)
    assert up(a, eng, name="a.jpg", data=png(800, 600, exif=True), plate="true", location_ref="Kgapane").status_code == 201
    assert up(a, eng, name="b.png", title="Private yard", access="confidential").status_code == 201  # never printed
    assert _approve(world, eng["id"]).status_code == 200
    data = Snapshot.objects.filter(engagement_id=eng["id"]).latest("id").data
    assert [p["title"] for p in data["plates"]] == ["Sorting area"]
    doc = builder.full_report(data, False)
    plates = [b for b in doc.blocks if b["t"] == "plate"]
    assert len(plates) == 1 and plates[0]["caption"].startswith("Plate 1. Sorting tables")
    out = Image.open(io.BytesIO(plates[0]["jpg"]))
    assert max(out.size) <= 1000 and not out.getexif().get(0x010F)  # downscaled, camera metadata gone
    assert render.to_pdf(doc)[:4] == b"%PDF" and render.to_docx(doc)[:2] == b"PK"
    old = {k: v for k, v in data.items() if k != "plates"}
    assert "Photographic plates" not in [b.get("text") for b in builder.full_report(old, False).blocks]


def test_a_photo_made_confidential_after_choosing_drops_out(world, eng):
    from apps.assessments.models import Evidence
    a = api(world.assessor)
    pid = up(a, eng, plate="true").json()["id"]
    Evidence.objects.filter(pk=pid).update(access="confidential")
    from apps.assessments.services import photo_plates
    from apps.assessments.models import Engagement
    assert photo_plates(Engagement.objects.get(pk=eng["id"])) == []


def test_an_old_snapshot_does_not_print_a_photo_that_changed_or_was_restricted(world, eng):
    from apps.assessments.models import Evidence
    from apps.reports import builder
    a = api(world.assessor)
    pid = up(a, eng, plate="true").json()["id"]
    ev = Evidence.objects.get(pk=pid)
    row = {"id": pid, "title": "t", "caption": "c", "source": "", "date": "", "location": "", "file_path": ev.file_path, "sha256": ev.sha256}
    assert builder._plate_image(row) is not None
    assert builder._plate_image({**row, "sha256": "0" * 64}) is None  # file differs from what was approved
    Evidence.objects.filter(pk=pid).update(access="confidential")
    assert builder._plate_image(row) is None
