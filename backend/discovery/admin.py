from django import forms
from django.contrib import admin, messages
from django.db.models import Avg, Count, F, IntegerField, Q, Sum
from django.db.models.functions import Cast
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from common.roles import ADMIN, ANALYST, REVIEWER, has_any_role

from .models import (
    BusinessUnit,
    Control,
    PainPoint,
    System,
    Workflow,
    WorkflowStatus,
    WorkflowStep,
)

# --- shared helpers ---------------------------------------------------------


def score_pill(value, *, high_is_bad=True):
    """Render a 1-5 score as a coloured pill (styles live in admin/base_site.html)."""
    if value is None:
        return mark_safe('<span class="df-pill df-pill--none">-</span>')
    if high_is_bad:
        tone = "bad" if value >= 4 else "warn" if value >= 3 else "good"
    else:
        tone = "good" if value >= 4 else "warn" if value >= 3 else "bad"
    return format_html('<span class="df-pill df-pill--{}">{}</span>', tone, value)


class RoleScopedAdminMixin:
    """Permissions by role group rather than per-model Django permissions.

    Analysts author discovery data, reviewers read it, only admins delete.
    Superusers keep everything (see common.roles.has_role).
    """

    write_roles = (ANALYST, ADMIN)
    read_roles = (ANALYST, REVIEWER, ADMIN)

    def _may_write(self, request):
        return has_any_role(request.user, self.write_roles)

    def has_view_permission(self, request, obj=None):
        return has_any_role(request.user, self.read_roles) or super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        return self._may_write(request) or super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return self._may_write(request) or super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return has_any_role(request.user, (ADMIN,))


# --- custom list filters ----------------------------------------------------


class PainBandFilter(admin.SimpleListFilter):
    """Filters on an annotation, not a column - the question people actually
    ask ("show me the painful workflows") maps to no single field."""

    title = "pain band"
    parameter_name = "pain_band"

    def lookups(self, request, model_admin):
        return [
            ("high", "High (avg >= 4)"),
            ("medium", "Medium (3 - 4)"),
            ("low", "Low (< 3)"),
            ("none", "Unscored"),
        ]

    def queryset(self, request, queryset):
        # queryset already carries avg_pain from WorkflowAdmin.get_queryset.
        match self.value():
            case "high":
                return queryset.filter(avg_pain__gte=4)
            case "medium":
                return queryset.filter(avg_pain__gte=3, avg_pain__lt=4)
            case "low":
                return queryset.filter(avg_pain__lt=3)
            case "none":
                return queryset.filter(avg_pain__isnull=True)
        return queryset


class MappingStateFilter(admin.SimpleListFilter):
    """Data-quality filter: workflows nobody has mapped steps for yet."""

    title = "mapping state"
    parameter_name = "mapped"

    def lookups(self, request, model_admin):
        return [("no", "No steps mapped"), ("thin", "Fewer than 3 steps"), ("yes", "Mapped")]

    def queryset(self, request, queryset):
        match self.value():
            case "no":
                return queryset.filter(step_count=0)
            case "thin":
                return queryset.filter(step_count__gt=0, step_count__lt=3)
            case "yes":
                return queryset.filter(step_count__gte=3)
        return queryset


# --- forms / validation -----------------------------------------------------


class WorkflowStepForm(forms.ModelForm):
    """Model constraints reject bad rows at the DB; the form turns the same
    rules into field-level messages a person can act on before saving."""

    class Meta:
        model = WorkflowStep
        fields = "__all__"
        widgets = {
            "action": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 2}),
        }

    def clean_actor(self):
        actor = self.cleaned_data["actor"].strip()
        if "@" in actor:
            raise forms.ValidationError("Actor is a role (e.g. 'Claims consultant'), not an account.")
        return actor

    def clean(self):
        cleaned = super().clean()
        workflow, sequence = cleaned.get("workflow"), cleaned.get("sequence")
        if workflow and sequence is not None:
            clash = WorkflowStep.objects.filter(
                workflow=workflow, sequence=sequence
            ).exclude(pk=self.instance.pk)
            if clash.exists():
                self.add_error("sequence", f"Step {sequence} already exists on {workflow}.")
        if cleaned.get("manual_effort_minutes") and not cleaned.get("pain_level"):
            self.add_error("pain_level", "Give a pain level whenever you record manual effort.")
        return cleaned


class PainPointForm(forms.ModelForm):
    """Runs PainPoint.clean() - a ModelForm skips model-level cross-field rules
    for fields it does not own, so the step/workflow check has to be invoked."""

    class Meta:
        model = PainPoint
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        step, workflow = cleaned.get("step"), cleaned.get("workflow")
        if step and workflow and step.workflow_id != workflow.pk:
            self.add_error("step", "Step must belong to the same workflow as the pain point.")
        return cleaned


# --- inlines ----------------------------------------------------------------


class WorkflowStepInline(admin.TabularInline):
    model = WorkflowStep
    form = WorkflowStepForm
    extra = 0
    fields = ("sequence", "actor", "action", "system", "pain_level", "risk_level", "manual_effort_minutes")
    autocomplete_fields = ("system",)
    ordering = ("sequence",)
    show_change_link = True


class PainPointInline(admin.TabularInline):
    model = PainPoint
    form = PainPointForm
    extra = 0
    fields = ("category", "description", "step", "frequency", "impact", "confidence")
    autocomplete_fields = ("step",)
    show_change_link = True


class ControlInline(admin.TabularInline):
    model = Control
    extra = 0
    fields = ("control_type", "description", "is_automated", "owner")


# --- model admins -----------------------------------------------------------


@admin.register(BusinessUnit)
class BusinessUnitAdmin(RoleScopedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "workflow_count", "created_at")
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(workflow_count=Count("workflows"))

    @admin.display(description="Workflows", ordering="workflow_count")
    def workflow_count(self, obj):
        return obj.workflow_count


@admin.register(System)
class SystemAdmin(RoleScopedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "system_type", "step_count", "painful_share", "created_at")
    list_filter = ("system_type",)
    search_fields = ("name",)

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .annotate(
                step_count=Count("steps"),
                painful_steps=Count("steps", filter=Q(steps__pain_level__gte=4)),
            )
        )

    @admin.display(description="Steps", ordering="step_count")
    def step_count(self, obj):
        return obj.step_count

    @admin.display(description="Painful steps", ordering="painful_steps")
    def painful_share(self, obj):
        if not obj.step_count:
            return "-"
        return f"{obj.painful_steps}/{obj.step_count}"


@admin.register(Workflow)
class WorkflowAdmin(RoleScopedAdminMixin, admin.ModelAdmin):
    list_display = (
        "name",
        "business_unit",
        "owner",
        "status",
        "step_count",
        "avg_pain_display",
        "effort_hours",
        "pain_point_count_display",
        "updated_at",
    )
    list_display_links = ("name",)
    list_editable = ("status",)
    list_filter = ("business_unit", "status", PainBandFilter, MappingStateFilter)
    search_fields = ("name", "description", "steps__action", "steps__actor")
    search_help_text = "Searches name/description and step text. `pain>=4` filters by average pain."
    date_hierarchy = "updated_at"
    autocomplete_fields = ("business_unit", "owner")
    inlines = [WorkflowStepInline, PainPointInline]
    readonly_fields = ("created_at", "updated_at", "systems_touched")
    actions = ("mark_evaluating", "mark_parked")
    list_per_page = 50
    show_facets = admin.ShowFacets.ALWAYS
    fieldsets = (
        (None, {"fields": ("name", "business_unit", "owner", "status")}),
        ("Narrative", {"fields": ("description", "current_state_summary", "desired_outcome")}),
        ("Shape", {"fields": ("volume_per_month", "frequency", "criticality"), "classes": ("collapse",)}),
        ("Derived", {"fields": ("systems_touched", "created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("business_unit", "owner")
            .annotate(
                step_count=Count("steps", distinct=True),
                avg_pain=Avg("steps__pain_level"),
                effort_minutes=Sum("steps__manual_effort_minutes"),
                pain_point_count=Count("pain_points", distinct=True),
            )
        )

    def get_search_results(self, request, queryset, search_term):
        """`pain>=4` as a search term - power-user syntax without another filter."""
        if search_term.startswith("pain>="):
            try:
                return queryset.filter(avg_pain__gte=float(search_term[6:])), False
            except ValueError:
                pass
        return super().get_search_results(request, queryset, search_term)

    def get_readonly_fields(self, request, obj=None):
        readonly = super().get_readonly_fields(request, obj)
        # Reviewers see everything, change nothing.
        if not self._may_write(request):
            return readonly + tuple(f.name for f in Workflow._meta.fields)
        return readonly

    @admin.display(description="Steps", ordering="step_count")
    def step_count(self, obj):
        return obj.step_count

    @admin.display(description="Avg pain", ordering="avg_pain")
    def avg_pain_display(self, obj):
        return score_pill(round(obj.avg_pain, 1) if obj.avg_pain is not None else None)

    @admin.display(description="Manual effort", ordering="effort_minutes")
    def effort_hours(self, obj):
        return f"{obj.effort_minutes / 60:.1f} h" if obj.effort_minutes else "-"

    @admin.display(description="Pain points", ordering="pain_point_count")
    def pain_point_count_display(self, obj):
        return obj.pain_point_count

    @admin.display(description="Systems touched")
    def systems_touched(self, obj):
        """Read-only view of the derived property - never an editable M2M."""
        if not obj.pk:
            return "-"
        return ", ".join(obj.systems.values_list("name", flat=True)) or "-"

    @admin.action(description="Move to Evaluating", permissions=["change"])
    def mark_evaluating(self, request, queryset):
        self._set_status(request, queryset, WorkflowStatus.EVALUATING)

    @admin.action(description="Park", permissions=["change"])
    def mark_parked(self, request, queryset):
        self._set_status(request, queryset, WorkflowStatus.PARKED)

    def _set_status(self, request, queryset, status):
        updated = 0
        for workflow in queryset:
            if workflow.status == status:
                continue
            before = workflow.status
            workflow.status = status
            workflow.save(update_fields=["status", "updated_at"])
            # Django's own admin history - visible under each object's History tab.
            self.log_change(request, workflow, f"status {before} -> {status}")
            updated += 1
        self.message_user(
            request,
            f"{updated} workflow(s) moved to {WorkflowStatus(status).label}.",
            messages.SUCCESS if updated else messages.WARNING,
        )


@admin.register(WorkflowStep)
class WorkflowStepAdmin(RoleScopedAdminMixin, admin.ModelAdmin):
    form = WorkflowStepForm
    list_display = ("workflow", "sequence", "actor", "system", "pain_display", "risk_display", "effort")
    list_filter = ("workflow__business_unit", "system", "pain_level")
    search_fields = ("action", "actor", "workflow__name")
    autocomplete_fields = ("workflow", "system")
    inlines = [ControlInline, PainPointInline]
    readonly_fields = ("created_at", "updated_at")
    list_select_related = ("workflow", "system")

    @admin.display(description="Pain", ordering="pain_level")
    def pain_display(self, obj):
        return score_pill(obj.pain_level)

    @admin.display(description="Risk", ordering="risk_level")
    def risk_display(self, obj):
        return score_pill(obj.risk_level)

    @admin.display(description="Effort", ordering="manual_effort_minutes")
    def effort(self, obj):
        return f"{obj.manual_effort_minutes} min" if obj.manual_effort_minutes else "-"


@admin.register(PainPoint)
class PainPointAdmin(RoleScopedAdminMixin, admin.ModelAdmin):
    form = PainPointForm
    list_display = ("workflow", "step", "category", "severity", "frequency", "impact", "confidence")
    list_filter = ("category", "workflow__business_unit", "confidence")
    search_fields = ("description", "evidence")
    autocomplete_fields = ("workflow", "step")
    readonly_fields = ("created_via_proposal_id", "created_at", "updated_at")
    list_select_related = ("workflow", "step")

    def get_queryset(self, request):
        # frequency x impact, computed in SQL so the column sorts.
        return (
            super()
            .get_queryset(request)
            .annotate(severity_score=Cast(F("frequency") * F("impact"), IntegerField()))
        )

    @admin.display(description="Severity", ordering="severity_score")
    def severity(self, obj):
        if obj.severity_score is None:
            return score_pill(None)
        tone = "bad" if obj.severity_score >= 16 else "warn" if obj.severity_score >= 9 else "good"
        return format_html('<span class="df-pill df-pill--{}">{}</span>', tone, obj.severity_score)


@admin.register(Control)
class ControlAdmin(RoleScopedAdminMixin, admin.ModelAdmin):
    list_display = ("step", "control_type", "is_automated", "owner")
    list_filter = ("control_type", "is_automated")
    search_fields = ("description", "owner", "step__action")
    autocomplete_fields = ("step",)
    readonly_fields = ("created_at", "updated_at")
    list_select_related = ("step",)
