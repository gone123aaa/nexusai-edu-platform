import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from shared.infrastructure.config import Settings


@pytest.fixture
def test_settings() -> Settings:
    """Explicit settings isolated from the developer's local .env file."""
    return Settings(_env_file=None)


@pytest.fixture
def api_client(test_settings: Settings) -> TestClient:
    app = create_app(settings=test_settings)
    return TestClient(app)
