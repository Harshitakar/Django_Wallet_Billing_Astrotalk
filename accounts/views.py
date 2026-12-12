from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from .serializers import RegistrationSerializer


class RegistrationView(APIView):
    """Register a user or provider and create its wallet."""

    permission_classes = [AllowAny]

    def post(self, request):
        """Create a user account for the requested supported role."""
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            {"success": True, "data": RegistrationSerializer(user).data, "message": "Registration successful."},
            status=status.HTTP_201_CREATED,
        )
