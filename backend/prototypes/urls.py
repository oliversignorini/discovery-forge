from django.urls import path

from .views import EvaluatePrototypeView

urlpatterns = [
    path("prototypes/<int:pk>/evaluate/", EvaluatePrototypeView.as_view(), name="prototype-evaluate"),
]
