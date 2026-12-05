from django.urls import path

from . import views as v

urlpatterns = [
    path("p/start/", v.Start.as_view()),
    path("p/questionnaire/", v.Questionnaire.as_view()),
    path("p/consent/", v.Consent.as_view()),
    path("p/answers/", v.Answers.as_view()),
    path("p/check/", v.Check.as_view()),
    path("p/help/", v.Help.as_view()),
    path("p/submit/", v.Submit.as_view()),
    path("engagements/<int:pk>/invitations/", v.Invitations.as_view()),
    path("engagements/<int:pk>/invitations/<int:iid>/", v.AssistedView.as_view()),
    path("engagements/<int:pk>/invitations/<int:iid>/answers/", v.AssistedAnswers.as_view()),
    path("engagements/<int:pk>/invitations/<int:iid>/resend/", v.Resend.as_view()),
    path("engagements/<int:pk>/invitations/<int:iid>/revoke/", v.Revoke.as_view()),
]
