import pytest
from engine.recoder import CassetteRecorder

def test_sanitize_name_valid():
    recorder = CassetteRecorder()
    assert recorder._sanitize_name("finance_tape") == "finance_tape"
    assert recorder._sanitize_name("my-tape-2024") == "my-tape-2024"

def test_sanitize_name_invalid():
    recorder = CassetteRecorder()
    with pytest.raises(ValueError):
        recorder._sanitize_name("../../../etc/passwd")
    with pytest.raises(ValueError):
        recorder._sanitize_name("tape name with spaces")
    with pytest.raises(ValueError):
        recorder._sanitize_name("tape/name")