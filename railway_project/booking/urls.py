from django.urls import path
from django.views.generic import TemplateView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from . import api_views

urlpatterns = [
    # --- COMBINED FRONTEND PAGES (Port 8000) ---
    path('', TemplateView.as_view(template_name='index.html'), name='home'),
    path('index.html', TemplateView.as_view(template_name='index.html'), name='index_page'),
    path('login.html', TemplateView.as_view(template_name='login.html'), name='login_page'),
    path('register.html', TemplateView.as_view(template_name='register.html'), name='register_page'),
    path('book.html', TemplateView.as_view(template_name='book.html'), name='book_page'),
    path('dashboard.html', TemplateView.as_view(template_name='dashboard.html'), name='dashboard_page'),

    # --- AUTHENTICATION ---
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/register/', api_views.api_register, name='api_register'),

    # --- TRAINS & BOOKINGS ---
    path('api/trains/', api_views.api_train_list, name='api_trains'),
    path('api/bookings/', api_views.api_booking_list, name='api_booking_list'),
    path('api/bookings/create/', api_views.api_create_booking, name='api_create_booking'),
    path('api/bookings/<int:booking_id>/pay/', api_views.api_process_payment, name='api_process_payment'),
    path('api/bookings/<int:booking_id>/cancel/', api_views.api_cancel_booking, name='api_cancel_booking'),
    path('api/bookings/<int:booking_id>/download/', api_views.api_download_ticket, name='api_download_ticket'),

    # --- DASHBOARD, PNR & GEMINI AI CHATBOT ---
    path('api/dashboard/', api_views.api_dashboard_data, name='api_dashboard'),
    path('api/pnr/', api_views.api_pnr_lookup, name='api_pnr'),
    path('api/chat/', api_views.api_chat_endpoint, name='api_chat'),
]