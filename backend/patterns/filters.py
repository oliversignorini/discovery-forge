import django_filters as filters

from .models import PatternPolarity, ReusablePattern


class ReusablePatternFilter(filters.FilterSet):
    polarity = filters.ChoiceFilter(choices=PatternPolarity.choices)
    is_seeded = filters.BooleanFilter()

    class Meta:
        model = ReusablePattern
        fields = ["polarity", "is_seeded"]
