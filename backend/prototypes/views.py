from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AgentPrototype
from .serializers import EvaluateRequestSerializer
from .services.runner import run_evaluation


class EvaluateResponseSerializer(serializers.Serializer):
    run_id = serializers.IntegerField()
    status = serializers.CharField()


class EvaluatePrototypeView(APIView):
    """POST /api/prototypes/{id}/evaluate/ — design §10. Enqueues an
    EvaluationRun and returns immediately; the frontend polls for results
    through the api worktree's EvaluationRun/EvaluationResult endpoints.

    Design doesn't specify role-gating for triggering a run, so this only
    requires authentication — see report.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(request=EvaluateRequestSerializer, responses={202: EvaluateResponseSerializer})
    def post(self, request, pk):
        prototype = get_object_or_404(AgentPrototype, pk=pk)
        serializer = EvaluateRequestSerializer(data=request.data, context={"prototype": prototype})
        serializer.is_valid(raise_exception=True)

        run = run_evaluation(
            prototype,
            serializer.validated_data["prompt_version"],
            serializer.validated_data["test_case_ids"],
            triggered_by=request.user if request.user.is_authenticated else None,
        )

        return Response({"run_id": run.pk, "status": "enqueued"}, status=status.HTTP_202_ACCEPTED)
