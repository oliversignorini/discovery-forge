from rest_framework.routers import DefaultRouter

from .views import PatternExampleViewSet, ReusablePatternViewSet

router = DefaultRouter()
router.register("patterns", ReusablePatternViewSet, basename="pattern")
router.register("pattern-examples", PatternExampleViewSet, basename="pattern-example")

urlpatterns = router.urls
