"""Onboarding: client and funder organisations, users, funder links to engagements, and the set-password link.
New users never get a password from us: they receive a one-time link and choose their own."""

from apps.core import validate as v
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AuditLog, Organisation, User
from .security import STAFF_ROLES, LoginThrottle, require_role

ADMIN_ROLES = ("engagement_lead", "methodology_admin")
ROLES_FOR = {"consultancy": STAFF_ROLES, "client": {"client_viewer", "client_contributor"}, "funder": {"funder_viewer"}}


def org_dict(o):
    return {"id": o.pk, "name": o.name, "kind": o.kind}


def org_usage(o):
    """How much depends on an organisation; its type can only change while nothing does."""
    from apps.assessments.models import Engagement

    return {"people": o.users.count(),
            "engagements": Engagement.objects.filter(Q(client=o) | Q(funders=o)).distinct().count()}


def user_dict(u):
    return {"id": u.pk, "username": u.username, "email": u.email, "first_name": u.first_name, "last_name": u.last_name,
            "role": u.role, "is_active": u.is_active,
            "organisation": org_dict(u.organisation) if u.organisation else None,
            "has_password": u.has_usable_password()}


def tenant_orgs(admin):
    """The consultancy itself plus the clients and funders that belong to it."""
    t = admin.organisation
    return Organisation.objects.filter(Q(pk=t.pk) | Q(parent=t))


def send_setup_link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = f"{settings.PUBLIC_URL}/#/set-password/{uid}/{default_token_generator.make_token(user)}"
    send_mail("Set your SCM Diagnostic System password",
              f"Hello {user.username},\n\nAn account has been created for you. Choose your password here:\n{link}\n\n"
              "The link works once and expires in a few days.", settings.DEFAULT_FROM_EMAIL, [user.email])


class Organisations(APIView):
    def get(self, request):
        require_role(request.user, *ADMIN_ROLES)
        qs = Organisation.objects.filter(parent=request.user.organisation).order_by("kind", "name")
        return Response([org_dict(o) | org_usage(o) for o in qs])

    def post(self, request):
        require_role(request.user, *ADMIN_ROLES)
        name, kind = (request.data.get("name") or "").strip(), request.data.get("kind")
        if not name or kind not in ("client", "funder"):
            raise ValidationError({"detail": "A name and a kind (client or funder) are required."})
        if Organisation.objects.filter(parent=request.user.organisation, kind=kind, name__iexact=name).exists():
            raise ValidationError({"name": "That organisation already exists."})
        o = Organisation.objects.create(name=name, kind=kind, parent=request.user.organisation)
        AuditLog.record(request.user, "create_organisation", o, {"kind": kind})
        return Response(org_dict(o), status=201)


class OrganisationOne(APIView):
    """Rename a client or funder, or correct its type (only while no people or engagements depend on it)."""

    def patch(self, request, oid):
        require_role(request.user, *ADMIN_ROLES)
        o = get_object_or_404(Organisation, pk=oid, parent=request.user.organisation)
        name, kind = (request.data.get("name", o.name) or "").strip(), request.data.get("kind", o.kind)
        if not name:
            raise ValidationError({"name": "A name is required."})
        if kind not in ("client", "funder"):
            raise ValidationError({"kind": "The type must be client or funder."})
        if Organisation.objects.filter(parent=o.parent, kind=kind, name__iexact=name).exclude(pk=o.pk).exists():
            raise ValidationError({"name": "That organisation already exists."})
        if kind != o.kind:
            use = org_usage(o)
            if use["people"] or use["engagements"]:
                raise ValidationError({"kind": f"{o.name} already has {use['people']} people and {use['engagements']} engagements, "
                                               "so its type can no longer change."})
        o.name, o.kind = name, kind
        o.save()
        AuditLog.record(request.user, "update_organisation", o, {"name": name, "kind": kind})
        return Response(org_dict(o) | org_usage(o))

    def delete(self, request, oid):
        """Only a company or funder nothing depends on can be removed; otherwise its people and engagements come first."""
        require_role(request.user, *ADMIN_ROLES)
        o = get_object_or_404(Organisation, pk=oid, parent=request.user.organisation)
        use = org_usage(o)
        if use["people"] or use["engagements"]:
            raise ValidationError({"detail": f"{o.name} has {use['people']} people and {use['engagements']} engagements, so it cannot be "
                                             "deleted. Deactivate its people instead; engagements are kept as the record."})
        AuditLog.record(request.user, "delete_organisation", o, {"name": o.name, "kind": o.kind})
        try:
            o.delete()
        except ProtectedError:
            raise ValidationError({"detail": f"{o.name} is still referenced by other records, so it cannot be deleted."})
        return Response(status=204)


class Users(APIView):
    def get(self, request):
        require_role(request.user, *ADMIN_ROLES)
        qs = User.objects.filter(organisation__in=tenant_orgs(request.user)).select_related("organisation").order_by("username")
        return Response([user_dict(u) for u in qs])

    def post(self, request):
        require_role(request.user, *ADMIN_ROLES)
        d = request.data
        username, email, role = v.text(d.get("username"), "username", 150), v.text(d.get("email"), "email", 254), d.get("role")
        org = tenant_orgs(request.user).filter(pk=d.get("organisation") or request.user.organisation.pk).first()
        if org is None:
            raise ValidationError({"organisation": "Unknown organisation."})
        if not isinstance(role, str) or role not in ROLES_FOR[org.kind]:
            raise ValidationError({"role": f"A {org.kind} user must have one of: {', '.join(sorted(ROLES_FOR[org.kind]))}."})
        if not username or not v.EMAIL.fullmatch(email):
            raise ValidationError({"detail": "A username and a valid email are required."})
        if not v.USERNAME.fullmatch(username):
            raise ValidationError({"username": "Use letters, numbers and . @ + - _ only (no spaces)."})
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError({"username": "That username is taken."})
        u = User(username=username, email=email, role=role, organisation=org)
        u.set_unusable_password()
        u.save()
        send_setup_link(u)
        AuditLog.record(request.user, "create_user", u, {"role": role, "organisation": org.pk})
        return Response(user_dict(u), status=201)


class UserOne(APIView):
    def _user(self, request, uid):
        return get_object_or_404(User.objects.filter(organisation__in=tenant_orgs(request.user)), pk=uid)

    def patch(self, request, uid):
        require_role(request.user, *ADMIN_ROLES)
        u = self._user(request, uid)
        if "is_active" in request.data:
            if u.pk == request.user.pk and not request.data["is_active"]:
                raise ValidationError({"detail": "You cannot deactivate your own account."})
            u.is_active = bool(request.data["is_active"])
        errors = {}
        if "username" in request.data:
            name = v.text(request.data["username"], "username", 150)
            if not v.USERNAME.fullmatch(name):
                errors["username"] = "Use letters, numbers and . @ + - _ only (no spaces)."
            elif User.objects.filter(username__iexact=name).exclude(pk=u.pk).exists():
                errors["username"] = "That username is taken."
            else:
                u.username = name
        if "email" in request.data:
            email = v.text(request.data["email"], "email", 254)
            if email and not v.EMAIL.fullmatch(email):
                errors["email"] = "Enter a valid email address."
            elif email and User.objects.filter(email__iexact=email).exclude(pk=u.pk).exists():
                errors["email"] = "Another account already uses this email address."
            else:
                u.email = email
        for f in ("first_name", "last_name"):
            if f in request.data:
                u.__dict__[f] = v.text(request.data[f], f, 150)
        if errors:
            raise ValidationError(errors)
        if "role" in request.data:
            if u.pk == request.user.pk and request.data["role"] != u.role:
                raise ValidationError({"role": "You cannot change your own role. Ask another administrator."})
            if not isinstance(request.data["role"], str) or request.data["role"] not in ROLES_FOR[u.organisation.kind]:
                raise ValidationError({"role": "That role does not fit this user's organisation."})
            u.role = request.data["role"]
        u.save()
        AuditLog.record(request.user, "update_user", u, {k: str(v) for k, v in request.data.items()})
        return Response(user_dict(u))

    def post(self, request, uid):  # resend the set-password link
        require_role(request.user, *ADMIN_ROLES)
        u = self._user(request, uid)
        send_setup_link(u)
        return Response(status=204)


class EngagementFunders(APIView):
    """Link or unlink a funder organisation to an engagement; funders see only linked, published engagements."""

    def _eng(self, request, pk):
        from apps.assessments.views import load

        require_role(request.user, *ADMIN_ROLES)
        return load(request, pk, staff=True)

    def get(self, request, pk):
        return Response([org_dict(o) for o in self._eng(request, pk).funders.all()])

    def post(self, request, pk):
        eng = self._eng(request, pk)
        funder = Organisation.objects.filter(pk=request.data.get("funder"), kind="funder", parent=request.user.organisation).first()
        if funder is None:
            raise ValidationError({"funder": "Unknown funder."})
        action = request.data.get("action", "add")
        (eng.funders.add if action == "add" else eng.funders.remove)(funder)
        AuditLog.record(request.user, f"funder_{action}", eng, {"funder": funder.pk})
        return Response([org_dict(o) for o in eng.funders.all()])


class SetPassword(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        try:
            user = User.objects.get(pk=urlsafe_base64_decode(request.data.get("uid", "")).decode())
        except (User.DoesNotExist, ValueError, TypeError, UnicodeDecodeError):
            user = None
        if user is None or not default_token_generator.check_token(user, request.data.get("token", "")):
            raise ValidationError({"detail": "This link is invalid or has expired. Ask your administrator for a new one."})
        try:
            validate_password(request.data.get("password", ""), user)
        except DjangoValidationError as e:
            raise ValidationError({"password": list(e.messages)})
        user.set_password(request.data.get("password", ""))
        user.save()
        AuditLog.record(user, "set_password", user)
        return Response(status=204)
