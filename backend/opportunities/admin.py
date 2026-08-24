from django import forms
from django.contrib import admin, messages
from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, Max, OuterRef, Q, Subquery
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from common.roles import ADMIN, ANALYST, REVIEWER, has_any_role
from discovery.admin import RoleScopedAdminMixin, score_pill

from .models import (
    AutomationOpportunity,
    HumanReview,
    OpportunityScore,
    OpportunityStatus,
    ReviewVerdict,
)
from .services.scoring import ALGORITHM_VERSION, compute_and_save_score

RECOMMENDATION_TONE = {
    "build_prototype": "good",
    "feasibility_spike": "warn",
    "gather_evidence": "warn",
    "data_remediation_first": "warn",
    "narrow_scope_or_add_controls": "warn",
    "manual_triage": "none",
    "park": "bad",
}


# --- filters ----------------------------------------------------------------


class ScoreStateFilter(admin.SimpleListFilter):
    """Scores are append-only snapshots, so "needs rescoring" is a real state:
    never scored, or scored by an older algorithm version."""

    title = "score state"
    parameter_name = "score_state"

    def lookups(self, request, model_admin):
        return [
            ("never", "Never scored"),
            ("stale", f"Stale (not {ALGORITHM_VERSION})"),
            ("current", f"Current ({ALGORITHM_VERSION})"),
        ]

    def queryset(self, request, queryset):
        match self.value():
            case "never":
                return queryset.filter(scores__isnull=True)
            case "stale":
                return queryset.filter(scores__isnull=False).exclude(latest_version=ALGORITHM_VERSION)
            case "current":
                return queryset.filter(latest_version=ALGORITHM_VERSION)
        return queryset


class DataReadinessGapFilter(admin.SimpleListFilter):
    """Any tri-state input still 'unknown' means the readiness score is a guess."""

    title = "data readiness inputs"
    parameter_name = "dr_gap"

    UNKNOWN = (
        Q(dr_input_structured="unknown")
        | Q(dr_programmatic_access="unknown")
        | Q(dr_labelled_history="unknown")
    )

    def lookups(self, request, model_admin):
        return [("gap", "Has unknowns"), ("complete", "Fully assessed")]

    def queryset(self, request, queryset):
        match self.value():
            case "gap":
                return queryset.filter(self.UNKNOWN)
            case "complete":
                return queryset.exclude(self.UNKNOWN)
        return queryset


# --- forms ------------------------------------------------------------------


class AutomationOpportunityForm(forms.ModelForm):
    """Two rules the model can only enforce post-save (M2M) or not at all."""

    class Meta:
        model = AutomationOpportunity
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only offer pain points from this opportunity's workflow.
        if self.instance.pk:
            self.fields["pain_points"].queryset = self.instance.workflow.pain_points.all()

    def clean(self):
        cleaned = super().clean()
        workflow, pain_points = cleaned.get("workflow"), cleaned.get("pain_points")
        if workflow and pain_points is not None:
            foreign = [p for p in pain_points if p.workflow_id != workflow.pk]
            if foreign:
                self.add_error("pain_points", "All pain points must belong to this opportunity's workflow.")
        if cleaned.get("status") == OpportunityStatus.APPROVED and not cleaned.get("proposed_solution"):
            self.add_error("proposed_solution", "Write the proposed solution before approving.")
        return cleaned


# --- inlines ----------------------------------------------------------------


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
    ordering = ("-computed_at",)

    def has_add_permission(self, request, obj=None):
        return False


# --- model admins -----------------------------------------------------------


@admin.register(AutomationOpportunity)
class AutomationOpportunityAdmin(RoleScopedAdminMixin, admin.ModelAdmin):
    form = AutomationOpportunityForm
    list_display = (
        "title",
        "workflow",
        "ai_role",
        "status",
        "human_in_loop_required",
        "latest_value_display",
        "latest_recommendation_display",
        "score_age",
        "updated_at",
    )
    list_display_links = ("title",)
    list_editable = ("status",)
    list_filter = ("status", "ai_role", "workflow__business_unit", ScoreStateFilter, DataReadinessGapFilter)
    search_fields = ("title", "proposed_solution", "workflow__name")
    date_hierarchy = "updated_at"
    autocomplete_fields = ("workflow",)
    filter_horizontal = ("pain_points",)
    inlines = [OpportunityScoreInline]
    readonly_fields = ("created_via_proposal_id", "created_at", "updated_at", "latest_rationale")
    actions = ("recompute_scores", "approve", "reject")
    show_facets = admin.ShowFacets.ALWAYS
    fieldsets = (
        (None, {"fields": ("workflow", "title", "ai_role", "status", "human_in_loop_required")}),
        ("Evidence", {"fields": ("pain_points", "proposed_solution", "suggested_next_experiment")}),
        (
            "Data readiness (human-assessed)",
            {
                "fields": (
                    "dr_input_structured",
                    "dr_programmatic_access",
                    "dr_labelled_history",
                    "dr_pii_constraint",
                    "data_readiness_notes",
                ),
                "classes": ("collapse",),
            },
        ),
        ("Latest score", {"fields": ("latest_rationale",), "classes": ("collapse",)}),
        (
            "Provenance",
            {
                "fields": ("created_via_proposal_id", "created_at", "updated_at"),
                "classes": ("collapse",),
            },
        ),
    )

    def get_queryset(self, request):
        latest = OpportunityScore.objects.filter(opportunity=OuterRef("pk")).order_by("-computed_at", "-id")
        return (
            super()
            .get_queryset(request)
            .select_related("workflow", "workflow__business_unit")
            .annotate(
                # One subquery per column beats prefetching every score row.
                latest_value=Subquery(latest.values("value")[:1]),
                latest_recommendation=Subquery(latest.values("primary_recommendation")[:1]),
                latest_version=Subquery(latest.values("algorithm_version")[:1]),
                latest_computed_at=Max("scores__computed_at"),
                pain_point_count=Count("pain_points", distinct=True),
            )
        )

    @admin.display(description="Value", ordering="latest_value")
    def latest_value_display(self, obj):
        return score_pill(obj.latest_value, high_is_bad=False)

    @admin.display(description="Recommendation", ordering="latest_recommendation")
    def latest_recommendation_display(self, obj):
        if not obj.latest_recommendation:
            return mark_safe('<span class="df-pill df-pill--none">unscored</span>')
        label = obj.latest_recommendation.replace("_", " ")
        tone = RECOMMENDATION_TONE.get(obj.latest_recommendation, "none")
        return format_html('<span class="df-pill df-pill--{}">{}</span>', tone, label)

    @admin.display(description="Scored", ordering="latest_computed_at")
    def score_age(self, obj):
        if not obj.latest_computed_at:
            return "-"
        days = (timezone.now() - obj.latest_computed_at).days
        suffix = "" if obj.latest_version == ALGORITHM_VERSION else f" ({obj.latest_version})"
        return f"{days}d ago{suffix}"

    @admin.display(description="Latest rationale")
    def latest_rationale(self, obj):
        """Read-only render of the newest score's JSON rationale."""
        score = obj.scores.order_by("-computed_at", "-id").first() if obj.pk else None
        if not score:
            return "Not scored yet."
        rules = score.rationale.get("rules", [])
        return format_html(
            "<strong>{}</strong> ({})<br>{}",
            score.get_primary_recommendation_display(),
            score.algorithm_version,
            format_html_join("<br>", "- {}", ((r.get("reason", ""),) for r in rules)),
        )

    # --- actions ---

    @admin.action(description="Recompute score", permissions=["change"])
    def recompute_scores(self, request, queryset):
        """Appends a fresh OpportunityScore per selection via the scoring service -
        the admin never reimplements the rubric."""
        created = [compute_and_save_score(opportunity) for opportunity in queryset]
        self.message_user(
            request,
            f"Scored {len(created)} opportunity(ies) with {ALGORITHM_VERSION}.",
            messages.SUCCESS,
        )

    @admin.action(description="Approve (records a review)", permissions=["review"])
    def approve(self, request, queryset):
        self._review(request, queryset, ReviewVerdict.APPROVED, OpportunityStatus.APPROVED)

    @admin.action(description="Reject (records a review)", permissions=["review"])
    def reject(self, request, queryset):
        self._review(request, queryset, ReviewVerdict.REJECTED, OpportunityStatus.REJECTED)

    def has_review_permission(self, request):
        """Backs `permissions=["review"]` above - a custom action permission,
        checked as has_<name>_permission."""
        return has_any_role(request.user, (REVIEWER, ADMIN))

    def _review(self, request, queryset, verdict, status):
        content_type = ContentType.objects.get_for_model(AutomationOpportunity)
        for opportunity in queryset:
            HumanReview.objects.create(
                target_content_type=content_type,
                target_object_id=opportunity.pk,
                verdict=verdict,
                reviewed_by=request.user,
                reviewed_at=timezone.now(),
            )
            opportunity.status = status
            opportunity.save(update_fields=["status", "updated_at"])
            self.log_change(request, opportunity, f"{verdict} via admin action")
        self.message_user(request, f"{queryset.count()} opportunity(ies) marked {verdict}.", messages.SUCCESS)


@admin.register(OpportunityScore)
class OpportunityScoreAdmin(admin.ModelAdmin):
    """Append-only snapshots: viewable, never editable, from anywhere."""

    list_display = (
        "opportunity",
        "value",
        "feasibility",
        "risk",
        "data_readiness",
        "primary_recommendation",
        "algorithm_version",
        "computed_at",
    )
    list_filter = ("primary_recommendation", "algorithm_version", "value")
    search_fields = ("opportunity__title",)
    date_hierarchy = "computed_at"
    readonly_fields = [f.name for f in OpportunityScore._meta.fields]
    list_select_related = ("opportunity",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(HumanReview)
class HumanReviewAdmin(admin.ModelAdmin):
    list_display = ("target_content_type", "target_object_id", "verdict", "reviewed_by", "reviewed_at")
    list_filter = ("verdict", "target_content_type")
    search_fields = ("rationale",)
    date_hierarchy = "reviewed_at"
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("reviewed_by",)

    def has_change_permission(self, request, obj=None):
        # A review is an event, not a record you tidy up later.
        return False

    def has_add_permission(self, request):
        return has_any_role(request.user, (REVIEWER, ADMIN, ANALYST))
