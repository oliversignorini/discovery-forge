from rest_framework.routers import DefaultRouter

from .views import ProposedActionViewSet

router = DefaultRouter()
router.register("proposals", ProposedActionViewSet, basename="proposed-action")

urlpatterns = router.urls
