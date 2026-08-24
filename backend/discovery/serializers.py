from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import BusinessUnit, Control, PainPoint, System, Workflow, WorkflowStep


class ReorderStepsSerializer(serializers.Serializer):
    """Input for POST /api/workflows/{id}/reorder-steps/ — see
    discovery.services.steps.reorder_steps, which this delegates to."""

    ordered_step_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)


class BusinessUnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessUnit
        fields = ["id", "name", "description", "created_at", "updated_at"]


class SystemSerializer(serializers.ModelSerializer):
    class Meta:
        model = System
        fields = ["id", "name", "description", "system_type", "created_at", "updated_at"]


class WorkflowSerializer(serializers.ModelSerializer):
    systems = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    business_unit_name = serializers.CharField(source="business_unit.name", read_only=True)
    owner_username = serializers.CharField(source="owner.username", read_only=True, default=None)

    @extend_schema_field(serializers.ListField(child=serializers.IntegerField()))
    def get_systems(self, obj) -> list[int]:
        return list(obj.systems.values_list("id", flat=True))

    class Meta:
        model = Workflow
        fields = [
            "id",
            "name",
            "business_unit",
            "business_unit_name",
            "owner",
            "owner_username",
            "description",
            "current_state_summary",
            "desired_outcome",
            "volume_per_month",
            "frequency",
            "criticality",
            "status",
            "status_display",
            "systems",
            "created_at",
            "updated_at",
        ]


class WorkflowStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkflowStep
        fields = [
            "id",
            "workflow",
            "sequence",
            "actor",
            "action",
            "system",
            "input_data",
            "output_data",
            "manual_effort_minutes",
            "pain_level",
            "risk_level",
            "notes",
            "created_at",
            "updated_at",
        ]
        # DRF auto-derives a UniqueConstraint validator from the model; disabled in
        # favour of the explicit check below, which also covers updates cleanly.
        validators: list = []

    def validate(self, attrs):
        workflow = attrs.get("workflow", getattr(self.instance, "workflow", None))
        sequence = attrs.get("sequence", getattr(self.instance, "sequence", None))
        qs = WorkflowStep.objects.filter(workflow=workflow, sequence=sequence)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                {"sequence": "A step with this sequence already exists on this workflow."}
            )
        return attrs


class PainPointSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = PainPoint
        fields = [
            "id",
            "workflow",
            "step",
            "category",
            "category_display",
            "description",
            "frequency",
            "impact",
            "confidence",
            "evidence",
            "created_via_proposal_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_via_proposal_id"]

    def validate(self, attrs):
        """The model's own `clean()` only runs on already-saved instances (it
        needs `self.step`/`self.workflow` resolved) — it does not cover the
        create path, per the Phase 0 report. Validate the submitted pair here."""
        workflow = attrs.get("workflow", getattr(self.instance, "workflow", None))
        step = attrs.get("step", getattr(self.instance, "step", None))
        if step is not None and workflow is not None and step.workflow_id != workflow.id:
            raise serializers.ValidationError(
                {"step": "Pain point step must belong to the same workflow as the pain point."}
            )
        return attrs


class ControlSerializer(serializers.ModelSerializer):
    control_type_display = serializers.CharField(source="get_control_type_display", read_only=True)

    class Meta:
        model = Control
        fields = [
            "id",
            "step",
            "control_type",
            "control_type_display",
            "description",
            "is_automated",
            "owner",
            "created_at",
            "updated_at",
        ]
