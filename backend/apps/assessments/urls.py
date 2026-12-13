from django.urls import path

from . import views as v

E = "engagements/<int:pk>/"
urlpatterns = [
    path("methodology/current/", v.Catalogue.as_view()),
    path("clients/", v.Clients.as_view()),
    path("engagements/", v.EngagementList.as_view()),
    path(E, v.EngagementDetail.as_view()),
    path(E + "tracking/", v.Tracking.as_view()),
    path(E + "responses/", v.Responses.as_view()),
    path(E + "responses/<str:code>/", v.ResponseOne.as_view()),
    path(E + "responses/<str:code>/approve-na/", v.ApproveNA.as_view()),
    path(E + "domains/<str:code>/not-applicable/", v.DomainNA.as_view()),
    path(E + "domains/<str:code>/not-applicable/approve/", v.ApproveDomainNA.as_view()),
    path(E + "prefill-scores/", v.PrefillScores.as_view()),
    path(E + "evidence/", v.EvidenceList.as_view()),
    path(E + "evidence/<int:eid>/", v.EvidenceOne.as_view()),
    path(E + "evidence/<int:eid>/download/", v.EvidenceDownload.as_view()),
    path(E + "evidence/<int:eid>/verify/", v.EvidenceVerify.as_view()),
    path(E + "gates/", v.Gates.as_view()),
    path(E + "gates/<str:code>/", v.GateOne.as_view()),
    path(E + "calculate/", v.Calculate.as_view()),
    path(E + "dashboard/", v.Dashboard.as_view()),
    path(E + "movement/", v.Movement.as_view()),
    path(E + "blockers/", v.Blockers.as_view()),
    path(E + "transition/", v.Transition.as_view()),
    path(E + "events/", v.Events.as_view()),
    path(E + "comments/", v.Comments.as_view()),
    path(E + "comments/<int:cid>/resolve/", v.CommentResolve.as_view()),
    path(E + "audit/", v.Audit.as_view()),
]
