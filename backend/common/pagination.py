from rest_framework.pagination import CursorPagination


class DefaultCursorPagination(CursorPagination):
    """DRF's CursorPagination defaults to ordering by `-created`, which doesn't
    exist on any model here — every model's timestamp field is `created_at`
    (TimeStampedModel). Every domain model has it, so this is safe as a
    project-wide default."""

    ordering = "-created_at"
    page_size = 25
