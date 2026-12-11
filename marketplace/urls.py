from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health),
    path("admin/companies", views.api, {"route": "admin/companies"}),
    path("<path:route>", views.api),
]
