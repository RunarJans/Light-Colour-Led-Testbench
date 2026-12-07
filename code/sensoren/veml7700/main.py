# main.py - VEML7700 lichtsterktemeter met besturing via dashboard.html (USB-serieel)
# Commando's (één per regel): START, STOP, RESET (max/min wissen), AUTO, BEREIK n
# Uitvoer: JSON-regels voor het dashboard. In de Thonny-shell kun je
# START, STOP of RESET typen en op Enter drukken.
from machine import SoftI2C, Pin
import sys
import time
import json
import select
from veml7700 import VEML7700

SENSOR_ADDR = 0x10
PIN_OPTIES = [(21, 22), (22, 21)]   # (sda, scl)

# Meetbereiken van minst gevoelig (fel licht) naar meest gevoelig (donker): (gain, integratietijd ms)
BEREIKEN = [(0.125, 25), (0.125, 50), (0.125, 100), (0.25, 100),
            (1, 100), (2, 100), (2, 200), (2, 400), (2, 800)]
OMHOOG_ONDER = 500       # ruwe waarde lager dan dit -> gevoeliger bereik
OMLAAG_BOVEN = 50000     # ruwe waarde hoger dan dit -> minder gevoelig bereik

instel = {"loopt": False, "auto": True, "bereik": 2}
stats = {"max": None, "min": None, "max_tijd": 0}


# ---------------- communicatie ----------------
def stuur(**data):
    print(json.dumps(data))


def melding(tekst):
    stuur(t="msg", tekst=tekst)


poll = select.poll()
poll.register(sys.stdin, select.POLLIN)
_buffer = ""


def lees_commando():
    global _buffer
    while poll.poll(0):
        ch = sys.stdin.read(1)
        if ch in ("\n", "\r"):
            if _buffer:
                regel, _buffer = _buffer.strip().upper(), ""
                return regel
        else:
            _buffer += ch
    return None


# ---------------- sensor ----------------
def zoek_sensor():
    for sda, scl in PIN_OPTIES:
        i2c = SoftI2C(sda=Pin(sda), scl=Pin(scl), freq=100000)
        time.sleep_ms(20)
        if SENSOR_ADDR in i2c.scan():
            if (sda, scl) != PIN_OPTIES[0]:
                melding("Let op: SDA en SCL zijn omgewisseld aangesloten.")
            return i2c
    return None


def start_sensor():
    while True:
        i2c = zoek_sensor()
        if i2c:
            try:
                g, it = BEREIKEN[instel["bereik"]]
                s = VEML7700(i2c, address=SENSOR_ADDR, gain=g, integration_ms=it)
                melding("VEML7700 gevonden (ID 0x%02X)" % s.chip_id)
                return s
            except OSError as e:
                melding("Fout bij opstarten: %s" % e)
        melding("Sensor niet gevonden - controleer 3V3, GND, SDA (D21), SCL (D22)")
        time.sleep(2)


def zet_bereik(sensor, index):
    index = max(0, min(len(BEREIKEN) - 1, index))
    instel["bereik"] = index
    g, it = BEREIKEN[index]
    sensor.configure(g, it)


def reset_stats():
    stats["max"] = None
    stats["min"] = None
    stats["max_tijd"] = 0


def stuur_status():
    g, it = BEREIKEN[instel["bereik"]]
    stuur(t="status", loopt=instel["loopt"], auto=instel["auto"],
          bereik=instel["bereik"], gain=g, it=it)


# ---------------- hoofdprogramma ----------------
sensor = start_sensor()
melding("Klaar - druk op Start")
stuur_status()
start_ms = time.ticks_ms()

while True:
    cmd = lees_commando()
    if cmd:
        if cmd == "START":
            instel["loopt"] = True
        elif cmd == "STOP":
            instel["loopt"] = False
        elif cmd == "RESET":
            reset_stats()
            melding("Max/min gewist")
        elif cmd == "AUTO":
            instel["auto"] = True
        elif cmd.startswith("BEREIK"):
            try:
                instel["auto"] = False
                zet_bereik(sensor, int(cmd.split()[1]))
            except (ValueError, IndexError):
                melding("Ongeldig bereik (0 - %d)" % (len(BEREIKEN) - 1))
        elif cmd == "STATUS":
            pass
        else:
            melding("Onbekend commando: " + cmd)
        stuur_status()

    if instel["loopt"]:
        try:
            als, white = sensor.read_raw()

            # automatisch bereik: meting met slecht bereik niet gebruiken, eerst bijstellen
            if instel["auto"]:
                nieuw = instel["bereik"]
                if als > OMLAAG_BOVEN and nieuw > 0:
                    nieuw -= 1
                elif als < OMHOOG_ONDER and nieuw < len(BEREIKEN) - 1:
                    nieuw += 1
                if nieuw != instel["bereik"]:
                    zet_bereik(sensor, nieuw)
                    stuur_status()
                    continue

            lux = sensor.lux(als)
            if stats["max"] is None or lux > stats["max"]:
                stats["max"] = lux
                stats["max_tijd"] = time.ticks_diff(time.ticks_ms(), start_ms) // 1000
            if stats["min"] is None or lux < stats["min"]:
                stats["min"] = lux

            stuur(t="data", lux=round(lux, 3), raw=als, white=white,
                  sat=als >= 65000, gain=sensor.gain, it=sensor.it,
                  max=round(stats["max"], 3), min=round(stats["min"], 3))
        except OSError as e:
            melding("Verbinding met sensor verloren (%s)" % e)
            sensor = start_sensor()

        # wachten op de volgende meting (in stukjes, zodat knoppen snel reageren)
        einde = time.ticks_add(time.ticks_ms(), max(sensor.it, 100))
        while time.ticks_diff(einde, time.ticks_ms()) > 0:
            if poll.poll(0):
                break
            time.sleep_ms(10)
    else:
        time.sleep_ms(50)
