import factory
from django.contrib.contenttypes.models import ContentType

from .models import PatternExample, PatternPolarity, ReusablePattern


class ReusablePatternFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ReusablePattern

    name = factory.Sequence(lambda n: f"Pattern {n}")
    polarity = PatternPolarity.PATTERN
    description = factory.Faker("paragraph")
    when_to_use = factory.Faker("sentence")
    risks = factory.Faker("sentence")
    is_seeded = False


class PatternExampleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PatternExample

    pattern = factory.SubFactory(ReusablePatternFactory)
    notes = factory.Faker("sentence")

    @factory.lazy_attribute
    def target_content_type(self):
        return ContentType.objects.get_for_model(self.target)

    @factory.lazy_attribute
    def target_object_id(self):
        return self.target.pk

    class Params:
        target = None
