from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import RechargeTransaction, Wallet
from .serializers import RechargeSerializer, WalletSerializer
from .services import complete_recharge, fail_recharge


def build_response(success, data, message, http_status=status.HTTP_200_OK):
    """Build the standard API response envelope."""
    return Response({"success": success, "data": data, "message": message}, status=http_status)


class WalletView(APIView):
    """Return the authenticated user's wallet."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Return the current wallet balance."""
        wallet, _ = Wallet.objects.get_or_create(user=request.user)
        return build_response(True, WalletSerializer(wallet).data, "Wallet retrieved.")


class RechargeCreateView(APIView):
    """Create a pending mock recharge."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        """Create a pending recharge transaction."""
        serializer = RechargeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        recharge = serializer.save(user=request.user)
        return build_response(True, RechargeSerializer(recharge).data, "Recharge created.", status.HTTP_201_CREATED)


class RechargeCallbackView(APIView):
    """Process a mock recharge callback."""
    permission_classes = [IsAuthenticated]

    def post(self, request, reference):
        """Process a successful or failed recharge callback idempotently."""
        callback_status = request.data.get("status", RechargeTransaction.Status.SUCCESS)
        if callback_status not in {RechargeTransaction.Status.SUCCESS, RechargeTransaction.Status.FAILED}:
            raise ValidationError("status must be success or failed.")
        try:
            if callback_status == RechargeTransaction.Status.FAILED:
                recharge = fail_recharge(reference, request.user)
            else:
                recharge = complete_recharge(reference, request.user)
        except RechargeTransaction.DoesNotExist as error:
            raise NotFound("Recharge transaction was not found.") from error
        return build_response(True, RechargeSerializer(recharge).data, "Recharge completed.")
