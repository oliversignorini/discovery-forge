"""DRF permission classes the API layer (Phase 1) builds on. No domain endpoints
exist yet — this is auth plumbing only, per the Phase 0 brief."""

from rest_framework.permissions import BasePermission

from .roles import ADMIN, ANALYST, REVIEWER, has_any_role, has_role


class IsAnalyst(BasePermission):
    def has_permission(self, request, view) -> bool:
        return has_role(request.user, ANALYST)


class IsReviewer(BasePermission):
    def has_permission(self, request, view) -> bool:
        return has_role(request.user, REVIEWER)


class IsAdmin(BasePermission):
    def has_permission(self, request, view) -> bool:
        return has_role(request.user, ADMIN)


class IsReviewerOrAdmin(BasePermission):
    """Gates ProposedAction accept/reject — analyst gets 403 (design §6)."""

    def has_permission(self, request, view) -> bool:
        return has_any_role(request.user, [REVIEWER, ADMIN])
