import pytest
from src.service import rate_limiter, encrypt_data

def test_rate_limiter_stub():
    with pytest.raises(NotImplementedError):
        rate_limiter("client-1")

def test_encrypt_stub():
    assert encrypt_data("tenant-a", b"data") is None
