import asyncio
import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from app.database import SessionLocal, Base, engine, get_db
from app.main import app
from app import models


@pytest.fixture(scope="session", autouse=True)
def create_tables():
    """Create all tables once before tests, drop after all tests complete."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session():
    """A standalone session for seeding and verification, cleaned up after each test."""
    session = SessionLocal()
    yield session
    # Clean up all rows from every table in reverse dependency order
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(table.delete())
    session.commit()
    session.close()


@pytest.fixture(scope="function")
def client(db_session):
    """FastAPI TestClient with a fresh session per request."""

    def override_get_db():
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def async_client():
    """Async HTTPX client with a fresh session per request (for concurrency tests)."""

    def override_get_db():
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    yield AsyncClient(transport=transport, base_url="http://testserver")
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def seed_seat(db_session):
    """Return a callable that seeds/upserts a seat and returns it."""

    def _seed(seat_number, status="available"):
        seat = (
            db_session.query(models.Seat)
            .filter(models.Seat.seat_number == seat_number)
            .first()
        )
        if seat:
            seat.status = status
        else:
            seat = models.Seat(seat_number=seat_number, status=status)
            db_session.add(seat)
        db_session.commit()
        db_session.refresh(seat)
        return seat

    return _seed
