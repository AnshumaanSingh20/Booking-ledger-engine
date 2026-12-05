import asyncio
import pytest
from decimal import Decimal
from httpx import ASGITransport, AsyncClient

from app import models


class TestConcurrentBooking:
    """Concurrent booking attempts on the last available seat."""

    @pytest.mark.asyncio
    async def test_only_one_booking_succeeds_for_last_seat(self, async_client, seed_seat):
        seed_seat(seat_number="LAST-1", status="available")

        async def book_attempt(client, index):
            response = await client.post(
                "/book",
                json={
                    "seat_number": "LAST-1",
                    "user_id": f"user-{index}",
                    "amount": "25.00",
                },
                headers={"Idempotency-Key": f"concurrent-{index}"},
            )
            return response.status_code

        tasks = [book_attempt(async_client, i) for i in range(20)]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        success_count = sum(1 for r in results if r == 200)
        conflict_count = sum(1 for r in results if r == 409)

        assert success_count == 1, f"Expected exactly 1 success, got {success_count}"
        assert conflict_count == 19, f"Expected 19 conflicts, got {conflict_count}"

    @pytest.mark.asyncio
    async def test_concurrent_booking_creates_only_one_ledger_pair(
        self, async_client, seed_seat, db_session
    ):
        seed_seat(seat_number="LAST-2", status="available")

        async def book_attempt(client, index):
            return await client.post(
                "/book",
                json={
                    "seat_number": "LAST-2",
                    "user_id": f"user-{index}",
                    "amount": "10.00",
                },
                headers={"Idempotency-Key": f"ledger-{index}"},
            )

        tasks = [book_attempt(async_client, i) for i in range(10)]
        await asyncio.gather(*tasks, return_exceptions=True)

        db_session.expire_all()
        debits = (
            db_session.query(models.LedgerEntry)
            .filter(models.LedgerEntry.type == "debit")
            .count()
        )
        credits = (
            db_session.query(models.LedgerEntry)
            .filter(models.LedgerEntry.type == "credit")
            .count()
        )

        assert debits == 1, f"Expected exactly 1 debit, got {debits}"
        assert credits == 1, f"Expected exactly 1 credit, got {credits}"


class TestIdempotency:
    """Duplicate requests with the same Idempotency-Key."""

    def test_duplicate_idempotency_key_returns_cached_response(
        self, client, seed_seat, db_session
    ):
        seed_seat(seat_number="IDEMP-1", status="available")

        # First request
        response1 = client.post(
            "/book",
            json={
                "seat_number": "IDEMP-1",
                "user_id": "user-alice",
                "amount": "50.00",
            },
            headers={"Idempotency-Key": "idem-key-abc"},
        )
        assert response1.status_code == 200
        first_body = response1.json()
        booking_id = first_body["booking_id"]

        # Second request with same key
        response2 = client.post(
            "/book",
            json={
                "seat_number": "IDEMP-1",
                "user_id": "user-alice",
                "amount": "50.00",
            },
            headers={"Idempotency-Key": "idem-key-abc"},
        )
        assert response2.status_code == 200
        second_body = response2.json()

        # Same booking returned, no duplicate created
        assert second_body["booking_id"] == booking_id
        assert second_body["seat_number"] == "IDEMP-1"

        # Verify only one booking exists in the database
        db_session.expire_all()
        seat = (
            db_session.query(models.Seat)
            .filter(models.Seat.seat_number == "IDEMP-1")
            .first()
        )
        bookings = (
            db_session.query(models.Booking)
            .filter(models.Booking.seat_id == seat.id)
            .all()
        )
        assert len(bookings) == 1, f"Expected 1 booking, got {len(bookings)}"

    def test_different_idempotency_keys_create_separate_bookings(self, client, seed_seat):
        seed_seat(seat_number="IDEMP-2", status="available")

        response1 = client.post(
            "/book",
            json={
                "seat_number": "IDEMP-2",
                "user_id": "user-bob",
                "amount": "40.00",
            },
            headers={"Idempotency-Key": "idem-key-1"},
        )
        assert response1.status_code == 200

        response2 = client.post(
            "/book",
            json={
                "seat_number": "IDEMP-2",
                "user_id": "user-bob",
                "amount": "40.00",
            },
            headers={"Idempotency-Key": "idem-key-2"},
        )
        assert response2.status_code == 409  # seat already booked by first request

    def test_missing_idempotency_key_returns_422(self, client, seed_seat):
        seed_seat(seat_number="IDEMP-3", status="available")

        response = client.post(
            "/book",
            json={
                "seat_number": "IDEMP-3",
                "user_id": "user-charlie",
                "amount": "40.00",
            },
        )
        assert response.status_code == 422


class TestRollback:
    """Invalid seat or insufficient balance triggering clean rollback."""

    def test_invalid_seat_returns_404_and_creates_no_records(self, client, db_session):
        response = client.post(
            "/book",
            json={
                "seat_number": "DOES-NOT-EXIST",
                "user_id": "user-dave",
                "amount": "25.00",
            },
            headers={"Idempotency-Key": "rollback-1"},
        )
        assert response.status_code == 404

        # Verify no booking, ledger entry, or idempotency key was persisted
        assert db_session.query(models.Booking).count() == 0
        assert db_session.query(models.LedgerEntry).count() == 0
        assert db_session.query(models.IdempotencyKey).count() == 0

    def test_already_booked_seat_returns_409_and_creates_no_records(
        self, client, seed_seat, db_session
    ):
        seed_seat(seat_number="ROLLBACK-1", status="booked")

        response = client.post(
            "/book",
            json={
                "seat_number": "ROLLBACK-1",
                "user_id": "user-eve",
                "amount": "25.00",
            },
            headers={"Idempotency-Key": "rollback-2"},
        )
        assert response.status_code == 409

        # Verify nothing was persisted for this failed attempt
        bookings = db_session.query(models.Booking).all()
        ledger_entries = db_session.query(models.LedgerEntry).all()
        idem_keys = db_session.query(models.IdempotencyKey).all()
        assert len(bookings) == 0, f"Expected 0 bookings, got {len(bookings)}"
        assert len(ledger_entries) == 0, f"Expected 0 ledger entries, got {len(ledger_entries)}"
        assert len(idem_keys) == 0, f"Expected 0 idempotency keys, got {len(idem_keys)}"

    def test_booking_creates_balanced_debit_and_credit(self, client, seed_seat, db_session):
        seed_seat(seat_number="BALANCE-1", status="available")

        response = client.post(
            "/book",
            json={
                "seat_number": "BALANCE-1",
                "user_id": "user-frank",
                "amount": "100.00",
            },
            headers={"Idempotency-Key": "balance-key-1"},
        )
        assert response.status_code == 200

        db_session.expire_all()
        debits = (
            db_session.query(models.LedgerEntry)
            .filter(models.LedgerEntry.type == "debit")
            .all()
        )
        credits = (
            db_session.query(models.LedgerEntry)
            .filter(models.LedgerEntry.type == "credit")
            .all()
        )

        assert len(debits) == 1, f"Expected 1 debit, got {len(debits)}"
        assert len(credits) == 1, f"Expected 1 credit, got {len(credits)}"
        assert debits[0].amount == Decimal("100.00")
        assert credits[0].amount == Decimal("100.00")
        assert debits[0].booking_id == credits[0].booking_id


class TestReconcile:
    """Ledger reconciliation checks."""

    def test_reconcile_returns_matched_after_balanced_bookings(
        self, client, seed_seat, db_session
    ):
        seed_seat(seat_number="RECONCILE-1", status="available")
        seed_seat(seat_number="RECONCILE-2", status="available")

        client.post(
            "/book",
            json={"seat_number": "RECONCILE-1", "user_id": "user-grace", "amount": "75.00"},
            headers={"Idempotency-Key": "rec-1"},
        )
        client.post(
            "/book",
            json={"seat_number": "RECONCILE-2", "user_id": "user-heidi", "amount": "25.00"},
            headers={"Idempotency-Key": "rec-2"},
        )

        response = client.get("/admin/reconcile")
        assert response.status_code == 200
        body = response.json()
        assert body["matched"] is True
        assert body["total_debit"] == "100.00"
        assert body["total_credit"] == "100.00"
        assert body["detail"] == "Balanced"
