from django.urls import path
from django.contrib.auth import views as auth_views
from . import views
from .forms import CustomAuthenticationForm

urlpatterns = [
    path('', views.home, name='home'),
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html', authentication_form=CustomAuthenticationForm), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('logout-redirect/', views.logout_and_redirect, name='logout_redirect'),
    path('termos-de-uso/', views.terms_of_use, name='terms_of_use'),
    path('privacidade/', views.privacy_policy, name='privacy_policy'),
    path('aceitar-termos/', views.require_terms_acceptance, name='require_terms_acceptance'),
    path('delete-account/', views.delete_account, name='delete_account'),
    path('redirecionar/', views.login_redirect, name='login_redirect'),
    path('painel-atleta/', views.athlete_dashboard, name='athlete_dashboard'),
    path('painel-atleta/estatisticas/', views.athlete_stats, name='athlete_stats'),
    path('api/check-athlete-name/', views.api_check_athlete_name, name='api_check_athlete_name'),
    path('api/agenda/', views.api_court_agenda, name='api_court_agenda'),
    path('api/agenda/mensal/', views.api_monthly_agenda, name='api_monthly_agenda'),
    path('para-clubes/', views.club_landing_page, name='club_landing_page'),
    path('painel-atleta/calendario/', views.athlete_calendar, name='athlete_calendar'),
    path('api/admin/leads-count/', views.api_uncontacted_leads_count, name='api_uncontacted_leads_count'),
    path('manifest.json', views.manifest_json, name='manifest_json'),
    path('sw.js', views.service_worker_js, name='service_worker_js'),
    path('pwa/start/', views.pwa_start, name='pwa_start'),
    path('offline/', views.pwa_offline, name='pwa_offline'),
    path('instalar/', views.pwa_install_guide, name='pwa_install_guide'),
]
