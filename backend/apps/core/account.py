"""Your own account: edit your profile, change your password, and the "forgot password" email link.
The reset link is the same one-time link used to set a first password (auth/set-password/)."""

from django.conf import settings
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db.models import Q
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from .models import AuditLog, User


class ForgotThrottle(AnonRateThrottle):
    scope = "forgot"


class PasswordChangeThrottle(UserRateThrottle):
    scope = "pwchange"


def profile_dict(u):
    org = u.organisation
    return {"id": u.pk, "username": u.username, "role": u.role, "email": u.email,
            "first_name": u.first_name, "last_name": u.last_name,
            "organisation": {"id": org.pk, "name": org.name, "kind": org.kind} if org else None}


class Profile(APIView):
    def get(self, request):
        return Response(profile_dict(request.user))

    def patch(self, request):
        """Name and email only: the username, role and organisation are set by an administrator."""
        u, d, errors = request.user, request.data, {}
        for f, n in (("first_name", 150), ("last_name", 150)):
            if f in d:
                val = str(d[f] or "").strip()
                if len(val) > n:
                    errors[f] = f"At most {n} characters."
                else:
                    setattr(u, f, val)
        if "email" in d:
            email = str(d["email"] or "").strip()
            try:
                if email:
                    validate_email(email)
                if email and User.objects.filter(email__iexact=email).exclude(pk=u.pk).exists():
                    errors["email"] = "Another account already uses this email address."
                else:
                    u.email = email
            except DjangoValidationError:
                errors["email"] = "Enter a valid email address."
        if errors:
            raise ValidationError(errors)
        u.save(update_fields=["first_name", "last_name", "email"])
        AuditLog.record(u, "update_profile", u, {"fields": [f for f in ("first_name", "last_name", "email") if f in d]})
        return Response(profile_dict(u))


class ChangePassword(APIView):
    throttle_classes = [PasswordChangeThrottle]

    def post(self, request):
        u, d = request.user, request.data
        if not u.check_password(str(d.get("current_password", ""))):
            raise ValidationError({"current_password": "That is not your current password."})
        new = str(d.get("new_password", ""))
        if new == str(d.get("current_password", "")):
            raise ValidationError({"new_password": "Choose a password different from the current one."})
        try:
            validate_password(new, u)
        except DjangoValidationError as e:
            raise ValidationError({"new_password": list(e.messages)})
        u.set_password(new)
        u.save()
        update_session_auth_hash(request, u)  # keep this session signed in; other sessions end
        AuditLog.record(u, "change_password", u)
        return Response(status=204)


class ForgotPassword(APIView):
    """Always answers 204, so it cannot be used to find out which usernames or emails exist."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ForgotThrottle]

    def post(self, request):
        ident = str(request.data.get("identifier", "")).strip()[:254]
        if ident:
            for user in User.objects.filter(Q(username__iexact=ident) | Q(email__iexact=ident), is_active=True).exclude(email="")[:3]:
                uid = urlsafe_base64_encode(force_bytes(user.pk))
                link = f"{settings.PUBLIC_URL}/#/set-password/{uid}/{default_token_generator.make_token(user)}"
                send_mail("Reset your SCM Diagnostic System password",
                          f"Hello {user.username},\n\nSomeone asked to reset the password for this account. "
                          f"If it was you, choose a new password here:\n{link}\n\n"
                          "The link works once and expires in a few days. If it was not you, ignore this email: "
                          "your password has not changed.", settings.DEFAULT_FROM_EMAIL, [user.email])
                AuditLog.record(user, "forgot_password", user)
        return Response(status=204)
