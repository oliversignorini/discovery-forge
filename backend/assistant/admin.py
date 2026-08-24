from django.contrib import admin

from .models import ChatCitation, ChatMessage, ChatSession, LLMCall, ProposedAction


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    extra = 0
    fields = ("role", "content", "context_truncated", "llm_call")
    readonly_fields = ("llm_call",)


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "context_type", "context_id", "title", "updated_at")
    list_filter = ("context_type",)
    inlines = [ChatMessageInline]
    readonly_fields = ("created_at", "updated_at")


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("session", "role", "context_truncated", "created_at")
    list_filter = ("role", "context_truncated")
    search_fields = ("content",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(ChatCitation)
class ChatCitationAdmin(admin.ModelAdmin):
    list_display = ("ref_id", "message", "target_content_type", "target_object_id")
    list_filter = ("target_content_type",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(ProposedAction)
class ProposedActionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "action_type",
        "status",
        "target_content_type",
        "parent_content_type",
        "reviewed_by",
        "created_at",
    )
    list_filter = ("action_type", "status")
    readonly_fields = (
        "applied_content_type",
        "applied_object_id",
        "created_at",
        "updated_at",
    )
    filter_horizontal = ("citations",)


@admin.register(LLMCall)
class LLMCallAdmin(admin.ModelAdmin):
    list_display = ("id", "provider", "model", "input_tokens", "output_tokens", "cost_estimate", "created_at")
    list_filter = ("provider", "model")
    readonly_fields = [f.name for f in LLMCall._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
