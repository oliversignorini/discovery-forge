import django_filters as filters

from .models import PainPoint, Workflow, WorkflowStep


class WorkflowFilter(filters.FilterSet):
    business_unit = filters.NumberFilter(field_name="business_unit_id")
    status = filters.ChoiceFilter(choices=Workflow._meta.get_field("status").choices)

    class Meta:
        model = Workflow
        fields = ["business_unit", "status"]


class WorkflowStepFilter(filters.FilterSet):
    workflow = filters.NumberFilter(field_name="workflow_id")

    class Meta:
        model = WorkflowStep
        fields = ["workflow"]


class PainPointFilter(filters.FilterSet):
    workflow = filters.NumberFilter(field_name="workflow_id")
    category = filters.ChoiceFilter(choices=PainPoint._meta.get_field("category").choices)

    class Meta:
        model = PainPoint
        fields = ["workflow", "category"]
