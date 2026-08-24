"""DRF permission classes the API layer (Phase 1) builds on."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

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


class IsAnalystOrAbove(BasePermission):
    """Any of the three roles. Role groups are independent (a reviewer is not
    automatically an analyst), so 'analyst or above' is spelled out explicitly
    rather than assumed to be a hierarchy — see the `api` worktree report."""

    def has_permission(self, request, view) -> bool:
        return has_any_role(request.user, [ANALYST, REVIEWER, ADMIN])


class ReadAnyWriteAnalyst(BasePermission):
    """design §10: 'analyst — read all, write discovery/opportunity data.'
    Any *authenticated* user reads (still no anonymous access — the global
    default is IsAuthenticated); write requires analyst/reviewer/admin."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return has_any_role(request.user, [ANALYST, REVIEWER, ADMIN])


class ReadAnyWriteReviewer(BasePermission):
    """Prototypes and patterns are not listed as analyst-writable in design §10 —
    an analyst reaches them only via ProposedAction (TestCase, ReusablePattern are
    proposable types, §6). Direct writes here are reviewer/admin only."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return has_any_role(request.user, [REVIEWER, ADMIN])
