from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed, NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response as R
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from django.shortcuts import get_object_or_404

from apps.assessments.views import load
from apps.core.models import AuditLog
from apps.core.security import require_role

from . import services as s
from .models import Invitation


class OtpThrottle(AnonRateThrottle):
    """A loose ceiling per address. Many participants can share one address (an office, a school, a mobile network)."""
    scope = "otp"


class LinkThrottle(SimpleRateThrottle):
    """The real limit follows the link, not the address: one participant's mistakes never lock out the others."""
    scope = "otp_link"

    def get_cache_key(self, request, view):
        token = request.data.get("token") if hasattr(request.data, "get") else None
        if not isinstance(token, str) or not token:
            return None  # no link given: the per-address ceiling still applies
        return self.cache_format % {"scope": self.scope, "ident": s._h(token)}


class ParticipantAuth(BaseAuthentication):
    """Participants have no account: a signed session token from the one-time code login."""

    def authenticate(self, request):
        tok = request.headers.get("X-Participant-Token")
        if not tok:
            return None
        return (s.invitation_from_session(tok), None)

    def authenticate_header(self, request):
        return "Participant"


class _Participant(APIView):
    authentication_classes = [ParticipantAuth]
    permission_classes = [AllowAny]

    def inv(self, request):
        if not isinstance(request.user, Invitation):
            raise AuthenticationFailed("Open your questionnaire link to sign in.")
        return request.user


class Start(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [OtpThrottle, LinkThrottle]

    def post(self, request):
        session, error = s.start(request.data.get("token", ""), request.data.get("code", ""))
        if error:
            return R({"detail": error}, status=401)
        return R({"session": session})


class Questionnaire(_Participant):
    def get(self, request):
        return R(s.view(self.inv(request), request.query_params.get("lang")))


class Consent(_Participant):
    def post(self, request):
        s.give_consent(self.inv(request), request.data)
        return R(s.view(self.inv(request)))


class Answers(_Participant):
    def put(self, request):
        return R(s.save_answers(self.inv(request), request.data.get("answers", {})))


class Check(_Participant):
    def post(self, request):
        return R(s.part_c_checks({k: a.get("value") for k, a in request.data.get("answers", {}).items()}))


class Help(_Participant):
    def post(self, request):
        s.request_help(self.inv(request))
        return R(status=204)


class Submit(_Participant):
    def post(self, request):
        rs = s.submit(self.inv(request))
        return R({"status": rs.status, "submitted_at": rs.submitted_at})


# ---------------------------------------------------------------- staff
class Invitations(APIView):
    def get(self, request, pk):
        eng = load(request, pk, staff=True)
        return R([{"id": i.pk, "reference": i.beneficiary.reference, "channel": i.channel, "destination": i.destination,
                   "route": i.route, "help_requested": bool(getattr(getattr(i, "response_set", None), "help_requested", False)),
                   "created_at": i.created_at, **s.progress_row(i)}
                  for i in eng.invitations.select_related("beneficiary", "response_set").order_by("-created_at")])

    def post(self, request, pk):
        inv, token = s.invite(request.user, load(request, pk, staff=True), request.data)
        return R({"id": inv.pk, "reference": inv.beneficiary.reference, "dev_token": token}, status=201)


class AssistedView(APIView):
    """Staff read of one invitation's questionnaire, for completing it with the participant."""

    def get(self, request, pk, iid):
        eng = load(request, pk, staff=True)
        inv = eng.invitations.filter(pk=iid).first()
        if inv is None:
            raise NotFound()
        s.ResponseSet.objects.get_or_create(invitation=inv)
        return R(s.view(inv))


class AssistedAnswers(APIView):
    """An officer completes the form on the participant's behalf (recorded as assisted)."""

    def put(self, request, pk, iid):
        eng = load(request, pk, staff=True)
        require_role(request.user, "assessor", "engagement_lead")
        inv = eng.invitations.filter(pk=iid).first()
        if inv is None:
            raise NotFound()
        rs, _ = s.ResponseSet.objects.get_or_create(invitation=inv)
        rs.mode = "assisted"
        rs.save(update_fields=["mode"])
        if request.data.get("consent"):
            s.give_consent(inv, request.data["consent"])
        if request.data.get("answers"):
            s.save_answers(inv, request.data["answers"], by="officer")
        if request.data.get("submit"):
            s.submit(inv)
        return R(s.view(inv))


class Revoke(APIView):
    def post(self, request, pk, iid):
        eng = load(request, pk, staff=True)
        require_role(request.user, "assessor", "engagement_lead")
        inv = get_object_or_404(eng.invitations, pk=iid)
        inv.revoked = True
        inv.save(update_fields=["revoked"])
        AuditLog.record(request.user, "revoke", inv, {})
        return R(status=204)


class Resend(APIView):
    def post(self, request, pk, iid):
        eng = load(request, pk, staff=True)
        inv = eng.invitations.filter(pk=iid).first()
        if inv is None:
            raise NotFound()
        token = s.resend(request.user, inv)
        return R({"id": inv.pk, "dev_token": token})
