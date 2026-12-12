import pytest
from rest_framework.test import APIClient

from accounts.models import User
from wallets.models import Wallet


@pytest.mark.django_db
def test_registration_creates_user_role_and_wallet():
    """Create a user account and its initial wallet."""
    response = APIClient().post("/api/auth/register/", {"username": "alice", "email": "alice@example.com", "password": "Password123", "role": "USER"}, format="json")
    assert response.status_code == 201
    user = User.objects.get(username="alice")
    assert user.role == User.Role.USER
    assert Wallet.objects.filter(user=user, balance="0.00").exists()
    assert "password" not in response.data["data"]


@pytest.mark.django_db
def test_registration_creates_provider_role_and_wallet():
    """Create a provider account through the same registration endpoint."""
    response = APIClient().post("/api/auth/register/", {"username": "doctor", "email": "doctor@example.com", "password": "Password123", "role": "PROVIDER"}, format="json")
    assert response.status_code == 201
    provider = User.objects.get(username="doctor")
    assert provider.role == User.Role.PROVIDER
    assert Wallet.objects.filter(user=provider).exists()


@pytest.mark.django_db
def test_registration_rejects_duplicate_username():
    """Reject duplicate usernames."""
    User.objects.create_user(username="existing", password="Password123")
    response = APIClient().post("/api/auth/register/", {"username": "existing", "password": "Password123", "role": "USER"}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_registration_rejects_invalid_role():
    """Reject roles outside USER and PROVIDER."""
    response = APIClient().post("/api/auth/register/", {"username": "invalid-role", "password": "Password123", "role": "ADMIN"}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_registration_rejects_short_password():
    """Reject passwords shorter than eight characters."""
    response = APIClient().post("/api/auth/register/", {"username": "short-password", "password": "short", "role": "USER"}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_registration_rejects_missing_required_fields():
    """Reject registration requests missing username, password, or role."""
    response = APIClient().post("/api/auth/register/", {}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_registration_rejects_blank_username():
    """Reject blank usernames."""
    response = APIClient().post("/api/auth/register/", {"username": "", "password": "Password123", "role": "USER"}, format="json")
    assert response.status_code == 400


def test_protected_wallet_endpoint_rejects_anonymous_requests():
    """Reject unauthenticated access to the wallet endpoint."""
    response = APIClient().get("/api/wallet/")
    assert response.status_code == 401
