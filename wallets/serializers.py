from rest_framework import serializers
from .models import RechargeTransaction, Wallet


class WalletSerializer(serializers.ModelSerializer):
    """Serialize a wallet balance."""

    class Meta:
        model = Wallet
        fields = ["id", "balance"]


class RechargeSerializer(serializers.ModelSerializer):
    """Validate recharge creation input."""

    class Meta:
        model = RechargeTransaction
        fields = ["amount", "reference", "status"]
        read_only_fields = ["status"]
