from pathlib import Path

import pytest
from conftest import FAKE_IP

from ec20_voice_steer.settings import SettingsError, load_settings


def test_defaults_have_no_camera_address() -> None:
    settings = load_settings()
    assert settings.ip is None
    assert settings.port is None
    assert (settings.timeout_s, settings.completion_s) == (1.0, 10.0)


def test_rest_defaults_to_plain_http_with_the_certificate_check_on() -> None:
    settings = load_settings()
    assert settings.rest_https is False
    assert settings.rest_verify_tls is True


def test_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EC20_STEER_IP", FAKE_IP)
    monkeypatch.setenv("EC20_STEER_TIMEOUT_S", "2.5")
    settings = load_settings()
    assert settings.ip == FAKE_IP
    assert settings.timeout_s == 2.5


def test_reads_dotenv_in_working_directory(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(f"EC20_STEER_IP={FAKE_IP}\n")
    assert load_settings().ip == FAKE_IP


def test_a_copy_of_the_example_file_loads_with_the_defaults(tmp_path: Path) -> None:
    example = (Path(__file__).parent.parent / ".env.example").read_text()
    (tmp_path / ".env").write_text(example.replace("EC20_STEER_IP=\n", f"EC20_STEER_IP={FAKE_IP}\n"))
    settings = load_settings()
    assert settings.ip == FAKE_IP
    assert settings.port is None and settings.source_port is None
    assert (settings.timeout_s, settings.completion_s) == (1.0, 10.0)


def test_an_empty_address_in_the_environment_blanks_the_one_in_dotenv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text(f"EC20_STEER_IP={FAKE_IP}\n")
    monkeypatch.setenv("EC20_STEER_IP", "")
    assert not load_settings().ip


def test_bad_port_names_the_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EC20_STEER_PORT", "70000")
    with pytest.raises(SettingsError) as info:
        load_settings()
    assert info.value.variables == ["EC20_STEER_PORT"]
    assert "70000" not in str(info.value)
