"""Role primitives. Domain endpoints (Phase 1) build permission classes on top of these."""

from django.contrib.auth.models import Group

ANALYST = "analyst"
REVIEWER = "reviewer"
ADMIN = "admin"

ROLE_CHOICES = [ANALYST, REVIEWER, ADMIN]


def has_role(user, role: str) -> bool:
    """True if the given user belongs to the named role group (or is a superuser)."""
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name=role).exists()


def has_any_role(user, roles) -> bool:
    return any(has_role(user, role) for role in roles)


def get_or_create_role_groups() -> dict[str, Group]:
    return {role: Group.objects.get_or_create(name=role)[0] for role in ROLE_CHOICES}
