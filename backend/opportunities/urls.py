from rest_framework.routers import DefaultRouter

from .views import AutomationOpportunityViewSet, HumanReviewViewSet, OpportunityScoreViewSet

router = DefaultRouter()
router.register("opportunities", AutomationOpportunityViewSet, basename="opportunity")
router.register("opportunity-scores", OpportunityScoreViewSet, basename="opportunity-score")
router.register("human-reviews", HumanReviewViewSet, basename="human-review")

urlpatterns = router.urls
