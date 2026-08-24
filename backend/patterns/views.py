from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from common.permissions import ReadAnyWriteReviewer

from .filters import ReusablePatternFilter
from .models import PatternExample, ReusablePattern
from .serializers import (
    EmergingShapeGroupSerializer,
    PatternExampleSerializer,
    ReusablePatternSerializer,
)
from .services.emerging import DEFAULT_MIN_BUSINESS_UNITS, find_shape_groups


class ReusablePatternViewSet(ModelViewSet):
    queryset = ReusablePattern.objects.all()
    serializer_class = ReusablePatternSerializer
    # analysts reach patterns via ProposedAction (§6); direct writes are
    # reviewer/admin only — see the `api` worktree report.
    permission_classes = [ReadAnyWriteReviewer]
    filterset_class = ReusablePatternFilter


class PatternExampleViewSet(ModelViewSet):
    queryset = PatternExample.objects.select_related("pattern", "target_content_type").all()
    serializer_class = PatternExampleSerializer
    permission_classes = [ReadAnyWriteReviewer]



class EmergingPatternsView(APIView):
    """Cross-workspace analysis: AutomationOpportunity rows grouped by
    (ai_role, human_in_loop_required) "shape", flagged as emerging only once
    that shape recurs across `min_business_units` distinct business units.
    See patterns.services.emerging for the honesty rule this enforces."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "min_business_units",
                int,
                required=False,
                description="Business units a shape must span to count as emerging "
                f"(default {DEFAULT_MIN_BUSINESS_UNITS}).",
            )
        ],
        responses=EmergingShapeGroupSerializer(many=True),
    )
    def get(self, request):
        min_business_units = int(
            request.query_params.get("min_business_units", DEFAULT_MIN_BUSINESS_UNITS)
        )
        groups = find_shape_groups(min_business_units=min_business_units)
        serializer = EmergingShapeGroupSerializer(groups, many=True)
        return Response({"min_business_units": min_business_units, "groups": serializer.data})
