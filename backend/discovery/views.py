from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from common.permissions import ReadAnyWriteAnalyst

from .filters import PainPointFilter, WorkflowFilter, WorkflowStepFilter
from .models import BusinessUnit, Control, PainPoint, System, Workflow, WorkflowStep
from .serializers import (
    BusinessUnitSerializer,
    ControlSerializer,
    PainPointSerializer,
    ReorderStepsSerializer,
    SystemSerializer,
    WorkflowSerializer,
    WorkflowStepSerializer,
)
from .services.steps import reorder_steps as reorder_steps_service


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

    @extend_schema(request=ReorderStepsSerializer, responses=WorkflowStepSerializer(many=True))
    @action(detail=True, methods=["post"], url_path="reorder-steps")
    def reorder_steps(self, request, pk=None):
        """Renumbers this workflow's steps via discovery.services.steps.reorder_steps —
        never client-side, so the (workflow, sequence) unique constraint can't collide."""
        workflow = get_object_or_404(Workflow, pk=pk)
        serializer = ReorderStepsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reorder_steps_service(workflow, serializer.validated_data["ordered_step_ids"])
        except ValueError as exc:
            raise serializers.ValidationError({"ordered_step_ids": str(exc)}) from exc
        # drf-spectacular documents any many=True serializer response on a paginated
        # viewset as a cursor page (it can't tell this action never paginates), so the
        # response shape matches that documented contract instead of fighting it.
        steps = workflow.steps.select_related("system").all()
        return Response(
            {
                "next": None,
                "previous": None,
                "results": WorkflowStepSerializer(steps, many=True).data,
            }
        )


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
