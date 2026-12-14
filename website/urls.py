from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("i18n/", include("django.conf.urls.i18n")),
    path("admin/", admin.site.urls),
    path("", include("main.urls")),
]

handler400 = "main.errors.bad_request"
handler403 = "main.errors.forbidden"
handler404 = "main.errors.not_found"
handler500 = "main.errors.server_error"
