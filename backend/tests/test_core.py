import pytest
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection, models
from django.test import Client

from apps.core.models import AuditLog, FileBlob, Organisation, User
from apps.core.storage import DatabaseStorage
from apps.core.tenancy import TenantModel

pytestmark = pytest.mark.django_db


# ---- storage ----------------------------------------------------------------
def test_default_storage_is_database_backend():
    assert isinstance(default_storage._wrapped, DatabaseStorage)


def test_storage_roundtrip_and_dedupe():
    name1 = default_storage.save("slip.txt", ContentFile(b"weigh slip 1"))
    name2 = default_storage.save("copy.txt", ContentFile(b"weigh slip 1"))
    assert name1.split("/")[0] == name2.split("/")[0]  # same bytes, one blob
    assert FileBlob.objects.count() == 1
    assert default_storage.exists(name1)
    assert default_storage.size(name1) == len(b"weigh slip 1")
    with default_storage.open(name1) as f:
        assert f.read() == b"weigh slip 1"


def test_storage_rejects_oversize(settings):
    settings.MAX_EVIDENCE_BYTES = 10
    with pytest.raises(ValidationError):
        default_storage.save("big.bin", ContentFile(b"x" * 11))


# ---- tenancy ----------------------------------------------------------------
class Doc(TenantModel):
    title = models.CharField(max_length=20)

    class Meta:
        app_label = "core"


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


def test_tenant_scoping(doc_table):
    scm = Organisation.objects.create(name="SCM", kind="consultancy")
    other = Organisation.objects.create(name="Other Consulting", kind="consultancy")
    a = Organisation.objects.create(name="Client A", kind="client", parent=scm)
    b = Organisation.objects.create(name="Client B", kind="client", parent=scm)
    funder = Organisation.objects.create(name="Fund", kind="funder", parent=scm)
    Doc.objects.create(tenant=scm, client=a, title="a")
    Doc.objects.create(tenant=scm, client=b, title="b")
    Doc.objects.create(tenant=other, client=None, title="x")

    def user(org, name):
        return User.objects.create_user(name, password="pw-12345-x", organisation=org)

    assert {d.title for d in Doc.objects.for_user(user(scm, "staff"))} == {"a", "b"}
    assert {d.title for d in Doc.objects.for_user(user(a, "ca"))} == {"a"}
    assert {d.title for d in Doc.objects.for_user(user(other, "o"))} == {"x"}
    assert not Doc.objects.for_user(user(funder, "f")).exists()  # default deny until M08
    assert not Doc.objects.for_user(User.objects.create_user("nobody", password="pw-12345-x")).exists()


# ---- audit log --------------------------------------------------------------
def test_audit_log_is_append_only():
    u = User.objects.create_user("auditor", password="pw-12345-x")
    entry = AuditLog.record(u, "test", u, {"k": "v"})
    assert AuditLog.objects.count() == 1
    with pytest.raises(ValueError):
        entry.save()
    with pytest.raises(ValueError):
        entry.delete()


# ---- auth API ---------------------------------------------------------------
def test_health_and_login_flow():
    org = Organisation.objects.create(name="SCM", kind="consultancy")
    User.objects.create_user("lead", password="pw-12345-x", organisation=org, role="engagement_lead")
    c = Client(enforce_csrf_checks=True)
    assert c.get("/api/health/").json() == {"status": "ok"}
    assert c.get("/api/auth/me/").content in (b"", b"null")  # signed out: 200 with no user

    body = {"username": "lead", "password": "pw-12345-x"}
    assert c.post("/api/auth/login/", body, content_type="application/json").status_code == 403  # no CSRF token

    token = c.get("/api/auth/csrf/").json()["csrfToken"]
    bad = c.post("/api/auth/login/", {"username": "lead", "password": "wrong"}, content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert bad.status_code == 400
    ok = c.post("/api/auth/login/", body, content_type="application/json", HTTP_X_CSRFTOKEN=token)
    assert ok.status_code == 200 and ok.json()["role"] == "engagement_lead"
    assert c.get("/api/auth/me/").json()["organisation"]["name"] == "SCM"
    assert AuditLog.objects.filter(action="login").count() == 1
