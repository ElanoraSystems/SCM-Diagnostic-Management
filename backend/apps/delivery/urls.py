from django.urls import path

from . import views as v

E = "engagements/<int:pk>/"
urlpatterns = [
    path(E + "findings/", v.Findings.as_view()),
    path(E + "findings/<int:fid>/", v.FindingOne.as_view()),
    path(E + "findings/<int:fid>/causes/", v.Causes.as_view()),
    path(E + "findings/<int:fid>/causes/<int:cid>/", v.Causes.as_view()),
    path(E + "findings/<int:fid>/responses/", v.MgmtResponses.as_view()),
    path(E + "findings/<int:fid>/responses/<int:rid>/review/", v.MgmtReview.as_view()),
    path(E + "risk/", v.Risk.as_view()),
    path(E + "programme-sites/", v.ProgrammeSites.as_view()),
    path(E + "programme-sites/<int:sid>/", v.ProgrammeSiteOne.as_view()),
    path(E + "authored-risks/", v.AuthoredRisks.as_view()),
    path(E + "authored-risks/<int:rid>/", v.AuthoredRiskOne.as_view()),
    path(E + "evidence-requests/", v.EvidenceRequests.as_view()),
    path(E + "evidence-requests/<int:qid>/", v.EvidenceRequestOne.as_view()),
    path(E + "recommend/", v.Recommend.as_view()),
    path(E + "interventions/", v.Interventions.as_view()),
    path(E + "interventions/<int:iid>/", v.InterventionOne.as_view()),
    path(E + "interventions/<int:iid>/decide/", v.InterventionDecide.as_view()),
    path(E + "kpis/", v.KPIs.as_view()),
    path(E + "flow/", v.Flow.as_view()),
    path(E + "beneficiaries/", v.Beneficiaries.as_view()),
    path(E + "beneficiaries/<int:bid>/competency/", v.Competency.as_view()),
    path(E + "beneficiaries/<int:bid>/idp/", v.IDP.as_view()),
    path(E + "plans/", v.Plans.as_view()),
    path(E + "plans/<int:plid>/approve/", v.PlanApprove.as_view()),
    path(E + "plans/<int:plid>/actions/<int:aid>/", v.PlanActionOne.as_view()),
    path(E + "baseline/", v.Baseline.as_view()),
    path(E + "readiness/", v.Readiness.as_view()),
    path(E + "export/", v.Export.as_view()),
    path("funding/handoff/<int:pk>/", v.Handoff.as_view()),
    path("imports/validate/<int:pk>/", v.ImportValidate.as_view()),
    path("imports/commit/<int:pk>/", v.ImportCommit.as_view()),
    path("portfolio/", v.Portfolio.as_view()),
]
