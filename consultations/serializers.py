from rest_framework import serializers
from .models import ConsultationSession


class SessionSerializer(serializers.ModelSerializer):
    """Serialize consultation session details."""

    def validate_provider(self, provider):
        """Ensure a selected provider has the provider role."""
        if provider is not None and provider.role != provider.Role.PROVIDER:
            raise serializers.ValidationError("The selected user is not a provider.")
        return provider

    def validate(self, attrs):
        """Reject self-consultations when the authenticated user is available."""
        request = self.context.get("request")
        provider = attrs.get("provider")
        if request and provider and provider == request.user:
            raise serializers.ValidationError("A user cannot consult with themselves.")
        return attrs

    class Meta:
        model = ConsultationSession
        fields = "__all__"
        read_only_fields = ["status", "started_at", "ended_at", "billed_minutes", "total_amount", "ended_by", "ending_reason", "user"]
