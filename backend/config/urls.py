from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.suppfe.api.views import BrandingMediaView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.suppfe.api.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    # Sert uniquement MEDIA_ROOT/branding/ quel que soit DEBUG (jamais /media/deliverables/)
    path("media/branding/<str:filename>", BrandingMediaView.as_view(), name="branding-media"),
]
