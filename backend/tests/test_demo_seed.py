import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.assessments.models import Engagement
from apps.core.models import Organisation, User

pytestmark = pytest.mark.django_db
STRONG = "Correct-Horse-Battery-42"


@override_settings(DEBUG=False)
def test_production_seed_is_off_by_default(world, monkeypatch):
    monkeypatch.delenv("SEED_DEMO_DATA", raising=False)
    with pytest.raises(CommandError, match="Demo data is off"):
        call_command("seed_demo")


@override_settings(DEBUG=False)
def test_production_seed_rejects_the_public_default_and_weak_passwords(world, monkeypatch):
    monkeypatch.setenv("SEED_DEMO_DATA", "1")
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with pytest.raises(CommandError, match="your own strong"):
        call_command("seed_demo")
    monkeypatch.setenv("DEMO_PASSWORD", "12345678")
    with pytest.raises(CommandError, match="not accepted"):
        call_command("seed_demo")


@override_settings(DEBUG=False)
def test_production_seed_refuses_a_database_with_real_engagements(world, eng, monkeypatch):
    monkeypatch.setenv("SEED_DEMO_DATA", "1")
    monkeypatch.setenv("DEMO_PASSWORD", STRONG)
    with pytest.raises(CommandError, match="real engagement"):
        call_command("seed_demo")
    assert Engagement.objects.count() == 1 and not User.objects.filter(username="client_view").exists()


@override_settings(DEBUG=False)
def test_bootstrap_never_fails_when_demo_seeding_is_refused(world, eng, monkeypatch, capsys):
    monkeypatch.setenv("SEED_DEMO_DATA", "1")
    monkeypatch.setenv("DEMO_PASSWORD", "weak")
    call_command("bootstrap")  # must not raise: the service has to keep starting
    assert "Demo data not seeded" in capsys.readouterr().err


@override_settings(DEBUG=False)
def test_force_seeds_a_disposable_database_that_has_other_engagements(world, eng, monkeypatch):
    monkeypatch.setenv("SEED_DEMO_DATA", "force")
    monkeypatch.setenv("DEMO_PASSWORD", STRONG)
    call_command("seed_demo")
    assert Engagement.objects.count() > 2 and Engagement.objects.filter(name="Acme assessment").exists()


def test_seed_reuses_the_existing_consultancy_and_admin_sees_the_demo_data(world, monkeypatch):
    from tests.conftest import api
    monkeypatch.setenv("SEED_DEMO_DATA", "1")
    monkeypatch.setenv("DEMO_PASSWORD", STRONG)
    admin = User.objects.create_user("owner_admin", password="pw-12345-xyz", role="methodology_admin", organisation=world.scm)
    call_command("seed_demo")
    assert Organisation.objects.filter(kind="consultancy").count() == 1
    assert User.objects.get(username="lee").organisation == world.scm
    listed = api(admin).get("/api/engagements/").json()
    assert len(listed) >= 7


def test_seed_moves_demo_data_that_an_earlier_run_put_under_another_organisation(world, monkeypatch):
    from apps.assessments.models import Evidence
    from tests.conftest import api
    monkeypatch.setenv("SEED_DEMO_DATA", "1")
    monkeypatch.setenv("DEMO_PASSWORD", STRONG)
    call_command("seed_demo")
    # Simulate the old behaviour: everything demo sits in a second consultancy the administrator cannot see.
    stray = Organisation.objects.create(name="Stray consultancy", kind="consultancy")
    Engagement.objects.update(tenant=stray)
    Evidence.objects.update(tenant=stray)
    Organisation.objects.filter(kind="client", parent=world.scm).update(parent=stray)
    User.objects.filter(username__in=["lee", "ann"]).update(organisation=stray)
    admin = User.objects.create_user("owner_admin", password="pw-12345-xyz", role="methodology_admin", organisation=world.scm)
    assert api(admin).get("/api/engagements/").json() == []  # invisible before the move
    call_command("seed_demo")
    assert Engagement.objects.exclude(tenant=world.scm).count() == 0
    assert Evidence.objects.exclude(tenant=world.scm).count() == 0
    assert User.objects.get(username="lee").organisation == world.scm
    listed = api(admin).get("/api/engagements/").json()
    assert len(listed) >= 7


@pytest.mark.parametrize("raw,mode", [("1", "on"), ("true", "on"), ("YES", "on"), (" force ", "force"), ("0", None), ("", None), ("maybe", None)])
def test_demo_mode_values(monkeypatch, raw, mode):
    from apps.core.management.commands.seed_demo import demo_mode
    monkeypatch.setenv("SEED_DEMO_DATA", raw)
    assert demo_mode() == mode


def test_bootstrap_says_why_demo_data_is_off(world, monkeypatch, capsys):
    monkeypatch.delenv("SEED_DEMO_DATA", raising=False)
    call_command("bootstrap")
    assert "Demo data: off (SEED_DEMO_DATA is not set)" in capsys.readouterr().out
    monkeypatch.setenv("SEED_DEMO_DATA", "enabled")
    call_command("bootstrap")
    assert "not understood" in capsys.readouterr().out


def test_paper_form_is_keyed_in_with_unknowns(world, monkeypatch):
    from apps.core import demo_paper_form as pf
    from apps.questionnaire.models import ResponseSet
    monkeypatch.setenv("SEED_DEMO_DATA", "1")
    monkeypatch.setenv("DEMO_PASSWORD", STRONG)
    call_command("seed_demo")
    eng = Engagement.objects.get(name=pf.ENGAGEMENT)
    rs = ResponseSet.objects.get(invitation__engagement=eng)
    assert rs.status == "submitted" and rs.mode == "assisted" and rs.consent["how"].startswith("paper")
    ans = {a.question_id: a for a in rs.answers.all()}
    assert ans["A5.month"].unknown and ans["A5.month"].value is None  # "N/A" -> no data, not an error
    assert ans["C1.pet.received"].unknown and ans["E1.area"].unknown
    assert ans["B2.D07-SA"].value == "no" and ans["B2.D05.equip.balers.need"].value == "4"
    assert ans["A1.name"].value == pf.ID["name"] and ans["A1.phone"].value == pf.PHONE
    from apps.delivery.models import MaterialFlow
    assert not MaterialFlow.objects.filter(engagement=eng).exists()  # no monthly figures were given
    eng.refresh_from_db()
    assert eng.status == "approved" and eng.reports.count() == 3  # provisional assessment, draft reports, not published
    assert eng.responses.get(indicator__code="D07-G").score is None  # "doesn't apply" is left unscored, not low
    assert eng.responses.get(indicator__code="D03-G").score == 1 and eng.responses.get(indicator__code="D03-G").grade == "C"
    assert eng.gates.get(gate__code="G6").status == "fail" and eng.gates.get(gate__code="G2").status == "pass"
    n = Engagement.objects.count()
    call_command("seed_demo")  # idempotent
    assert Engagement.objects.count() == n and ResponseSet.objects.filter(invitation__engagement=eng).count() == 1


def test_purge_demo_removes_samples_and_dummy_logins_but_keeps_methodology_and_real_data(world, eng, monkeypatch, doc_table):
    from apps.assessments.models import Snapshot
    from apps.methodology.models import Indicator, MethodologyVersion
    monkeypatch.setenv("SEED_DEMO_DATA", "force")
    monkeypatch.setenv("DEMO_PASSWORD", STRONG)
    monkeypatch.setenv("BOOTSTRAP_ADMIN_USERNAME", "admin_m")
    User.objects.create_user("real_admin", password="pw-12345-xyz", role="methodology_admin", organisation=world.scm)
    call_command("seed_demo")
    assert Snapshot.objects.exists()
    indicators, versions, real = Indicator.objects.count(), MethodologyVersion.objects.count(), Engagement.objects.filter(pk=eng["id"]).exists()

    call_command("purge_demo")  # dry run changes nothing
    assert User.objects.filter(username="lee").exists() and Snapshot.objects.exists()

    call_command("purge_demo", "--yes")
    assert not User.objects.filter(username__in=["lee", "ann", "rev", "client_view", "client_edit", "funder_view"]).exists()
    assert User.objects.filter(username="admin_m").exists() and User.objects.filter(username="real_admin").exists()
    assert not Snapshot.objects.filter(engagement__name__startswith="Demo").exists()
    assert Engagement.objects.filter(pk=eng["id"]).exists() == real
    assert not User.objects.filter(username__startswith="view_").exists()
    assert Indicator.objects.count() == indicators and MethodologyVersion.objects.count() == versions
    assert not Organisation.objects.filter(name__startswith="Karoo").exists()  # sample client gone; a company a real engagement uses stays
