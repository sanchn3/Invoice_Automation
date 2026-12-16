from django.urls import path

from . import views

urlpatterns = [
    path("", views.home_redirect, name="home"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("invoices/pipeline/", views.admin_home, name="admin_home"),
    path("accounting/review/", views.accounting_home, name="accounting_home"),
    path("reports/", views.lead_home, name="lead_home"),
]
