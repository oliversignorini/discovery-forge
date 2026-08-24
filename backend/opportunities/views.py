from django.db.models import OuterRef, Subquery
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet

from common.permissions import ReadAnyWriteAnalyst, ReadAnyWriteReviewer

from .filters import AutomationOpportunityFilter
from .models import AutomationOpportunity, HumanReview, OpportunityScore
from .serializers import (
    AutomationOpportunitySerializer,
    HumanReviewSerializer,
    OpportunityScoreSerializer,
)


class AutomationOpportunityViewSet(ModelViewSet):
    serializer_class = AutomationOpportunitySerializer
    permission_classes = [ReadAnyWriteAnalyst]
    filterset_class = AutomationOpportunityFilter

    def get_queryset(self):
        latest_scores = OpportunityScore.objects.filter(opportunity=OuterRef("pk")).order_by(
            "-computed_at", "-id"
        )
        return (
            AutomationOpportunity.objects.select_related("workflow")
            .prefetch_related("pain_points", "scores")
            .annotate(
                latest_value=Subquery(latest_scores.values("value")[:1]),
                latest_risk=Subquery(latest_scores.values("risk")[:1]),
                latest_data_readiness=Subquery(latest_scores.values("data_readiness")[:1]),
            )
        )


class OpportunityScoreViewSet(ReadOnlyModelViewSet):
    queryset = OpportunityScore.objects.select_related("opportunity").all()
    serializer_class = OpportunityScoreSerializer


class HumanReviewViewSet(ModelViewSet):
    queryset = HumanReview.objects.select_related("reviewed_by", "target_content_type").all()
    serializer_class = HumanReviewSerializer
    # Setting a review verdict is reviewer work (design §10: "reviewer — ...
    # set human_verdict"); HumanReview.verdict is the same kind of action.
    permission_classes = [ReadAnyWriteReviewer]
