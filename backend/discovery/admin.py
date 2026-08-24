from django.contrib import admin

from .models import BusinessUnit, Control, PainPoint, System, Workflow, WorkflowStep


class WorkflowStepInline(admin.TabularInline):
    model = WorkflowStep
    extra = 0
    fields = ("sequence", "actor", "action", "system", "pain_level", "risk_level", "manual_effort_minutes")
    ordering = ("sequence",)


class PainPointInline(admin.TabularInline):
    model = PainPoint
    extra = 0
    fields = ("category", "description", "step", "frequency", "impact", "confidence")


class ControlInline(admin.TabularInline):
    model = Control
    extra = 0
    fields = ("control_type", "description", "is_automated", "owner")


@admin.register(BusinessUnit)
class BusinessUnitAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    search_fields = ("name",)


@admin.register(System)
class SystemAdmin(admin.ModelAdmin):
    list_display = ("name", "system_type", "created_at")
    list_filter = ("system_type",)
    search_fields = ("name",)


@admin.register(Workflow)
class WorkflowAdmin(admin.ModelAdmin):
    list_display = ("name", "business_unit", "owner", "status", "volume_per_month", "updated_at")
    list_filter = ("business_unit", "status")
    search_fields = ("name", "description")
    inlines = [WorkflowStepInline, PainPointInline]
    readonly_fields = ("created_at", "updated_at")

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("business_unit", "owner")


@admin.register(WorkflowStep)
class WorkflowStepAdmin(admin.ModelAdmin):
    list_display = ("workflow", "sequence", "actor", "system", "pain_level", "risk_level")
    list_filter = ("workflow__business_unit", "system")
    search_fields = ("action", "actor")
    inlines = [ControlInline, PainPointInline]
    readonly_fields = ("created_at", "updated_at")


@admin.register(PainPoint)
class PainPointAdmin(admin.ModelAdmin):
    list_display = ("workflow", "step", "category", "frequency", "impact", "confidence")
    list_filter = ("category", "workflow__business_unit")
    search_fields = ("description", "evidence")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Control)
class ControlAdmin(admin.ModelAdmin):
    list_display = ("step", "control_type", "is_automated", "owner")
    list_filter = ("control_type", "is_automated")
    readonly_fields = ("created_at", "updated_at")
