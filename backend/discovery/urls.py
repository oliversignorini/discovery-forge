from rest_framework.routers import DefaultRouter

from .views import (
    BusinessUnitViewSet,
    ControlViewSet,
    PainPointViewSet,
    SystemViewSet,
    WorkflowStepViewSet,
    WorkflowViewSet,
)

router = DefaultRouter()
router.register("business-units", BusinessUnitViewSet, basename="business-unit")
router.register("systems", SystemViewSet, basename="system")
router.register("workflows", WorkflowViewSet, basename="workflow")
router.register("workflow-steps", WorkflowStepViewSet, basename="workflow-step")
router.register("pain-points", PainPointViewSet, basename="pain-point")
router.register("controls", ControlViewSet, basename="control")

urlpatterns = router.urls
