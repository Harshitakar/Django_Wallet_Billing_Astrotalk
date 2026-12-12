from rest_framework import serializers
from .models import ConsultationSession


class SessionSerializer(serializers.ModelSerializer):
    """Serialize consultation session details."""

    class Meta:
        model = ConsultationSession
        fields = "__all__"
        read_only_fields = ["status", "started_at", "ended_at", "billed_minutes", "total_amount", "ended_by", "ending_reason", "user"]
