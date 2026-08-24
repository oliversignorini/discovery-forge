from django.contrib import admin

from .models import AutomationOpportunity, HumanReview, OpportunityScore


class OpportunityScoreInline(admin.TabularInline):
    model = OpportunityScore
    extra = 0
    fields = (
        "value",
        "feasibility",
        "risk",
        "data_readiness",
        "primary_recommendation",
        "algorithm_version",
        "computed_at",
    )
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(AutomationOpportunity)
class AutomationOpportunityAdmin(admin.ModelAdmin):
    list_display = ("title", "workflow", "ai_role", "status", "human_in_loop_required", "updated_at")
    list_filter = ("status", "ai_role", "workflow__business_unit")
    search_fields = ("title", "proposed_solution")
    filter_horizontal = ("pain_points",)
    inlines = [OpportunityScoreInline]
    readonly_fields = ("created_via_proposal_id", "created_at", "updated_at")


@admin.register(OpportunityScore)
class OpportunityScoreAdmin(admin.ModelAdmin):
    list_display = (
        "opportunity",
        "value",
        "feasibility",
        "risk",
        "data_readiness",
        "primary_recommendation",
        "computed_at",
    )
    list_filter = ("primary_recommendation", "algorithm_version")
    readonly_fields = [f.name for f in OpportunityScore._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(HumanReview)
class HumanReviewAdmin(admin.ModelAdmin):
    list_display = ("target_content_type", "target_object_id", "verdict", "reviewed_by", "reviewed_at")
    list_filter = ("verdict", "target_content_type")
    readonly_fields = ("created_at", "updated_at")
