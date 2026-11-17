from app.config import Settings


def test_settings_defaults():
    config = Settings()
    assert config.APP_NAME == "PartsPilot"
    assert config.API_PREFIX == "/api/v1"
    assert config.PORT == 8000
    assert "http://localhost:5173" in config.cors_origin_list
    assert config.DOCKER_TIMEOUT_SECONDS == 120
    assert config.SANDBOX_MAX_MEMORY == "2g"


def test_custom_cors_origins():
    config = Settings(CORS_ORIGINS="https://frontend.com, https://app.partspilot.io")
    assert config.cors_origin_list == ["https://frontend.com", "https://app.partspilot.io"]
