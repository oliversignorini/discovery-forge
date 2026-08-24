from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    AgentPrototypeViewSet,
    EvaluatePrototypeView,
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

urlpatterns = [
    path("prototypes/<int:pk>/evaluate/", EvaluatePrototypeView.as_view(), name="prototype-evaluate"),
    *router.urls,
]
