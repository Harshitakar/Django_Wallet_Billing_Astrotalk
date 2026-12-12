from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from wallets.models import Wallet
from .models import BillingRecord, ConsultationSession


@transaction.atomic
def transition_session(session, action, actor):
    """Apply a validated state transition and return the locked session."""
    session = ConsultationSession.objects.select_for_update().get(pk=session.pk)
    transitions = {
        "assign": (ConsultationSession.Status.UNASSIGNED, ConsultationSession.Status.ASSIGNED),
        "accept": (ConsultationSession.Status.ASSIGNED, ConsultationSession.Status.ACCEPTED),
        "start": (ConsultationSession.Status.ACCEPTED, ConsultationSession.Status.IN_PROGRESS),
        "end": (ConsultationSession.Status.IN_PROGRESS, ConsultationSession.Status.COMPLETED),
    }
    if action not in transitions or session.status != transitions[action][0]:
        raise ValidationError(f"Cannot {action} session from state {session.status}.")
    if action == "start":
        wallet = Wallet.objects.select_for_update().get(user=session.user)
        if wallet.balance < session.per_minute_cost * 5:
            raise ValidationError("At least five minutes of wallet balance are required.")
        if ConsultationSession.objects.filter(user=session.user, status=ConsultationSession.Status.IN_PROGRESS).exclude(pk=session.pk).exists():
            raise ValidationError("The user already has an active session.")
        session.started_at = timezone.now()
    if action == "end":
        session.ended_at = timezone.now()
        session.ended_by = actor
        session.ending_reason = f"ended_by_{actor}"
    session.status = transitions[action][1]
    session.save()
    return session


@transaction.atomic
def bill_session(session):
    """Charge all elapsed unpaid minutes and complete when the next minute is unaffordable."""
    session = ConsultationSession.objects.select_for_update().get(pk=session.pk)
    if session.status != ConsultationSession.Status.IN_PROGRESS or not session.started_at:
        raise ValidationError("Only active sessions can be billed.")
    elapsed_minutes = int((timezone.now() - session.started_at).total_seconds() // 60)
    wallet = Wallet.objects.select_for_update().get(user=session.user)
    for minute_number in range(session.billed_minutes + 1, elapsed_minutes + 1):
        if wallet.balance < session.per_minute_cost:
            session.status = ConsultationSession.Status.COMPLETED
            session.ended_at = session.started_at + timedelta(minutes=session.billed_minutes)
            session.ended_by = ConsultationSession.EndedBy.SYSTEM
            session.ending_reason = "insufficient_balance"
            session.save()
            return session
        wallet.balance -= session.per_minute_cost
        wallet.save(update_fields=["balance", "updated_at"])
        BillingRecord.objects.create(session=session, minute_number=minute_number, amount=session.per_minute_cost)
        session.billed_minutes = minute_number
        session.total_amount += session.per_minute_cost
    session.save(update_fields=["billed_minutes", "total_amount"])
    return session
