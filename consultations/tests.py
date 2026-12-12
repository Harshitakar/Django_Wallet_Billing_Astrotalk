from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
import pytest
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import User
from consultations.models import ConsultationSession
from consultations.services import bill_session, transition_session
from wallets.models import RechargeTransaction, Wallet
from wallets.services import complete_recharge


@pytest.mark.django_db
def test_user_cannot_start_without_five_minutes_balance():
    """Reject session start when the wallet has less than five minutes."""
    user = User.objects.create_user(username="user", password="pass")
    provider = User.objects.create_user(username="provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("49.99"))
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="accepted_by_provider")
    with pytest.raises(Exception):
        transition_session(session, "start", "user")


@pytest.mark.django_db
def test_api_start_rejects_insufficient_five_minute_balance():
    """Return HTTP 400 when the API user cannot meet the five-minute minimum."""
    user = User.objects.create_user(username="api-low-balance-user", password="pass")
    provider = User.objects.create_user(username="api-low-balance-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("49.99"))
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="accepted_by_provider")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(f"/api/sessions/{session.id}/start/")
    assert response.status_code == 400
    assert ConsultationSession.objects.get(pk=session.id).status == ConsultationSession.Status.ACCEPTED


@pytest.mark.django_db
def test_api_start_accepts_exact_five_minute_balance():
    """Allow a session to start when the wallet exactly covers five minutes."""
    user = User.objects.create_user(username="exact-minimum-user", password="pass")
    provider = User.objects.create_user(username="exact-minimum-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("50.00"))
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="accepted_by_provider")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(f"/api/sessions/{session.id}/start/")
    assert response.status_code == 200
    assert response.data["data"]["status"] == ConsultationSession.Status.IN_PROGRESS


@pytest.mark.django_db
def test_duplicate_recharge_callback_credits_once():
    """Credit a successful recharge only once for repeated callbacks."""
    user = User.objects.create_user(username="user", password="pass")
    Wallet.objects.create(user=user)
    RechargeTransaction.objects.create(user=user, amount=Decimal("100.00"), reference="ref-1")
    complete_recharge("ref-1", user)
    complete_recharge("ref-1", user)
    assert Wallet.objects.get(user=user).balance == Decimal("100.00")


@pytest.mark.django_db
def test_duplicate_billing_does_not_charge_twice():
    """Charge an elapsed minute only once when billing is repeated."""
    user = User.objects.create_user(username="user", password="pass")
    provider = User.objects.create_user(username="provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("100.00"))
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="in_progress", started_at=timezone.now() - timedelta(minutes=1))
    with patch("consultations.services.timezone.now", return_value=session.started_at + timedelta(minutes=1)):
        bill_session(session)
        bill_session(session)
    assert Wallet.objects.get(user=user).balance == Decimal("90.00")
    assert session.billing_records.count() == 1


@pytest.mark.django_db
def test_insufficient_balance_completes_session_without_negative_wallet():
    """Complete a session when the wallet cannot pay the next minute."""
    user = User.objects.create_user(username="user", password="pass")
    provider = User.objects.create_user(username="provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("10.00"))
    started_at = timezone.now() - timedelta(minutes=2)
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="in_progress", started_at=started_at)
    with patch("consultations.services.timezone.now", return_value=started_at + timedelta(minutes=2)):
        session = bill_session(session)
    wallet = Wallet.objects.get(user=user)
    assert session.status == ConsultationSession.Status.COMPLETED
    assert session.ended_by == ConsultationSession.EndedBy.SYSTEM
    assert session.ending_reason == "insufficient_balance"
    assert wallet.balance == Decimal("0.00")


@pytest.mark.django_db
def test_api_billing_automatically_completes_when_next_minute_is_unaffordable():
    """Complete an active session through the API when the next minute cannot be paid."""
    user = User.objects.create_user(username="api-exhausted-user", password="pass")
    provider = User.objects.create_user(username="api-exhausted-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("10.00"))
    started_at = timezone.now() - timedelta(minutes=2)
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="in_progress", started_at=started_at)
    client = APIClient()
    client.force_authenticate(user=user)
    with patch("consultations.services.timezone.now", return_value=started_at + timedelta(minutes=2)):
        response = client.post(f"/api/sessions/{session.id}/bill/")
    assert response.status_code == 200
    assert response.data["data"]["status"] == ConsultationSession.Status.COMPLETED
    assert response.data["data"]["ended_by"] == ConsultationSession.EndedBy.SYSTEM
    assert response.data["data"]["ending_reason"] == "insufficient_balance"
    assert response.data["data"]["billed_minutes"] == 1
    assert Wallet.objects.get(user=user).balance == Decimal("0.00")


@pytest.mark.django_db
def test_happy_path_bills_two_minutes_and_ends():
    """Bill two minutes and complete a normally ended consultation."""
    user = User.objects.create_user(username="user", password="pass")
    provider = User.objects.create_user(username="provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("100.00"))
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="accepted_by_provider")
    session = transition_session(session, "start", "user")
    with patch("consultations.services.timezone.now", return_value=session.started_at + timedelta(minutes=2)):
        session = bill_session(session)
    session = transition_session(session, "end", "user")
    assert session.billed_minutes == 2
    assert session.total_amount == Decimal("20.00")
    assert Wallet.objects.get(user=user).balance == Decimal("80.00")


@pytest.mark.django_db
def test_invalid_state_transition_is_rejected():
    """Reject ending a session that has not started."""
    user = User.objects.create_user(username="user", password="pass")
    provider = User.objects.create_user(username="provider", password="pass", role="PROVIDER")
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"))
    with pytest.raises(Exception):
        transition_session(session, "end", "user")


@pytest.mark.django_db
def test_invalid_state_transition_returns_http_400():
    """Return HTTP 400 when an API client ends an unstarted session."""
    user = User.objects.create_user(username="user", password="pass")
    provider = User.objects.create_user(username="provider", password="pass", role="PROVIDER")
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="accepted_by_provider")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(f"/api/sessions/{session.id}/end/")
    assert response.status_code == 400


@pytest.mark.django_db
def test_full_api_lifecycle_supports_assign_accept_start_and_provider_end():
    """Allow the required API state-machine actions in the correct order."""
    user = User.objects.create_user(username="lifecycle-user", password="pass")
    provider = User.objects.create_user(username="lifecycle-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("50.00"))
    user_client = APIClient()
    user_client.force_authenticate(user=user)
    create_response = user_client.post("/api/sessions/", {"provider": str(provider.id), "per_minute_cost": "10.00"}, format="json")
    session_id = create_response.data["data"]["id"]
    provider_client = APIClient()
    provider_client.force_authenticate(user=provider)
    assert provider_client.post(f"/api/sessions/{session_id}/assign/", {"provider_id": str(provider.id)}, format="json").status_code == 200
    assert provider_client.post(f"/api/sessions/{session_id}/accept/").status_code == 200
    assert user_client.post(f"/api/sessions/{session_id}/start/").status_code == 200
    assert provider_client.post(f"/api/sessions/{session_id}/end/").status_code == 200
    assert ConsultationSession.objects.get(pk=session_id).status == ConsultationSession.Status.COMPLETED


@pytest.mark.django_db
def test_billing_endpoint_bills_an_active_session():
    """Route the billing URL to the billing view for an active session."""
    user = User.objects.create_user(username="billing-api-user", password="pass")
    provider = User.objects.create_user(username="billing-api-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("100.00"))
    started_at = timezone.now() - timedelta(minutes=1)
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="in_progress", started_at=started_at)
    client = APIClient()
    client.force_authenticate(user=user)
    with patch("consultations.services.timezone.now", return_value=started_at + timedelta(minutes=1)):
        response = client.post(f"/api/sessions/{session.id}/bill/")
    assert response.status_code == 200
    assert response.data["data"]["billed_minutes"] == 1
    assert response.data["data"]["total_amount"] == "10.00"


@pytest.mark.django_db
def test_duplicate_billing_requests_are_idempotent_through_api():
    """Do not charge twice when the billing endpoint is called repeatedly."""
    user = User.objects.create_user(username="api-duplicate-billing-user", password="pass")
    provider = User.objects.create_user(username="api-duplicate-billing-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("100.00"))
    started_at = timezone.now() - timedelta(minutes=1)
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="in_progress", started_at=started_at)
    client = APIClient()
    client.force_authenticate(user=user)
    with patch("consultations.services.timezone.now", return_value=started_at + timedelta(minutes=1)):
        first_response = client.post(f"/api/sessions/{session.id}/bill/")
        second_response = client.post(f"/api/sessions/{session.id}/bill/")
    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert Wallet.objects.get(user=user).balance == Decimal("90.00")
    assert ConsultationSession.objects.get(pk=session.id).billing_records.count() == 1


@pytest.mark.django_db
def test_pdf_happy_path_runs_recharge_to_two_minute_billing_via_api():
    """Cover the PDF happy path from recharge through two-minute billing and end."""
    user = User.objects.create_user(username="pdf-user", password="pass")
    provider = User.objects.create_user(username="pdf-provider", password="pass", role="PROVIDER")
    user_client = APIClient()
    user_client.force_authenticate(user=user)
    provider_client = APIClient()
    provider_client.force_authenticate(user=provider)

    recharge_response = user_client.post("/api/wallet/recharges/", {"amount": "100.00", "reference": "pdf-happy-1"}, format="json")
    assert recharge_response.status_code == 201
    assert user_client.post("/api/wallet/recharges/pdf-happy-1/callback/").status_code == 200

    create_response = user_client.post("/api/sessions/", {"provider": str(provider.id), "per_minute_cost": "10.00"}, format="json")
    session_id = create_response.data["data"]["id"]
    assert provider_client.post(f"/api/sessions/{session_id}/assign/", {"provider_id": str(provider.id)}, format="json").status_code == 200
    assert provider_client.post(f"/api/sessions/{session_id}/accept/").status_code == 200
    assert user_client.post(f"/api/sessions/{session_id}/start/").status_code == 200

    session = ConsultationSession.objects.get(pk=session_id)
    with patch("consultations.services.timezone.now", return_value=session.started_at + timedelta(minutes=2)):
        billing_response = user_client.post(f"/api/sessions/{session_id}/bill/")
    assert billing_response.status_code == 200
    assert billing_response.data["data"]["billed_minutes"] == 2
    assert billing_response.data["data"]["total_amount"] == "20.00"
    assert Wallet.objects.get(user=user).balance == Decimal("80.00")
    assert user_client.post(f"/api/sessions/{session_id}/end/").status_code == 200
    assert ConsultationSession.objects.get(pk=session_id).status == ConsultationSession.Status.COMPLETED


@pytest.mark.django_db
def test_second_active_session_is_rejected():
    """Reject a second active session for the same user."""
    user = User.objects.create_user(username="active-user", password="pass")
    provider = User.objects.create_user(username="active-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("100.00"))
    first = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="in_progress", started_at=timezone.now())
    second = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="accepted_by_provider")
    with pytest.raises(Exception):
        transition_session(second, "start", "user")
    assert first.status == ConsultationSession.Status.IN_PROGRESS


@pytest.mark.django_db
@pytest.mark.parametrize("cost", ["0.00", "-10.00", "invalid"])
def test_session_creation_rejects_invalid_per_minute_costs(cost):
    """Reject zero, negative, and non-numeric session prices."""
    user = User.objects.create_user(username=f"invalid-cost-{cost}", password="pass")
    provider = User.objects.create_user(username=f"cost-provider-{cost}", password="pass", role="PROVIDER")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/sessions/", {"provider": str(provider.id), "per_minute_cost": cost}, format="json")
    assert response.status_code == 400


def test_session_creation_requires_authentication():
    """Reject anonymous session creation."""
    response = APIClient().post("/api/sessions/", {"per_minute_cost": "10.00"}, format="json")
    assert response.status_code == 401


@pytest.mark.django_db
def test_provider_cannot_start_a_session():
    """Allow only the consultation user to start a session."""
    user = User.objects.create_user(username="start-user", password="pass")
    provider = User.objects.create_user(username="start-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("100.00"))
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="accepted_by_provider")
    client = APIClient()
    client.force_authenticate(user=provider)
    response = client.post(f"/api/sessions/{session.id}/start/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_session_creation_rejects_a_user_as_provider():
    """Reject session creation with an account that is not a provider."""
    user = User.objects.create_user(username="session-user-role-check", password="pass")
    non_provider = User.objects.create_user(username="session-non-provider", password="pass")
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post("/api/sessions/", {"provider": str(non_provider.id), "per_minute_cost": "10.00"}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_provider_cannot_bill_another_users_session():
    """Reject billing by an unrelated provider."""
    user = User.objects.create_user(username="billing-owner", password="pass")
    provider = User.objects.create_user(username="billing-provider", password="pass", role="PROVIDER")
    other_provider = User.objects.create_user(username="other-billing-provider", password="pass", role="PROVIDER")
    Wallet.objects.create(user=user, balance=Decimal("100.00"))
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="in_progress", started_at=timezone.now())
    client = APIClient()
    client.force_authenticate(user=other_provider)
    response = client.post(f"/api/sessions/{session.id}/bill/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_provider_cannot_end_another_providers_session():
    """Reject ending a session by an unrelated provider."""
    user = User.objects.create_user(username="end-owner", password="pass")
    provider = User.objects.create_user(username="end-provider", password="pass", role="PROVIDER")
    other_provider = User.objects.create_user(username="other-end-provider", password="pass", role="PROVIDER")
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"), status="in_progress", started_at=timezone.now())
    client = APIClient()
    client.force_authenticate(user=other_provider)
    response = client.post(f"/api/sessions/{session.id}/end/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_provider_cannot_assign_themselves_to_their_own_session():
    """Reject self-assignment when the session owner also has a provider role."""
    user = User.objects.create_user(username="self-assignment-provider", password="pass", role="PROVIDER")
    session = ConsultationSession.objects.create(user=user, per_minute_cost=Decimal("10.00"))
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(f"/api/sessions/{session.id}/assign/", {"provider_id": str(user.id)}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_unassigned_session_cannot_be_accepted():
    """Reject acceptance before assignment."""
    user = User.objects.create_user(username="unassigned-user", password="pass")
    provider = User.objects.create_user(username="unassigned-provider", password="pass", role="PROVIDER")
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"))
    client = APIClient()
    client.force_authenticate(user=provider)
    response = client.post(f"/api/sessions/{session.id}/accept/")
    assert response.status_code == 400


@pytest.mark.django_db
def test_unassigned_session_cannot_be_billed():
    """Reject billing for a session that is not active."""
    user = User.objects.create_user(username="inactive-user", password="pass")
    provider = User.objects.create_user(username="inactive-provider", password="pass", role="PROVIDER")
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"))
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(f"/api/sessions/{session.id}/bill/")
    assert response.status_code == 400


@pytest.mark.django_db
def test_user_cannot_assign_a_session():
    """Require a provider role to assign a session."""
    user = User.objects.create_user(username="assign-user", password="pass")
    provider = User.objects.create_user(username="assign-provider", password="pass", role="PROVIDER")
    session = ConsultationSession.objects.create(user=user, provider=provider, per_minute_cost=Decimal("10.00"))
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.post(f"/api/sessions/{session.id}/assign/", {"provider_id": str(provider.id)}, format="json")
    assert response.status_code == 403
