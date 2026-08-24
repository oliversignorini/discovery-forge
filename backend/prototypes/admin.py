from django.contrib import admin

from .models import AgentPrototype, EvaluationResult, EvaluationRun, PromptVersion, TestCase, Tool


class TestCaseInline(admin.TabularInline):
    model = TestCase
    extra = 0
    fields = ("name", "expected_behaviour", "frozen_at", "supersedes")
    readonly_fields = ("frozen_at", "supersedes")


class PromptVersionInline(admin.TabularInline):
    model = PromptVersion
    extra = 0
    fields = ("version", "system_prompt", "notes")


@admin.register(AgentPrototype)
class AgentPrototypeAdmin(admin.ModelAdmin):
    list_display = ("name", "opportunity", "context_recipe", "status", "updated_at")
    list_filter = ("status", "context_recipe")
    search_fields = ("name", "goal")
    inlines = [PromptVersionInline, TestCaseInline]
    readonly_fields = ("created_at", "updated_at")


@admin.register(Tool)
class ToolAdmin(admin.ModelAdmin):
    list_display = ("name", "handler_path")
    search_fields = ("name",)


@admin.register(PromptVersion)
class PromptVersionAdmin(admin.ModelAdmin):
    list_display = ("prototype", "version", "is_locked")
    list_filter = ("prototype",)

    @admin.display(boolean=True)
    def is_locked(self, obj):
        return obj.is_locked


@admin.register(TestCase)
class TestCaseAdmin(admin.ModelAdmin):
    list_display = ("name", "prototype", "frozen_at", "supersedes")
    list_filter = ("prototype",)
    readonly_fields = ("frozen_at", "created_at", "updated_at")


class EvaluationResultInline(admin.TabularInline):
    model = EvaluationResult
    extra = 0
    fields = (
        "test_case",
        "human_verdict",
        "judge_score",
        "hallucination_flag",
        "citation_flag",
        "latency_ms",
    )
    readonly_fields = ("test_case",)


@admin.register(EvaluationRun)
class EvaluationRunAdmin(admin.ModelAdmin):
    list_display = ("id", "prototype", "prompt_version", "model_id", "started_at", "finished_at")
    list_filter = ("prototype", "provider")
    inlines = [EvaluationResultInline]
    readonly_fields = ("created_at", "updated_at")


@admin.register(EvaluationResult)
class EvaluationResultAdmin(admin.ModelAdmin):
    list_display = ("test_case", "run", "final_verdict", "judge_score", "human_verdict")
    list_filter = ("run__prototype", "hallucination_flag", "citation_flag")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Final verdict")
    def final_verdict(self, obj):
        return obj.final_verdict
