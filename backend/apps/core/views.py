from django.contrib.auth import authenticate, login, logout
from django.db import connection
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AuditLog
from .security import LoginThrottle


def _me(user):
    org = user.organisation
    return {
        "id": user.pk,
        "username": user.username,
        "role": user.role,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "organisation": {"id": org.pk, "name": org.name, "kind": org.kind} if org else None,
    }


class Health(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        """Liveness plus a database check, so load balancers and containers only route to a working instance."""
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1")
        except Exception:
            return Response({"status": "database unavailable"}, status=503)
        return Response({"status": "ok"})


@method_decorator(ensure_csrf_cookie, name="dispatch")
class Csrf(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class Login(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginThrottle]

    def post(self, request):
        user = authenticate(
            request,
            username=request.data.get("username", ""),
            password=request.data.get("password", ""),
        )
        if user is None or not user.is_active:
            return Response({"detail": "Invalid credentials"}, status=400)
        login(request, user)
        AuditLog.record(user, "login", user)
        return Response(_me(user))


class Logout(APIView):
    def post(self, request):
        AuditLog.record(request.user, "logout", request.user)
        logout(request)
        return Response(status=204)


class Me(APIView):
    """200 with the user, or 200 with null when signed out, so the browser console stays clean."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(_me(request.user) if request.user.is_authenticated else None)
