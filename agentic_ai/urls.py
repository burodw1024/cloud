from recruitment import views as hiring
from django.urls import path
from . import views
from .bangla_summary import summary_api
from .whatsapp import whatsapp_api
from .setup_views import query_page, setup_page
from .module_admin import module_manager
from .access_admin import access_manager, directory_manager
from .policy_board import policy_board
from .performance_dashboard import performance_dashboard
from .dashboard_studio import studio, dashboard_api
from .reporting_admin import reporting_settings
from .report_service_access import service_access
from .report_history import report_history, report_run
from .powerbi import powerbi_export
from .powerbi_publish import powerbi_publish
from .scheduled_reports import schedule_operations, schedule_page
from .services import services_page, check_whatsapp

app_name = "agentic_ai"

urlpatterns = [
    path("recruitment/", hiring.board, name="recruitment"),
    path("recruitment/<int:pk>/", hiring.vacancy, name="vacancy"),
    path("data-access/board/", policy_board, name="policy_board"),
    path('services/', services_page, name='services'),
    path('api/services/whatsapp/check/', check_whatsapp, name='whatsapp_service_check'),
    path("api/summary/", summary_api, name="summary_api"),
    path("api/whatsapp/", whatsapp_api, name="whatsapp_api"),
    path("api/share/<str:channel>/", whatsapp_api, name="report_share_api"),
    path('api/website-query/', views.public_website_query_api, name='public_website_query_api'),
    path("", query_page, name="query_page"),
    path("scheduled/", schedule_page, name="schedule_page"),
    path("scheduled/operations/", schedule_operations, name="schedule_operations"),
    path("reports/", report_history, name="report_history"),
    path("reports/<uuid:run_id>/", report_run, name="report_run"),
    path("reports/<uuid:run_id>/power-bi/", powerbi_export, name="powerbi_export"),
    path("reports/<uuid:run_id>/power-bi/publish/", powerbi_publish, name="powerbi_publish"),
    path("analytics/", studio, name="analytics"),
    path("api/dashboards/", dashboard_api, name="dashboard_publish_api"),
    path("service-access/", service_access, name="service_access"),
    path("reporting-settings/", reporting_settings, name="reporting_settings"),
    path("performance/", performance_dashboard, name="performance"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("setup/", setup_page, name="setup"),
    path("modules/", module_manager, name="modules"),
    path('data-access/', access_manager, name='data_access'),
    path('data-access/directory/', directory_manager, name='access_directory'),
    path("api/query/", views.agentic_query_api, name="agentic_query_api"),
    path("api/logs/", views.logs_api, name="logs_api"),
]
