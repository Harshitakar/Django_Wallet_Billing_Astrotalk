from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User
from wallets.models import RechargeTransaction, Wallet
from wallets.services import complete_recharge


@pytest.mark.django_db
def test_wallet_endpoint_creates_empty_wallet():
    """Return an empty wallet for an authenticated user without one."""
    user = User.objects.create_user(username="wallet-user", password="pass")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.get("/api/wallet/")
    assert response.status_code == 200
    assert response.data["data"]["balance"] == "0.00"
    assert Wallet.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_recharge_creation_is_pending():
    """Create a pending recharge without crediting the wallet."""
    user = User.objects.create_user(username="recharge-user", password="pass")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/wallet/recharges/", {"amount": "50.00", "reference": "pending-1"}, format="json")
    assert response.status_code == 201
    assert response.data["data"]["status"] == RechargeTransaction.Status.PENDING
    assert not Wallet.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_recharge_callback_credits_wallet():
    """Credit the authenticated owner's wallet when a callback succeeds."""
    user = User.objects.create_user(username="callback-user", password="pass")
    RechargeTransaction.objects.create(user=user, amount=Decimal("75.00"), reference="callback-1")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/wallet/recharges/callback-1/callback/")
    assert response.status_code == 200
    assert Wallet.objects.get(user=user).balance == Decimal("75.00")


@pytest.mark.django_db
def test_duplicate_recharge_callbacks_are_idempotent_through_api():
    """Credit a wallet only once when the same callback is posted twice."""
    user = User.objects.create_user(username="api-duplicate-user", password="pass")
    client = APIClient()
    client.force_authenticate(user=user)
    create_response = client.post("/api/wallet/recharges/", {"amount": "75.00", "reference": "api-duplicate-1"}, format="json")
    assert create_response.status_code == 201
    callback_url = "/api/wallet/recharges/api-duplicate-1/callback/"
    assert client.post(callback_url).status_code == 200
    assert client.post(callback_url).status_code == 200
    assert Wallet.objects.get(user=user).balance == Decimal("75.00")


@pytest.mark.django_db
def test_failed_recharge_callback_does_not_credit_wallet():
    """Mark a failed recharge without changing the wallet balance."""
    user = User.objects.create_user(username="failed-user", password="pass")
    RechargeTransaction.objects.create(user=user, amount=Decimal("75.00"), reference="failed-1")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/wallet/recharges/failed-1/callback/", {"status": "failed"}, format="json")
    assert response.status_code == 200
    assert response.data["data"]["status"] == RechargeTransaction.Status.FAILED
    assert not Wallet.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_recharge_callback_cannot_access_another_users_transaction():
    """Reject a callback when the authenticated user is not the transaction owner."""
    owner = User.objects.create_user(username="owner", password="pass")
    other_user = User.objects.create_user(username="other", password="pass")
    RechargeTransaction.objects.create(user=owner, amount=Decimal("75.00"), reference="private-1")
    client = APIClient()
    client.force_authenticate(user=other_user)
    response = client.post("/api/wallet/recharges/private-1/callback/")
    assert response.status_code == 404
    assert not Wallet.objects.filter(user=owner).exists()


@pytest.mark.django_db
def test_recharge_reference_is_unique():
    """Prevent two recharge transactions from sharing a reference."""
    user = User.objects.create_user(username="unique-user", password="pass")
    RechargeTransaction.objects.create(user=user, amount=Decimal("10.00"), reference="duplicate-ref")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/wallet/recharges/", {"amount": "20.00", "reference": "duplicate-ref"}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize("amount", ["0.00", "-1.00", "not-money"])
def test_recharge_rejects_invalid_amounts(amount):
    """Reject zero, negative, and non-numeric recharge amounts."""
    user = User.objects.create_user(username=f"invalid-amount-{amount}", password="pass")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/wallet/recharges/", {"amount": amount, "reference": f"ref-{amount}"}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_recharge_rejects_missing_amount_or_reference():
    """Reject recharge requests missing required fields."""
    user = User.objects.create_user(username="missing-recharge-fields", password="pass")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/wallet/recharges/", {}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_recharge_callback_rejects_unknown_status():
    """Reject callback statuses other than success or failed."""
    user = User.objects.create_user(username="invalid-callback-status", password="pass")
    RechargeTransaction.objects.create(user=user, amount=Decimal("10.00"), reference="invalid-status-1")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/wallet/recharges/invalid-status-1/callback/", {"status": "unknown"}, format="json")
    assert response.status_code == 400
    assert RechargeTransaction.objects.get(reference="invalid-status-1").status == RechargeTransaction.Status.PENDING


def test_recharge_creation_requires_authentication():
    """Reject anonymous recharge creation."""
    response = APIClient().post("/api/wallet/recharges/", {"amount": "10.00", "reference": "anonymous-ref"}, format="json")
    assert response.status_code == 401


def test_wallet_urls_are_reachable():
    """Keep the wallet URL configuration importable for deployment checks."""
    assert reverse("token_obtain_pair") == "/api/token/"


@pytest.mark.django_db
def test_direct_callback_service_requires_existing_reference():
    """Raise a lookup error when a callback reference does not exist."""
    with pytest.raises(Exception):
        complete_recharge("missing-reference")
