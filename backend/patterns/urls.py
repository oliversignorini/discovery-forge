from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import EmergingPatternsView, PatternExampleViewSet, ReusablePatternViewSet

router = DefaultRouter()
router.register("patterns", ReusablePatternViewSet, basename="pattern")
router.register("pattern-examples", PatternExampleViewSet, basename="pattern-example")

urlpatterns = [
    # design §10: GET /api/patterns/emerging/ — listed before the router so the
    # detail route never shadows it.
    path("patterns/emerging/", EmergingPatternsView.as_view(), name="patterns-emerging"),
    *router.urls,
]
