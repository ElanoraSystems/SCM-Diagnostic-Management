from django.urls import path

from . import account, onboarding, views

urlpatterns = [
    path("health/", views.Health.as_view()),
    path("auth/csrf/", views.Csrf.as_view()),
    path("auth/login/", views.Login.as_view()),
    path("auth/logout/", views.Logout.as_view()),
    path("auth/me/", views.Me.as_view()),
    path("auth/profile/", account.Profile.as_view()),
    path("auth/change-password/", account.ChangePassword.as_view()),
    path("auth/forgot-password/", account.ForgotPassword.as_view()),
    path("auth/set-password/", onboarding.SetPassword.as_view()),
    path("organisations/", onboarding.Organisations.as_view()),
    path("organisations/<int:oid>/", onboarding.OrganisationOne.as_view()),
    path("users/", onboarding.Users.as_view()),
    path("users/<int:uid>/", onboarding.UserOne.as_view()),
    path("engagements/<int:pk>/funders/", onboarding.EngagementFunders.as_view()),
]
