from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import TemplateView

from . import projects, views
from .forms import LoginForm

urlpatterns = [
    path("projects/", projects.projects, name="projects"),
    path("projects/<int:pk>/", projects.project_detail, name="project_detail"),
    path("api/search/", views.search_index, name="search_index"),
    path("sitemap.xml", TemplateView.as_view(template_name="sitemap.xml", content_type="application/xml"), name="sitemap"),
    path("robots.txt", TemplateView.as_view(template_name="robots.txt", content_type="text/plain"), name="robots"),
    path("quick-fit/", views.quick_fit, name="quick_fit"),
    path("quick-fit/pressure/", views.pressure_check, name="pressure_check"),
    path("quick-fit/transfer/", views.quick_fit_transfer, name="quick_fit_transfer"),
    path("crosscheck/", views.crosscheck, name="crosscheck"),
    path("api/crosscheck/", views.api_crosscheck, name="api_crosscheck"),
    path("account/data/", views.account_data, name="account_data"),
    path("data-info/", views.data_info, name="data_info"),
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path("login/", auth_views.LoginView.as_view(template_name="auth/login.html", authentication_form=LoginForm,
                                                redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("datasets/", views.dataset_list, name="dataset_list"),
    path("datasets/new/", views.dataset_create, name="dataset_create"),
    path("datasets/<int:pk>/compare/", views.compare_isotherms, name="compare_isotherms"),
    path("datasets/<int:pk>/", views.dataset_detail, name="dataset_detail"),
    path("datasets/<int:pk>/delete/", views.dataset_delete, name="dataset_delete"),

    path("calculate/", views.calculate, name="calculate"),
    path("results/", views.result_list, name="result_list"),
    path("results/compare/", views.compare_results, name="compare_results"),
    path("results/<int:pk>/", views.result_detail, name="result_detail"),
    path("results/<int:pk>/delete/", views.result_delete, name="result_delete"),
    path("results/<int:pk>/export.csv", views.result_export, name="result_export"),

    path("reference/", views.reference, name="reference"),
    path("reference/export.csv", views.reference_export, name="reference_export"),

    path("api/datasets/<int:pk>/preview/", views.dataset_preview, name="dataset_preview"),
    path("api/calculate/", views.api_calculate, name="api_calculate"),
    path("api/recover/", views.api_recover, name="api_recover"),
    path("api/datasets/<int:pk>/evaluate/", views.api_evaluate, name="api_evaluate"),
]
