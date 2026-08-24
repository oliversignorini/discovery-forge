from django.contrib import admin

from .models import PatternExample, ReusablePattern


class PatternExampleInline(admin.TabularInline):
    model = PatternExample
    extra = 0
    fields = ("target_content_type", "target_object_id", "notes")


@admin.register(ReusablePattern)
class ReusablePatternAdmin(admin.ModelAdmin):
    list_display = ("name", "polarity", "is_seeded", "updated_at")
    list_filter = ("polarity", "is_seeded")
    search_fields = ("name", "description")
    inlines = [PatternExampleInline]
    readonly_fields = ("created_via_proposal_id", "created_at", "updated_at")


@admin.register(PatternExample)
class PatternExampleAdmin(admin.ModelAdmin):
    list_display = ("pattern", "target_content_type", "target_object_id")
    list_filter = ("pattern", "target_content_type")
