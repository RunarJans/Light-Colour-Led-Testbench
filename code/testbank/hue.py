# hue.py - Philips Hue Bridge aansturen vanaf de ESP32 (lokale REST API v1 over wifi)
# Instellingen (wifi, bridge-IP, API-sleutel, lamp) worden bewaard in hue.json op de ESP32.
import network
import time
import json
import gc

try:
    import requests
except ImportError:
    import urequests as requests

CFG_BESTAND = "hue.json"


class Hue:
    def __init__(self):
        self.cfg = {"ssid": "", "pw": "", "ip": "", "user": "", "lamp": ""}
        try:
            with open(CFG_BESTAND) as f:
                self.cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.wlan = network.WLAN(network.STA_IF)
        self.bridge_naam = None

    def bewaar(self):
        try:
            with open(CFG_BESTAND, "w") as f:
                json.dump(self.cfg, f)
        except OSError:
            pass

    # ---------- wifi ----------
    def wifi_start(self):
        """Start de wifi-verbinding zonder te wachten (status volgt later)."""
        if not self.cfg["ssid"]:
            return False
        self.wlan.active(True)
        if self.wlan.isconnected():
            return True
        try:
            self.wlan.disconnect()
        except OSError:
            pass
        try:
            self.wlan.connect(self.cfg["ssid"], self.cfg["pw"])
        except OSError:
            pass
        return False

    def wifi_wacht(self, timeout_s=15):
        t0 = time.ticks_ms()
        while not self.wlan.isconnected():
            if time.ticks_diff(time.ticks_ms(), t0) > timeout_s * 1000:
                return False
            time.sleep_ms(200)
        return True

    def wifi_ok(self):
        return self.wlan.active() and self.wlan.isconnected()

    def esp_ip(self):
        return self.wlan.ifconfig()[0] if self.wifi_ok() else None

    # ---------- HTTP ----------
    def http(self, methode, pad, data=None, url=None):
        if not self.wifi_ok():
            raise OSError("geen wifi")
        gc.collect()
        if url is None:
            if not self.cfg["ip"]:
                raise OSError("geen bridge-IP ingesteld")
            url = "http://%s%s" % (self.cfg["ip"], pad)
        kw = {"json": data} if data is not None else {}
        try:
            r = requests.request(methode, url, timeout=6, **kw)
        except TypeError:                     # oudere versie zonder timeout-argument
            r = requests.request(methode, url, **kw)
        try:
            return r.json()
        finally:
            r.close()
            gc.collect()

    def api(self, methode, pad, data=None):
        if not self.cfg["user"]:
            raise OSError("nog niet gekoppeld met de bridge")
        res = self.http(methode, "/api/%s%s" % (self.cfg["user"], pad), data)
        if isinstance(res, list) and res and "error" in res[0]:
            raise OSError("bridge: " + res[0]["error"].get("description", "fout"))
        return res

    # ---------- bridge ----------
    def zoek(self):
        """Zoekt bridges via de Philips-discoverydienst (internet nodig)."""
        res = self.http("GET", "", url="https://discovery.meethue.com/")
        return [b.get("internalipaddress") for b in res if b.get("internalipaddress")]

    def check(self):
        """Publieke config van de bridge (werkt zonder koppeling). Geeft naam of None."""
        res = self.http("GET", "/api/config")
        self.bridge_naam = "%s (sw %s)" % (res.get("name", "Hue Bridge"), res.get("swversion", "?"))
        return self.bridge_naam

    def koppel_poging(self):
        """True = gekoppeld, False = linkknop nog niet ingedrukt."""
        res = self.http("POST", "/api", {"devicetype": "testbank#esp32"})
        r = res[0] if isinstance(res, list) and res else {}
        if "success" in r:
            self.cfg["user"] = r["success"]["username"]
            self.bewaar()
            return True
        if r.get("error", {}).get("type") == 101:
            return False
        raise OSError("bridge: " + str(r))

    def lampen(self):
        res = self.api("GET", "/lights")
        lijst = []
        for lid, l in res.items():
            st = l.get("state", {})
            lijst.append({"id": lid, "naam": l.get("name", "?"), "type": l.get("type", "?"),
                          "model": l.get("modelid", "?"), "bereikbaar": st.get("reachable", False),
                          "aan": st.get("on", False)})
        gc.collect()
        return lijst

    def lamp_state(self, lid):
        return self.api("GET", "/lights/%s" % lid).get("state", {})

    def zet(self, lid, state):
        """Stuurt een commando. Geeft (ok, antwoord van de bridge)."""
        res = self.api("PUT", "/lights/%s/state" % lid, state)
        ok = isinstance(res, list) and len(res) > 0 and all("success" in x for x in res)
        return ok, res
