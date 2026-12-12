from django.urls import path
from .views import SessionCreateView, SessionActionView, SessionBillView

urlpatterns = [
    path("", SessionCreateView.as_view()),
    path("<uuid:session_id>/bill/", SessionBillView.as_view()),
    path("<uuid:session_id>/<str:action>/", SessionActionView.as_view()),
]
