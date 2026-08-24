from django.urls import path

from .views import EmergingPatternsView

urlpatterns = [
    path("emerging/", EmergingPatternsView.as_view(), name="patterns-emerging"),
]
