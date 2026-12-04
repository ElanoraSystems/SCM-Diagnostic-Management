from django.urls import path

from . import settings_api as s

urlpatterns = [
    path("lookups/", s.Lookups.as_view()),
    path("settings/versions/", s.Versions.as_view()),
    path("settings/versions/<int:pk>/", s.VersionOne.as_view()),
    path("settings/legal-register/<int:pk>/review/", s.LegalReview.as_view()),
    path("settings/<str:name>/", s.ResourceList.as_view()),
    path("settings/<str:name>/<int:pk>/", s.ResourceOne.as_view()),
]
