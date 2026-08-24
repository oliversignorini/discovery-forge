from rest_framework.viewsets import ModelViewSet

from common.permissions import ReadAnyWriteAnalyst

from .filters import PainPointFilter, WorkflowFilter, WorkflowStepFilter
from .models import BusinessUnit, Control, PainPoint, System, Workflow, WorkflowStep
from .serializers import (
    BusinessUnitSerializer,
    ControlSerializer,
    PainPointSerializer,
    SystemSerializer,
    WorkflowSerializer,
    WorkflowStepSerializer,
)


class BusinessUnitViewSet(ModelViewSet):
    queryset = BusinessUnit.objects.all()
    serializer_class = BusinessUnitSerializer
    permission_classes = [ReadAnyWriteAnalyst]


class SystemViewSet(ModelViewSet):
    queryset = System.objects.all()
    serializer_class = SystemSerializer
    permission_classes = [ReadAnyWriteAnalyst]


class WorkflowViewSet(ModelViewSet):
    queryset = Workflow.objects.select_related("business_unit", "owner").all()
    serializer_class = WorkflowSerializer
    permission_classes = [ReadAnyWriteAnalyst]
    filterset_class = WorkflowFilter


class WorkflowStepViewSet(ModelViewSet):
    queryset = WorkflowStep.objects.select_related("workflow", "system").all()
    serializer_class = WorkflowStepSerializer
    permission_classes = [ReadAnyWriteAnalyst]
    filterset_class = WorkflowStepFilter


class PainPointViewSet(ModelViewSet):
    queryset = PainPoint.objects.select_related("workflow", "step").all()
    serializer_class = PainPointSerializer
    permission_classes = [ReadAnyWriteAnalyst]
    filterset_class = PainPointFilter


class ControlViewSet(ModelViewSet):
    queryset = Control.objects.select_related("step").all()
    serializer_class = ControlSerializer
    permission_classes = [ReadAnyWriteAnalyst]
