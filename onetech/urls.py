from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Administração Conecta"
admin.site.site_title = "Conecta"
admin.site.index_title = "Administração do Conecta"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
]
