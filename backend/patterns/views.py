from rest_framework.viewsets import ModelViewSet

from common.permissions import ReadAnyWriteReviewer

from .filters import ReusablePatternFilter
from .models import PatternExample, ReusablePattern
from .serializers import PatternExampleSerializer, ReusablePatternSerializer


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
