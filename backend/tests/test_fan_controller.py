"""
Lüfterregelung gegen einen nachgebildeten Hardware-Proxy: startet das Backend vor dem
Proxy, holt die Regelung Verfügbarkeit und Gehäuselüfter nach, sobald er antwortet.
"""

import pytest

import hw_client
from fan.controller import FanController


class FakeProxy:
    """Gibt Antworten wie hw_client zurück, solange er läuft; sonst die Fehlerwerte."""

    def __init__(self, running: bool):
        self.running = running
        self.gpio_on = False

    def fan_get_status(self) -> dict:
        if not self.running:
            return {"available": False}
        return {"available": True, "pwm": 0, "duty": 0.0, "rpm": 4000, "gpio_on": self.gpio_on}

    def case_fan_get(self) -> dict:
        if not self.running:
            return {"available": False, "on": False}
        return {"available": True, "on": self.gpio_on}

    def case_fan_set(self, on: bool) -> dict:
        if not self.running:
            return {"ok": False}
        self.gpio_on = on
        return {"ok": True, "on": on}


@pytest.fixture
def proxy(monkeypatch) -> FakeProxy:
    fake = FakeProxy(running=False)
    monkeypatch.setattr(hw_client, "fan_get_status", fake.fan_get_status)
    monkeypatch.setattr(hw_client, "fan_available", lambda: fake.fan_get_status()["available"])
    monkeypatch.setattr(hw_client, "case_fan_get", fake.case_fan_get)
    monkeypatch.setattr(hw_client, "case_fan_set", fake.case_fan_set)
    return fake


def _runde(regler: FanController, proxy: FakeProxy, temp: float):
    """Eine Runde der Regelschleife ohne PWM und Schlaf."""
    regler.current_temp = temp
    status = hw_client.fan_get_status()
    regler._update_available(bool(status.get("available", False)))
    regler._regulate_case_fan()


def test_proxy_startet_spaeter_gehaeuseluefter_wird_nachgeholt(proxy):
    regler = FanController()
    regler.threshold_on, regler.threshold_off = 38.0, 33.0
    assert regler.available is False

    _runde(regler, proxy, 46.0)
    assert regler.case_wanted is True
    assert proxy.gpio_on is False  # Proxy noch aus, nichts geschaltet

    proxy.running = True
    _runde(regler, proxy, 46.0)
    assert regler.available is True
    assert proxy.gpio_on is True
    assert regler.case_on is True


def test_pin_von_aussen_zurueckgesetzt_wird_wieder_angeglichen(proxy):
    proxy.running = True
    regler = FanController()
    regler.threshold_on, regler.threshold_off = 38.0, 33.0
    _runde(regler, proxy, 50.0)
    assert proxy.gpio_on is True

    proxy.gpio_on = False  # etwa Neustart des Proxys, Pin startet aus
    _runde(regler, proxy, 50.0)
    assert proxy.gpio_on is True


def test_hysterese_haelt_zwischen_den_schwellen(proxy):
    proxy.running = True
    regler = FanController()
    regler.threshold_on, regler.threshold_off = 38.0, 33.0
    _runde(regler, proxy, 40.0)
    _runde(regler, proxy, 35.0)
    assert proxy.gpio_on is True
    _runde(regler, proxy, 32.0)
    assert proxy.gpio_on is False
    _runde(regler, proxy, 35.0)
    assert proxy.gpio_on is False
