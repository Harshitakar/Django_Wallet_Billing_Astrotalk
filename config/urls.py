from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from accounts.views import RegistrationView

urlpatterns = [
    path("api/auth/register/", RegistrationView.as_view(), name="register"),
    path("api/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/wallet/", include("wallets.urls")),
    path("api/sessions/", include("consultations.urls")),
]
