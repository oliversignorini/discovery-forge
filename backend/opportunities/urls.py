from django.urls import path

from rest_framework.routers import DefaultRouter

from .views import (
    AutomationOpportunityViewSet,
    HumanReviewViewSet,
    OpportunityScoreView,
    OpportunityScoreViewSet,
)

router = DefaultRouter()
router.register("opportunities", AutomationOpportunityViewSet, basename="opportunity")
router.register("opportunity-scores", OpportunityScoreViewSet, basename="opportunity-score")
router.register("human-reviews", HumanReviewViewSet, basename="human-review")

urlpatterns = [
    path("opportunities/<int:pk>/score/", OpportunityScoreView.as_view(), name="opportunity-score"),
    *router.urls,
]
