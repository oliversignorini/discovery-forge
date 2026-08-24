from django.urls import path

from .views import OpportunityScoreView

urlpatterns = [
    path("opportunities/<int:pk>/score/", OpportunityScoreView.as_view(), name="opportunity-score"),
]
