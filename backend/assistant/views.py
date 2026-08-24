from drf_spectacular.utils import extend_schema
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from common.permissions import IsReviewerOrAdmin

from .models import ProposedAction
from .serializers import (
    ProposedActionAcceptSerializer,
    ProposedActionRejectSerializer,
    ProposedActionSerializer,
)
from .services.proposals import (
    ProposalConcurrencyConflict,
    ProposalNotPending,
    ProposalPermissionDenied,
    ProposalTargetMissing,
    ProposalValidationFailed,
    accept_proposed_action,
    reject_proposed_action,
)


class ProposedActionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet):
    """design §10: POST /api/proposals/{id}/accept/ | /reject/, reviewer-only.
    List/retrieve are read for any authenticated user (an analyst who triggered a
    proposal via chat can see its status); accept/reject are reviewer/admin only.
    Creating a ProposedAction is not exposed here — that's assistant-stream's
    propose_action tool, not a client-facing write."""

    queryset = ProposedAction.objects.select_related(
        "target_content_type",
        "parent_content_type",
        "applied_content_type",
        "source_message",
        "reviewed_by",
    ).prefetch_related("citations")
    serializer_class = ProposedActionSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in {"accept", "reject"}:
            return [IsReviewerOrAdmin()]
        return super().get_permissions()

    @extend_schema(request=ProposedActionAcceptSerializer, responses=ProposedActionSerializer)
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        proposed_action = self.get_object()
        body = ProposedActionAcceptSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        edited_payload = body.validated_data.get("payload")

        try:
            result = accept_proposed_action(
                proposed_action, user=request.user, edited_payload=edited_payload
            )
        except ProposalPermissionDenied as exc:
            return Response({"detail": str(exc)}, status=403)
        except ProposalNotPending as exc:
            return Response({"detail": str(exc)}, status=400)
        except (ProposalConcurrencyConflict, ProposalTargetMissing) as exc:
            payload = {"detail": str(exc)}
            if isinstance(exc, ProposalConcurrencyConflict):
                payload["current_updated_at"] = exc.current_updated_at
            return Response(payload, status=409)
        except ProposalValidationFailed as exc:
            return Response({"detail": "Validation failed.", "errors": exc.errors}, status=400)

        return Response(ProposedActionSerializer(result).data, status=200)

    @extend_schema(request=ProposedActionRejectSerializer, responses=ProposedActionSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        proposed_action = self.get_object()
        body = ProposedActionRejectSerializer(data=request.data)
        body.is_valid(raise_exception=True)

        try:
            result = reject_proposed_action(
                proposed_action, user=request.user, rationale=body.validated_data.get("rationale", "")
            )
        except ProposalPermissionDenied as exc:
            return Response({"detail": str(exc)}, status=403)
        except ProposalNotPending as exc:
            return Response({"detail": str(exc)}, status=400)

        return Response(ProposedActionSerializer(result).data, status=200)
