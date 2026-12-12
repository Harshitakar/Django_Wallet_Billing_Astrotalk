from django.urls import path
from .views import RechargeCallbackView, RechargeCreateView, WalletView

urlpatterns = [
    path("", WalletView.as_view()),
    path("recharges/", RechargeCreateView.as_view()),
    path("recharges/<str:reference>/callback/", RechargeCallbackView.as_view()),
]
