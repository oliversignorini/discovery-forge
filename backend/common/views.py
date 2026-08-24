"""GET /api/auth/me/ — the frontend needs a way to know the current user's
role(s) to gate reviewer-only UI (accept/reject) and render a clear message
instead of a blind 403 for `analyst` (frontend-review scope: design §11 /
TASK.md "analyst must see accept/reject refused"). No worktree brief claims
this; `common` already hosts the role primitives it reads, so it lives here
rather than in `assistant`."""

from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .roles import ROLE_CHOICES, has_role


class CurrentUserSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    roles = serializers.ListField(child=serializers.ChoiceField(choices=ROLE_CHOICES))
    is_superuser = serializers.BooleanField()


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = CurrentUserSerializer

    def get(self, request: Request) -> Response:
        user = request.user
        roles = [role for role in ROLE_CHOICES if has_role(user, role)]
        data = {
            "id": user.id,
            "username": user.username,
            "roles": roles,
            "is_superuser": user.is_superuser,
        }
        return Response(CurrentUserSerializer(data).data)
