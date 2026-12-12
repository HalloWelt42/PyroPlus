"""
PyroPlus: Verbindung zum Hardware-Proxy beobachten.

Der Proxy läuft als eigener Dienst neben dem Backend und kann später starten oder
neu starten. Er verliert dabei alles, was das Backend ihm geschickt hat. Diese
Beobachtung fragt ihn regelmäßig nach seiner Gesundheit und meldet den
angemeldeten Teilnehmern jede neue Verbindung, damit sie Verfügbarkeit und
Einstellungen nachziehen. Eine neue Verbindung ist der erste Kontakt, eine
Rückkehr nach einem Ausfall oder eine neue Instanzkennung des Proxys (Neustart
zwischen zwei Abfragen).
"""

import logging
import threading
from typing import Callable, Optional, Protocol

import hw_client

logger = logging.getLogger("hw_verbindung")

PRUEF_INTERVALL = 2.0  # Sekunden zwischen zwei Gesundheitsabfragen


class Teilnehmer(Protocol):
    def verbunden(self, gesundheit: dict) -> None: ...
    def getrennt(self) -> None: ...


class HardwareVerbindung:
    def __init__(self, gesundheit: Callable[[], dict] = lambda: hw_client.health(quiet=True),
                 intervall: float = PRUEF_INTERVALL):
        self._gesundheit = gesundheit
        self._intervall = intervall
        self._teilnehmer: list[Teilnehmer] = []
        self._online: Optional[bool] = None
        self._instanz: Optional[str] = None
        self._stopp = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def anmelden(self, teilnehmer: Teilnehmer) -> None:
        self._teilnehmer.append(teilnehmer)

    def pruefen(self) -> None:
        """Eine Abfrage; meldet Verbindung oder Trennung, wenn sie neu ist."""
        gesundheit = self._gesundheit()
        online = gesundheit.get("status") == "ok"
        instanz = gesundheit.get("instanz")
        if online and (self._online is not True or instanz != self._instanz):
            logger.info(f"Hardware-Proxy verbunden: {gesundheit.get('version', '?')}, Instanz {instanz}")
            for teilnehmer in self._teilnehmer:
                self._melden(lambda: teilnehmer.verbunden(gesundheit))
        elif not online and self._online is not False:
            logger.warning("Hardware-Proxy nicht erreichbar, Hardware wartet auf ihn")
            for teilnehmer in self._teilnehmer:
                self._melden(teilnehmer.getrennt)
        self._online = online
        self._instanz = instanz if online else None

    @staticmethod
    def _melden(aufruf: Callable[[], None]) -> None:
        try:
            aufruf()
        except Exception as fehler:
            logger.error(f"Teilnehmer der Hardware-Verbindung: {fehler}")

    def start(self) -> None:
        self.pruefen()
        self._stopp.clear()
        self._thread = threading.Thread(target=self._schleife, daemon=True, name="hw-verbindung")
        self._thread.start()

    def stop(self) -> None:
        self._stopp.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _schleife(self) -> None:
        while not self._stopp.wait(self._intervall):
            self.pruefen()
