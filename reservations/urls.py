from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("login/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("register/", views.register_view, name="register"),

    # CRUD Ruangan
    path("rooms/", views.room_list_view, name="room_list"),
    path("rooms/new/", views.room_create_view, name="room_create"),
    path("rooms/<int:pk>/edit/", views.room_edit_view, name="room_edit"),
    path("rooms/<int:pk>/delete/", views.room_delete_view, name="room_delete"),

    # CRUD & Alur Reservasi
    path("reservations/", views.reservation_list_view, name="reservation_list"),
    path("reservations/new/", views.reservation_create_view, name="reservation_create"),
    path("reservations/<int:pk>/", views.reservation_detail_view, name="reservation_detail"),
    path("reservations/<int:pk>/edit/", views.reservation_edit_view, name="reservation_edit"),
    path("reservations/<int:pk>/cancel/", views.reservation_cancel_view, name="reservation_cancel"),
    path("reservations/<int:pk>/review/", views.reservation_review_view, name="reservation_review"),
]
