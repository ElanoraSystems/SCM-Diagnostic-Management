from types import SimpleNamespace

import pytest
from django.db import connection
from rest_framework.test import APIClient

from apps.core.models import Organisation, User
from apps.methodology.loader import load_methodology
from tests.doc_model import Doc
from tests.test_engine import DIMS, TARGETS, TF01


def api(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def world(db):
    load_methodology()
    scm = Organisation.objects.create(name="SCM Management Consulting", kind="consultancy")
    client = Organisation.objects.create(name="Acme Recyclers", kind="client", parent=scm)
    other = Organisation.objects.create(name="Other Client", kind="client", parent=scm)
    funder = Organisation.objects.create(name="Waste Fund", kind="funder", parent=scm)

    def mk(name, role, org=scm):
        return User.objects.create_user(name, password="pw-12345-xyz", role=role, organisation=org, email=f"{name}@x.test")

    return SimpleNamespace(
        scm=scm, client=client, other=other, funder=funder,
        assessor=mk("ann", "assessor"), reviewer=mk("rev", "reviewer"), lead=mk("lee", "engagement_lead"),
        madmin=mk("mad", "methodology_admin"),
        viewer=mk("cv", "client_viewer", client), contributor=mk("cc", "client_contributor", client),
        other_viewer=mk("ov", "client_viewer", other), funder_user=mk("fu", "funder_viewer", funder))


@pytest.fixture
def eng(world):
    r = api(world.lead).post("/api/engagements/", {"name": "Acme assessment", "client": world.client.pk, "tier": 2,
                                                     "segments": ["S2"], "fte": 30, "turnover_zar": "800000"}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def score_all(user, eng_id, over=None):
    """Enter the TF-01 scores (Annexure C) through the API as the assessor."""
    c = api(user)
    over = over or {}
    for d, row in TF01.items():
        for dim, s in zip(DIMS, row):
            code = f"{d}-{dim}"
            body = {"score": s, "grade": "B", "target": TARGETS[d][DIMS.index(dim)], "rationale": "test"}
            body.update(over.get(code, {}))
            r = c.put(f"/api/engagements/{eng_id}/responses/{code}/", body, format="json")
            assert r.status_code == 200, (code, r.content)


def attach_evidence(user, eng_id, codes):
    from django.core.files.uploadedfile import SimpleUploadedFile

    c = api(user)
    f = SimpleUploadedFile("proof.pdf", b"%PDF-1.4 test evidence", content_type="application/pdf")
    r = c.post(f"/api/engagements/{eng_id}/evidence/", {"file": f, "title": "Proof", "grade": "B", "responses": codes},
               format="multipart")
    assert r.status_code == 201, r.content
    return r.json()


@pytest.fixture
def doc_table(db):
    if connection.vendor == "sqlite":
        # SQLite's schema editor refuses to run inside the test transaction while foreign keys are enforced
        with connection.cursor() as c:
            c.execute("CREATE TABLE core_doc (id integer PRIMARY KEY AUTOINCREMENT, tenant_id bigint NOT NULL "
                      "REFERENCES core_organisation (id), client_id bigint NULL REFERENCES core_organisation (id), "
                      "title varchar(20) NOT NULL)")
    else:
        with connection.schema_editor() as editor:
            editor.create_model(Doc)
    # no drop: Postgres DDL is transactional, so the test rollback removes the table
