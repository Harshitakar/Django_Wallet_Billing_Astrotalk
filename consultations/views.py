from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import ConsultationSession
from .serializers import SessionSerializer
from .services import bill_session, transition_session

User = get_user_model()


def build_response(success, data, message, http_status=status.HTTP_200_OK):
    """Build the standard API response envelope."""
    return Response({"success": success, "data": data, "message": message}, status=http_status)


class SessionCreateView(APIView):
    """Create a consultation session."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        """Create an unassigned session for the authenticated user."""
        serializer = SessionSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        session = serializer.save(user=request.user)
        return build_response(True, SessionSerializer(session).data, "Session created.", status.HTTP_201_CREATED)


class SessionActionView(APIView):
    """Apply a state-machine action to a consultation session."""
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id, action):
        """Apply the requested session action."""
        session = get_object_or_404(ConsultationSession, pk=session_id)
        if action == "assign":
            if request.user.role != User.Role.PROVIDER:
                raise PermissionDenied("Only providers can assign sessions.")
            provider_id = request.data.get("provider_id")
            if not provider_id:
                raise ValidationError("provider_id is required when assigning a session.")
            provider = get_object_or_404(User, pk=provider_id, role=User.Role.PROVIDER)
            if provider == session.user:
                raise ValidationError("A user cannot be assigned as their own provider.")
            session.provider = provider
            session.save(update_fields=["provider"])
        elif action == "accept" and request.user != session.provider:
            raise PermissionDenied("Only the assigned provider can accept this session.")
        elif action == "start" and request.user != session.user:
            raise PermissionDenied("Only the session user can start it.")
        elif action == "end" and request.user not in {session.user, session.provider}:
            raise PermissionDenied("You are not allowed to modify this session.")
        actor = "provider" if request.user == session.provider else "user"
        if action == "end":
            session = bill_session(session)
            if session.status == ConsultationSession.Status.COMPLETED:
                return build_response(True, SessionSerializer(session).data, "Session completed.")
        session = transition_session(session, action, actor)
        return build_response(True, SessionSerializer(session).data, "Session updated.")


class SessionBillView(APIView):
    """Bill elapsed time for an active session."""
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        """Bill all currently elapsed minutes."""
        session = get_object_or_404(ConsultationSession, pk=session_id)
        if request.user not in {session.user, session.provider}:
            raise PermissionDenied("You are not allowed to bill this session.")
        session = bill_session(session)
        return build_response(True, SessionSerializer(session).data, "Session billed.")
