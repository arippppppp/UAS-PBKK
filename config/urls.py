from django.contrib import admin
from django.urls import include, path

handler403 = "reservations.views.error_403"
handler404 = "reservations.views.error_404"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("", include("reservations.urls")),
]
