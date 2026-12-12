"""
Verbindung zum Hardware-Proxy: Teilnehmer erfahren jede neue Verbindung genau einmal,
auch einen Neustart des Proxys zwischen zwei Abfragen (neue Instanzkennung).
"""

from hw_verbindung import HardwareVerbindung


class Mitschrift:
    def __init__(self):
        self.ereignisse: list[str] = []

    def verbunden(self, gesundheit: dict) -> None:
        self.ereignisse.append(f"verbunden {gesundheit['instanz']}")

    def getrennt(self) -> None:
        self.ereignisse.append("getrennt")


OFFLINE = {"status": "offline", "fan": False, "oled": False, "leds": False}


def _online(instanz: str) -> dict:
    return {"status": "ok", "instanz": instanz, "oled": True, "leds": True}


def _ablauf(antworten: list[dict]) -> list[str]:
    folge = iter(antworten)
    verbindung = HardwareVerbindung(gesundheit=lambda: next(folge))
    mitschrift = Mitschrift()
    verbindung.anmelden(mitschrift)
    for _ in antworten:
        verbindung.pruefen()
    return mitschrift.ereignisse


def test_proxy_startet_nach_dem_backend():
    assert _ablauf([OFFLINE, OFFLINE, _online("a"), _online("a")]) == ["getrennt", "verbunden a"]


def test_neustart_zwischen_zwei_abfragen_wird_erkannt():
    assert _ablauf([_online("a"), _online("a"), _online("b")]) == ["verbunden a", "verbunden b"]


def test_ausfall_und_rueckkehr():
    assert _ablauf([_online("a"), OFFLINE, OFFLINE, _online("a")]) == [
        "verbunden a", "getrennt", "verbunden a"]


def test_fehler_eines_teilnehmers_haelt_die_anderen_nicht_auf():
    class Kaputt:
        def verbunden(self, gesundheit: dict) -> None:
            raise RuntimeError("kaputt")

        def getrennt(self) -> None:
            raise RuntimeError("kaputt")

    verbindung = HardwareVerbindung(gesundheit=lambda: _online("a"))
    mitschrift = Mitschrift()
    verbindung.anmelden(Kaputt())
    verbindung.anmelden(mitschrift)
    verbindung.pruefen()
    assert mitschrift.ereignisse == ["verbunden a"]
