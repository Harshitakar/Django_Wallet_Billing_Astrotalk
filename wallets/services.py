from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import RechargeTransaction, Wallet


@transaction.atomic
def complete_recharge(reference, user=None):
    """Complete an owner's recharge callback exactly once and return the transaction."""
    recharge_query = RechargeTransaction.objects.select_for_update().filter(reference=reference)
    if user is not None:
        recharge_query = recharge_query.filter(user=user)
    recharge = recharge_query.get()
    if recharge.status == RechargeTransaction.Status.SUCCESS:
        return recharge
    if recharge.status == RechargeTransaction.Status.FAILED:
        raise ValidationError("A failed recharge cannot be completed.")
    wallet, _ = Wallet.objects.select_for_update().get_or_create(user=recharge.user)
    wallet.balance += recharge.amount
    wallet.save(update_fields=["balance", "updated_at"])
    recharge.status = RechargeTransaction.Status.SUCCESS
    recharge.completed_at = timezone.now()
    recharge.save(update_fields=["status", "completed_at"])
    return recharge


@transaction.atomic
def fail_recharge(reference, user=None):
    """Mark an owner's pending recharge as failed without crediting the wallet."""
    recharge_query = RechargeTransaction.objects.select_for_update().filter(reference=reference)
    if user is not None:
        recharge_query = recharge_query.filter(user=user)
    recharge = recharge_query.get()
    if recharge.status == RechargeTransaction.Status.SUCCESS:
        raise ValidationError("A successful recharge cannot be marked as failed.")
    recharge.status = RechargeTransaction.Status.FAILED
    recharge.completed_at = timezone.now()
    recharge.save(update_fields=["status", "completed_at"])
    return recharge
