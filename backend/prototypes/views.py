from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from common.permissions import ReadAnyWriteReviewer

from .filters import AgentPrototypeFilter
from .models import AgentPrototype, EvaluationResult, EvaluationRun, PromptVersion, TestCase, Tool
from .serializers import (
    AgentPrototypeSerializer,
    EvaluationResultSerializer,
    EvaluationRunSerializer,
    PromptVersionSerializer,
    TestCaseSerializer,
    ToolSerializer,
)


class AgentPrototypeViewSet(ModelViewSet):
    queryset = AgentPrototype.objects.select_related("opportunity").all()
    serializer_class = AgentPrototypeSerializer
    permission_classes = [ReadAnyWriteReviewer]
    filterset_class = AgentPrototypeFilter


class ToolViewSet(ModelViewSet):
    queryset = Tool.objects.all()
    serializer_class = ToolSerializer
    permission_classes = [ReadAnyWriteReviewer]


class PromptVersionViewSet(ModelViewSet):
    queryset = PromptVersion.objects.select_related("prototype").all()
    serializer_class = PromptVersionSerializer
    permission_classes = [ReadAnyWriteReviewer]


class TestCaseViewSet(ModelViewSet):
    queryset = TestCase.objects.select_related("prototype", "supersedes").all()
    serializer_class = TestCaseSerializer
    permission_classes = [ReadAnyWriteReviewer]


class EvaluationRunViewSet(ReadOnlyModelViewSet):
    queryset = EvaluationRun.objects.select_related("prototype", "prompt_version").all()
    serializer_class = EvaluationRunSerializer


class EvaluationResultViewSet(ReadOnlyModelViewSet):
    queryset = EvaluationResult.objects.select_related("run", "test_case").all()
    serializer_class = EvaluationResultSerializer
