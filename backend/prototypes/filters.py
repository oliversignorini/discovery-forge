import django_filters as filters

from .models import AgentPrototype


class AgentPrototypeFilter(filters.FilterSet):
    opportunity = filters.NumberFilter(field_name="opportunity_id")
    status = filters.ChoiceFilter(choices=AgentPrototype._meta.get_field("status").choices)

    class Meta:
        model = AgentPrototype
        fields = ["opportunity", "status"]
