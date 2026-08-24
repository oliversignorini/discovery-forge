from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import AgentPrototype, EvaluationResult, EvaluationRun, PromptVersion, TestCase, Tool


class AgentPrototypeSerializer(serializers.ModelSerializer):
    # NOTE: `agent_type` is a free-text CharField with no `choices=` on the
    # model (unlike TASK.md's description of it as a choice field) — there is
    # no `get_agent_type_display` to expose, and adding `choices=` now would
    # require a migration, which is out of scope here. See the worktree report.
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = AgentPrototype
        fields = [
            "id",
            "opportunity",
            "name",
            "goal",
            "agent_type",
            "context_recipe",
            "tool_allowlist",
            "output_schema",
            "limitations",
            "status",
            "status_display",
            "created_at",
            "updated_at",
        ]


class ToolSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tool
        fields = ["id", "name", "description", "parameter_schema", "handler_path", "created_at", "updated_at"]


class PromptVersionSerializer(serializers.ModelSerializer):
    is_locked = serializers.BooleanField(read_only=True)

    class Meta:
        model = PromptVersion
        fields = [
            "id",
            "prototype",
            "version",
            "system_prompt",
            "notes",
            "is_locked",
            "created_at",
            "updated_at",
        ]

    def _full_clean(self, instance):
        """`PromptVersion.clean()` is where the immutability-once-referenced-by-a-run
        check lives, but plain `.save()` never calls it — it's opt-in, per the Phase 0
        report. The API write path is exactly where that has to be enforced."""
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise serializers.ValidationError(detail) from exc

    def create(self, validated_data):
        instance = PromptVersion(**validated_data)
        self._full_clean(instance)
        instance.save()
        return instance

    def update(self, instance, validated_data):
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        self._full_clean(instance)
        instance.save()
        return instance


class TestCaseSerializer(serializers.ModelSerializer):
    is_frozen = serializers.BooleanField(read_only=True)

    class Meta:
        model = TestCase
        fields = [
            "id",
            "prototype",
            "name",
            "input",
            "expected_behaviour",
            "assertions",
            "frozen_at",
            "is_frozen",
            "supersedes",
            "created_via_proposal_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["frozen_at", "supersedes", "created_via_proposal_id"]

    def update(self, instance, validated_data):
        """Design §4.3: 'editing a frozen case clones it ... edits rejected
        thereafter.' The model provides `clone_for_edit()` but does not enforce
        this itself (only `PromptVersion` does) — enforce it at the API boundary:
        reject the PATCH/PUT outright rather than silently cloning underneath a
        caller that expected an in-place update."""
        if instance.is_frozen:
            raise serializers.ValidationError(
                "This test case is frozen (used in a run) and cannot be edited. "
                "Create a new test case, or use the clone workflow, instead."
            )
        return super().update(instance, validated_data)


class EvaluationRunSerializer(serializers.ModelSerializer):
    """Read-only here — triggering and populating runs is the `evaluation`
    worktree's `POST /api/prototypes/{id}/evaluate/` endpoint (design §7/§10)."""

    class Meta:
        model = EvaluationRun
        fields = [
            "id",
            "prototype",
            "prompt_version",
            "provider",
            "model_id",
            "temperature",
            "test_case_ids",
            "started_at",
            "finished_at",
            "triggered_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class EvaluationResultSerializer(serializers.ModelSerializer):
    """Read-only here — results, judge scores and `human_verdict` are written by
    the `evaluation` worktree's runner and review flow, not this API layer."""

    final_verdict = serializers.CharField(read_only=True)
    human_verdict_display = serializers.CharField(source="get_human_verdict_display", read_only=True)

    class Meta:
        model = EvaluationResult
        fields = [
            "id",
            "run",
            "test_case",
            "raw_output",
            "assertion_results",
            "judge_score",
            "judge_rationale",
            "judge_model",
            "human_verdict",
            "human_verdict_display",
            "human_notes",
            "hallucination_flag",
            "citation_flag",
            "latency_ms",
            "token_usage",
            "cost_estimate",
            "final_verdict",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [f for f in fields if f != "id"]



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
