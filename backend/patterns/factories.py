import factory

from .models import PatternPolarity, ReusablePattern


class ReusablePatternFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ReusablePattern

    name = factory.Sequence(lambda n: f"Pattern {n}")
    polarity = PatternPolarity.PATTERN
    description = factory.Faker("paragraph")
    when_to_use = factory.Faker("sentence")
    risks = factory.Faker("sentence")
    is_seeded = False
