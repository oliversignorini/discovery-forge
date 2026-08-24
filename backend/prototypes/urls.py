from rest_framework.routers import DefaultRouter

from .views import (
    AgentPrototypeViewSet,
    EvaluationResultViewSet,
    EvaluationRunViewSet,
    PromptVersionViewSet,
    TestCaseViewSet,
    ToolViewSet,
)

router = DefaultRouter()
router.register("prototypes", AgentPrototypeViewSet, basename="prototype")
router.register("tools", ToolViewSet, basename="tool")
router.register("prompt-versions", PromptVersionViewSet, basename="prompt-version")
router.register("test-cases", TestCaseViewSet, basename="test-case")
router.register("evaluation-runs", EvaluationRunViewSet, basename="evaluation-run")
router.register("evaluation-results", EvaluationResultViewSet, basename="evaluation-result")

urlpatterns = router.urls
