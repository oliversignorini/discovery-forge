from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AutomationOpportunity
from .permissions import CanScoreOpportunity
from .serializers import OpportunityScoreSerializer
from .services.scoring import compute_and_save_score


class OpportunityScoreView(APIView):
    """POST /api/opportunities/{id}/score/ — recompute and append an
    OpportunityScore (design §10). The only endpoint this worktree owns."""

    permission_classes = [CanScoreOpportunity]
    serializer_class = OpportunityScoreSerializer

    @extend_schema(request=None, responses=OpportunityScoreSerializer)
    def post(self, request, pk):
        opportunity = get_object_or_404(AutomationOpportunity, pk=pk)
        score = compute_and_save_score(opportunity)
        serializer = OpportunityScoreSerializer(score)
        return Response(serializer.data, status=201)
