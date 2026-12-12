from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers
from wallets.models import Wallet

User = get_user_model()


class RegistrationSerializer(serializers.ModelSerializer):
    """Validate registration data and create a user with a wallet."""

    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(choices=User.Role.choices)

    class Meta:
        model = User
        fields = ["id", "username", "email", "password", "role"]
        read_only_fields = ["id"]

    @transaction.atomic
    def create(self, validated_data):
        """Create a user and its initial zero-balance wallet."""
        password = validated_data.pop("password")
        user = User.objects.create_user(password=password, **validated_data)
        Wallet.objects.create(user=user)
        return user
