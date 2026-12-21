import re

import pytest
from django.core import mail
from rest_framework.test import APIClient

from apps.core.models import Organisation, User
from tests.conftest import api, score_all

pytestmark = pytest.mark.django_db


def link_from_mail():
    m = re.search(r"#/set-password/([\w-]+)/([\w-]+)", mail.outbox[-1].body)
    return m.group(1), m.group(2)


def test_only_leads_and_methodology_admins_can_onboard(world):
    for u in (world.assessor, world.reviewer, world.viewer, world.funder_user):
        assert api(u).post("/api/organisations/", {"name": "X", "kind": "client"}, format="json").status_code == 403
        assert api(u).get("/api/users/").status_code == 403
    assert api(world.lead).post("/api/organisations/", {"name": "New Co", "kind": "client"}, format="json").status_code == 201


def test_organisations_are_scoped_unique_and_typed(world):
    c = api(world.lead)
    assert c.post("/api/organisations/", {"name": "Acme Recyclers", "kind": "client"}, format="json").status_code == 400  # duplicate
    assert c.post("/api/organisations/", {"name": "Z", "kind": "consultancy"}, format="json").status_code == 400
    names = [o["name"] for o in c.get("/api/organisations/").json()]
    assert "Acme Recyclers" in names and "SCM Management Consulting" not in names
    other = Organisation.objects.create(name="Other Firm", kind="consultancy")
    Organisation.objects.create(name="Their Client", kind="client", parent=other)
    assert "Their Client" not in [o["name"] for o in c.get("/api/organisations/").json()]


def test_a_wrong_type_can_be_corrected_until_something_depends_on_it(world):
    c = api(world.lead)
    mistake = c.post("/api/organisations/", {"name": "Waste2Work", "kind": "funder"}, format="json").json()
    assert c.get("/api/clients/").json() == [{"id": world.client.pk, "name": "Acme Recyclers"}, {"id": world.other.pk, "name": "Other Client"}]
    fixed = c.patch(f"/api/organisations/{mistake['id']}/", {"kind": "client"}, format="json")
    assert fixed.status_code == 200 and fixed.json()["kind"] == "client"
    assert "Waste2Work" in [x["name"] for x in c.get("/api/clients/").json()]
    renamed = c.patch(f"/api/organisations/{mistake['id']}/", {"name": "Waste to Work"}, format="json")
    assert renamed.json()["name"] == "Waste to Work"
    # an organisation with people or engagements keeps its type
    assert c.patch(f"/api/organisations/{world.client.pk}/", {"kind": "funder"}, format="json").status_code == 400
    assert c.patch(f"/api/organisations/{world.funder.pk}/", {"kind": "client"}, format="json").status_code == 400
    assert c.patch(f"/api/organisations/{mistake['id']}/", {"name": "Acme Recyclers"}, format="json").status_code == 400  # duplicate
    assert api(world.assessor).patch(f"/api/organisations/{mistake['id']}/", {"name": "x"}, format="json").status_code == 403
    listed = {o["name"]: o for o in c.get("/api/organisations/").json()}
    assert listed["Acme Recyclers"]["people"] == 2


def test_bootstrap_loads_the_methodology_and_creates_the_first_administrator_once(db, monkeypatch, capsys):
    from django.core.management import call_command

    from apps.methodology.models import Indicator, MethodologyVersion

    monkeypatch.setenv("BOOTSTRAP_ADMIN_USERNAME", "owner")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "Sturdy-Start-Pass-91")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_EMAIL", "owner@x.test")
    call_command("bootstrap")
    admin = User.objects.get(username="owner")
    assert admin.role == "methodology_admin" and admin.organisation.kind == "consultancy" and admin.check_password("Sturdy-Start-Pass-91")
    assert MethodologyVersion.objects.filter(is_default=True).count() == 1 and Indicator.objects.count() == 72
    # running it again on the next deploy changes nothing, even if the variable now holds another password
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "Another-Pass-77-Zed")
    call_command("bootstrap")
    assert User.objects.filter(username="owner").count() == 1 and User.objects.get(username="owner").check_password("Sturdy-Start-Pass-91")
    assert Indicator.objects.count() == 72  # the methodology is not loaded twice


def test_bootstrap_skips_quietly_without_variables_and_refuses_a_weak_password(db, monkeypatch, capsys):
    from django.core.management import call_command

    monkeypatch.delenv("BOOTSTRAP_ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("BOOTSTRAP_ADMIN_PASSWORD", raising=False)
    call_command("bootstrap")
    assert User.objects.count() == 0
    monkeypatch.setenv("BOOTSTRAP_ADMIN_USERNAME", "owner")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "12345678")
    call_command("bootstrap")  # warns, but must not stop the service starting
    assert User.objects.count() == 0 and "not accepted" in capsys.readouterr().err


def test_user_creation_checks_role_against_organisation(world):
    c = api(world.lead)
    body = {"username": "newbie", "email": "n@x.test", "role": "client_viewer", "organisation": world.client.pk}
    assert c.post("/api/users/", {**body, "role": "assessor"}, format="json").status_code == 400  # staff role in a client org
    assert c.post("/api/users/", {**body, "organisation": world.scm.pk}, format="json").status_code == 400  # client role on staff org
    assert c.post("/api/users/", {**body, "organisation": 9999}, format="json").status_code == 400
    foreign = Organisation.objects.create(name="Foreign", kind="client", parent=Organisation.objects.create(name="Rival", kind="consultancy"))
    assert c.post("/api/users/", {**body, "organisation": foreign.pk}, format="json").status_code == 400  # another tenant's client
    assert c.post("/api/users/", {**body, "email": "bad"}, format="json").status_code == 400
    ok = c.post("/api/users/", body, format="json")
    assert ok.status_code == 201 and ok.json()["has_password"] is False
    assert c.post("/api/users/", body, format="json").status_code == 400  # username taken


def test_new_user_sets_their_own_password_from_the_emailed_link(world):
    api(world.lead).post("/api/users/", {"username": "sam", "email": "sam@x.test", "role": "assessor"}, format="json")
    assert mail.outbox[-1].to == ["sam@x.test"]
    uid, token = link_from_mail()
    anon = APIClient()
    assert anon.post("/api/auth/set-password/", {"uid": uid, "token": "bad", "password": "Str0ng-Pass-9x!"}, format="json").status_code == 400
    assert anon.post("/api/auth/set-password/", {"uid": uid, "token": token, "password": "12345678"}, format="json").status_code == 400  # weak
    assert anon.post("/api/auth/set-password/", {"uid": uid, "token": token, "password": "Str0ng-Pass-9x!"}, format="json").status_code == 204
    assert User.objects.get(username="sam").check_password("Str0ng-Pass-9x!")
    # the link works once
    assert anon.post("/api/auth/set-password/", {"uid": uid, "token": token, "password": "An0ther-Pass-7y!"}, format="json").status_code == 400


def test_deactivation_blocks_sign_in_and_you_cannot_deactivate_yourself(world):
    c = api(world.lead)
    assert c.patch(f"/api/users/{world.lead.pk}/", {"is_active": False}, format="json").status_code == 400
    assert c.patch(f"/api/users/{world.assessor.pk}/", {"is_active": False}, format="json").status_code == 200
    assert not User.objects.get(pk=world.assessor.pk).is_active
    assert c.patch(f"/api/users/{world.assessor.pk}/", {"role": "client_viewer"}, format="json").status_code == 400
    rival = User.objects.create_user("rival", password="x", role="engagement_lead",
                                     organisation=Organisation.objects.create(name="Rival", kind="consultancy"))
    assert c.patch(f"/api/users/{rival.pk}/", {"is_active": False}, format="json").status_code == 404  # other tenant


def test_funder_sees_an_engagement_only_after_it_is_linked_and_published(world, eng):
    c = api(world.lead)
    assert c.post(f"/api/engagements/{eng['id']}/funders/", {"funder": world.client.pk}, format="json").status_code == 400  # not a funder
    linked = c.post(f"/api/engagements/{eng['id']}/funders/", {"funder": world.funder.pk}, format="json").json()
    assert [f["name"] for f in linked] == ["Waste Fund"]
    assert api(world.funder_user).get("/api/engagements/").json() == []  # not published yet
    from apps.assessments.models import Engagement

    Engagement.objects.filter(pk=eng["id"]).update(status="published")
    assert len(api(world.funder_user).get("/api/engagements/").json()) == 1
    c.post(f"/api/engagements/{eng['id']}/funders/", {"funder": world.funder.pk, "action": "remove"}, format="json")
    assert api(world.funder_user).get("/api/engagements/").json() == []


def test_resend_link_works(world):
    c = api(world.lead)
    created = c.post("/api/users/", {"username": "kim", "email": "kim@x.test", "role": "client_viewer", "organisation": world.client.pk},
                     format="json").json()
    n = len(mail.outbox)
    assert c.post(f"/api/users/{created['id']}/").status_code == 204 and len(mail.outbox) == n + 1


def test_an_unused_organisation_can_be_deleted_but_one_in_use_cannot(world, doc_table):
    from apps.core.models import AuditLog
    c = api(world.lead)
    mistake = c.post("/api/organisations/", {"name": "Added by mistake", "kind": "client"}, format="json").json()
    assert api(world.assessor).delete(f"/api/organisations/{mistake['id']}/").status_code == 403
    assert c.delete(f"/api/organisations/{mistake['id']}/").status_code == 204
    assert not Organisation.objects.filter(pk=mistake["id"]).exists()
    assert AuditLog.objects.filter(action="delete_organisation").exists()
    assert c.delete(f"/api/organisations/{mistake['id']}/").status_code == 404
    r = c.delete(f"/api/organisations/{world.client.pk}/")  # has people and engagements
    assert r.status_code == 400 and "cannot be deleted" in str(r.json())
    assert Organisation.objects.filter(pk=world.client.pk).exists()
    other = Organisation.objects.create(name="Other Firm", kind="consultancy")
    theirs = Organisation.objects.create(name="Their Client", kind="client", parent=other)
    assert c.delete(f"/api/organisations/{theirs.pk}/").status_code == 404  # another consultancy's record


def test_a_user_edits_their_profile_but_not_username_role_or_a_taken_email(world):
    c = api(world.assessor)
    r = c.patch("/api/auth/profile/", {"first_name": "Ann", "last_name": "Lee", "email": "ann.new@x.test",
                                       "role": "methodology_admin", "username": "root"}, format="json")
    assert r.status_code == 200 and r.json()["email"] == "ann.new@x.test"
    world.assessor.refresh_from_db()
    assert (world.assessor.first_name, world.assessor.role, world.assessor.username) == ("Ann", "assessor", "ann")
    assert c.patch("/api/auth/profile/", {"email": "rev@x.test"}, format="json").status_code == 400  # someone else's
    assert c.patch("/api/auth/profile/", {"email": "not-an-email"}, format="json").status_code == 400
    assert APIClient().get("/api/auth/profile/").status_code in (401, 403)


def test_change_password_needs_the_current_one_and_a_strong_new_one(world):
    c = APIClient()
    assert c.login(username="ann", password="pw-12345-xyz")
    url = "/api/auth/change-password/"
    assert c.post(url, {"current_password": "wrong", "new_password": "Str0ng-Pass-9x!"}, format="json").status_code == 400
    assert c.post(url, {"current_password": "pw-12345-xyz", "new_password": "12345678"}, format="json").status_code == 400
    assert c.post(url, {"current_password": "pw-12345-xyz", "new_password": "pw-12345-xyz"}, format="json").status_code == 400
    assert c.post(url, {"current_password": "pw-12345-xyz", "new_password": "Str0ng-Pass-9x!"}, format="json").status_code == 204
    assert User.objects.get(username="ann").check_password("Str0ng-Pass-9x!")
    assert c.get("/api/auth/me/").json()["username"] == "ann"  # this session stays signed in


def test_forgot_password_emails_a_one_time_link_and_never_reveals_who_exists(world):
    anon = APIClient()
    n = len(mail.outbox)
    assert anon.post("/api/auth/forgot-password/", {"identifier": "nobody"}, format="json").status_code == 204
    assert len(mail.outbox) == n
    assert anon.post("/api/auth/forgot-password/", {"identifier": "ANN@x.test"}, format="json").status_code == 204
    assert mail.outbox[-1].to == ["ann@x.test"] and "Reset your" in mail.outbox[-1].subject
    uid, token = link_from_mail()
    assert anon.post("/api/auth/set-password/", {"uid": uid, "token": token, "password": "Str0ng-Pass-9x!"}, format="json").status_code == 204
    assert anon.post("/api/auth/set-password/", {"uid": uid, "token": token, "password": "An0ther-Pass-7y!"}, format="json").status_code == 400
    world.assessor.is_active = False
    world.assessor.save()
    n = len(mail.outbox)
    anon.post("/api/auth/forgot-password/", {"identifier": "ann"}, format="json")
    assert len(mail.outbox) == n  # deactivated accounts get nothing


def test_create_user_command_makes_admin_logins_once(world):
    from django.core.management import call_command
    call_command("create_user", "a@x.test", "b@x.test", "--password", "Str0ng-Pass-9x!")
    u = User.objects.get(username="a@x.test")
    assert u.role == "methodology_admin" and u.organisation == world.scm and u.check_password("Str0ng-Pass-9x!")
    call_command("create_user", "a@x.test", "--password", "An0ther-Pass-7y!")
    assert User.objects.get(username="a@x.test").check_password("Str0ng-Pass-9x!")  # not changed without --reset
    call_command("create_user", "a@x.test", "--password", "An0ther-Pass-7y!", "--reset")
    assert User.objects.get(username="a@x.test").check_password("An0ther-Pass-7y!")


def test_an_administrator_edits_a_users_name_email_and_username(world):
    c = api(world.lead)
    r = c.patch(f"/api/users/{world.assessor.pk}/", {"first_name": "Ann", "email": "ann.new@x.test", "username": "ann2"}, format="json")
    assert r.status_code == 200 and r.json()["username"] == "ann2" and r.json()["first_name"] == "Ann"
    assert c.patch(f"/api/users/{world.assessor.pk}/", {"username": "rev"}, format="json").status_code == 400  # taken
    assert c.patch(f"/api/users/{world.assessor.pk}/", {"email": "rev@x.test"}, format="json").status_code == 400
    assert c.patch(f"/api/users/{world.assessor.pk}/", {"email": "bad"}, format="json").status_code == 400
    assert api(world.assessor).patch(f"/api/users/{world.assessor.pk}/", {"first_name": "X"}, format="json").status_code == 403
