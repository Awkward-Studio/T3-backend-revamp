"""
URL configuration for workflow_manager project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path
from django.urls import include
from django.conf import settings
from django.conf.urls.static import static
from django.http import JsonResponse
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def health_check(_request):
    return JsonResponse(
        {
            "status": "ok",
            "service": "t3-backend-revamp",
            "docs": "/api/docs/",
            "schema": "/api/schema/",
        }
    )

urlpatterns = [
    path("", health_check, name="health-check"),
    path("health/", health_check, name="health-check"),
    path("admin/", admin.site.urls),
    path("api/", include("users.urls")),
    path("api/", include("jobcards.urls")),
    path("api/", include("inventory.urls")),
    path("api/", include("billing.urls")),
    path("api/", include("catalog.urls")),
    path("api/", include("vehicle_management.urls")),
    path("api/", include("media_store.urls")),
    path("api/compat/whatsapp/", include("whatsapp_integration.urls")),
    path("api/compat/", include("workflow_manager.compat_urls")),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
