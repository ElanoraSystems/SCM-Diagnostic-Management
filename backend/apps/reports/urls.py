from django.urls import path

from . import views as v

E = "engagements/<int:pk>/reports/"
urlpatterns = [
    path(E, v.Reports.as_view()),
    path(E + "<int:rid>/approve/", v.ReportApprove.as_view()),
    path(E + "<int:rid>/edit/", v.ReportEdit.as_view()),
    path(E + "<int:rid>/download/<str:fmt>/", v.ReportDownload.as_view()),
]
