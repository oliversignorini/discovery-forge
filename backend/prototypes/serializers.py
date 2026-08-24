from rest_framework import serializers

from .models import PromptVersion, TestCase


class EvaluateRequestSerializer(serializers.Serializer):
    """POST /api/prototypes/{id}/evaluate/ body — design §10."""

    prompt_version_id = serializers.IntegerField()
    test_case_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)

    def validate(self, attrs):
        prototype = self.context["prototype"]
        try:
            attrs["prompt_version"] = PromptVersion.objects.get(
                pk=attrs["prompt_version_id"], prototype=prototype
            )
        except PromptVersion.DoesNotExist as exc:
            raise serializers.ValidationError(
                {"prompt_version_id": "No such prompt version on this prototype."}
            ) from exc

        test_cases = TestCase.objects.filter(prototype=prototype, pk__in=attrs["test_case_ids"])
        found_ids = {tc.pk for tc in test_cases}
        missing = [tc_id for tc_id in attrs["test_case_ids"] if tc_id not in found_ids]
        if missing:
            raise serializers.ValidationError(
                {"test_case_ids": f"Not found on this prototype: {missing}."}
            )
        return attrs
