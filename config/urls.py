from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "CTG · área técnica"
admin.site.site_title = "CTG"

urlpatterns = [
    path("", include("core.urls")),
    path("pessoas/", include("cadastro.urls")),
    path("ensaios/", include("ensaios.urls")),
    path("mensalidades/", include("mensalidades.urls")),
    path("cobrancas/", include("cobrancas.urls")),
    path("caixas/", include("caixas.urls")),
    path("eventos/", include("eventos.urls")),
    path("acervo/", include("acervo.urls")),
    path("coreografias/", include("coreografias.urls")),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
