from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

admin.site.site_header = "DiscoveryForge admin"
admin.site.site_title = "DiscoveryForge"
admin.site.index_title = "Discovery operations"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path("api/auth/token/", TokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("api/", include("common.urls")),
    path("api/", include("discovery.urls")),
    path("api/", include("opportunities.urls")),
    path("api/", include("prototypes.urls")),
    path("api/", include("patterns.urls")),
    path("api/", include("assistant.urls")),
]
