from rest_framework.permissions import BasePermission

from common.roles import ADMIN, ANALYST, REVIEWER, has_any_role


class CanScoreOpportunity(BasePermission):
    """Scoring is opportunity-evidence work, open to any of the three roles —
    it does not write a domain row, just appends a computed score (design §9)."""

    def has_permission(self, request, view) -> bool:
        return has_any_role(request.user, [ANALYST, REVIEWER, ADMIN])
