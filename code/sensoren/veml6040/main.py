# main.py - VEML6040 kleur-/lichtsensor met besturing via dashboard.html (USB-serieel)
# Commando's (één per regel): START, STOP, KAL, IT 40/80/160/320/640/1280
# Uitvoer: JSON-regels die het dashboard leest. In de Thonny-shell kun je
# START, STOP of KAL typen en op Enter drukken.
from machine import SoftI2C, Pin
import sys
import time
import json
import select
from veml6040 import VEML6040

SENSOR_ADDR = 0x10
KAL_BESTAND = "veml_wit.json"
PIN_OPTIES = [(21, 22), (22, 21)]   # (sda, scl)

instel = {"it": 160, "loopt": False}


# ---------------- communicatie ----------------
def stuur(**data):
    print(json.dumps(data))


def melding(tekst):
    stuur(t="msg", tekst=tekst)


poll = select.poll()
poll.register(sys.stdin, select.POLLIN)
_buffer = ""


def lees_commando():
    """Niet-blokkerend: geeft een volledige commandoregel terug of None."""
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
                s = VEML6040(i2c, address=SENSOR_ADDR, integration_ms=instel["it"])
                melding("VEML6040 gevonden op adres 0x10")
                return s
            except OSError as e:
                melding("Fout bij opstarten: %s" % e)
        melding("Sensor niet gevonden - controleer 3V3, GND, SDA (D21), SCL (D22)")
        time.sleep(2)


def gemiddelde(sensor, n=5):
    tot = [0, 0, 0, 0]
    for _ in range(n):
        time.sleep_ms(sensor.it + 10)
        raw = sensor.read_raw()
        for i in range(4):
            tot[i] += raw[i]
    return [t / n for t in tot]


# ---------------- kalibratie ----------------
def laad_kalibratie():
    try:
        with open(KAL_BESTAND) as f:
            wit = json.load(f)
        if wit.get("it") == instel["it"]:
            return wit
    except (OSError, ValueError):
        pass
    return None


def witkalibratie(sensor):
    melding("Kalibratie: richt de sensor op een WIT oppervlak / wit scherm")
    for i in range(5, 0, -1):
        stuur(t="kal", aftellen=i)
        time.sleep(1)
    r, g, b, w = gemiddelde(sensor, 5)
    if sensor.saturated((r, g, b, w)):
        melding("Verzadigd tijdens kalibratie - kies een kortere integratietijd")
        return None
    if min(r, g, b) < 20:
        melding("Te weinig licht tijdens kalibratie - kies een langere integratietijd")
        return None
    wit = {"r": r, "g": g, "b": b, "it": instel["it"]}
    try:
        with open(KAL_BESTAND, "w") as f:
            json.dump(wit, f)
    except OSError:
        pass
    melding("Kalibratie opgeslagen")
    return wit


# ---------------- kleurberekening ----------------
def srgb(x):
    """Lineair licht (0..1) -> sRGB-waarde (0..255)."""
    x = max(0.0, min(1.0, x))
    if x <= 0.0031308:
        y = 12.92 * x
    else:
        y = 1.055 * (x ** (1 / 2.4)) - 0.055
    return int(round(y * 255))


def naar_rgb(r, g, b, wit):
    if wit:
        return [srgb(r / wit["r"]), srgb(g / wit["g"]), srgb(b / wit["b"])]
    m = max(r, g, b)
    if not m:
        return [0, 0, 0]
    return [int(x / m * 255) for x in (r, g, b)]


def kleurnaam(R, G, B):
    mx, mn = max(R, G, B), min(R, G, B)
    v = mx / 255
    s = 0 if mx == 0 else (mx - mn) / mx
    if v < 0.12:
        return "zwart"
    if s < 0.18:
        if v > 0.85:
            return "wit"
        return "lichtgrijs" if v > 0.5 else "grijs"
    d = mx - mn
    if mx == R:
        h = 60 * (((G - B) / d) % 6)
    elif mx == G:
        h = 60 * ((B - R) / d + 2)
    else:
        h = 60 * ((R - G) / d + 4)
    if h < 15 or h >= 345:
        naam = "rood"
    elif h < 40:
        naam = "oranje" if v > 0.5 else "bruin"
    elif h < 70:
        naam = "geel"
    elif h < 160:
        naam = "groen"
    elif h < 200:
        naam = "cyaan"
    elif h < 255:
        naam = "blauw"
    elif h < 290:
        naam = "paars"
    else:
        naam = "roze/magenta"
    if v < 0.4 and naam != "bruin":
        naam = "donker" + naam
    elif v > 0.85 and s < 0.5:
        naam = "licht" + naam
    return naam


def stuur_status(wit):
    stuur(t="status", loopt=instel["loopt"], it=instel["it"],
          gekalibreerd=wit is not None)


# ---------------- hoofdprogramma ----------------
sensor = start_sensor()
wit = laad_kalibratie()
melding("Klaar - druk op Start")
stuur_status(wit)

while True:
    cmd = lees_commando()
    if cmd:
        if cmd == "START":
            instel["loopt"] = True
        elif cmd == "STOP":
            instel["loopt"] = False
        elif cmd == "KAL":
            wit = witkalibratie(sensor) or wit
        elif cmd.startswith("IT"):
            try:
                ms = int(cmd.split()[1])
                sensor.set_integration(ms)
                instel["it"] = ms
                wit = laad_kalibratie()
                if wit is None:
                    melding("Nieuwe integratietijd: kalibreer opnieuw")
            except (ValueError, IndexError):
                melding("Ongeldige integratietijd (40, 80, 160, 320, 640 of 1280)")
        elif cmd == "STATUS":
            pass
        else:
            melding("Onbekend commando: " + cmd)
        stuur_status(wit)

    if instel["loopt"]:
        try:
            r, g, b, w = sensor.read_raw()
            R, G, B = naar_rgb(r, g, b, wit)
            cct = sensor.cct(r, g, b)
            stuur(t="data", raw=[w, r, g, b], rgb=[R, G, B],
                  hex="#%02X%02X%02X" % (R, G, B), naam=kleurnaam(R, G, B),
                  sat=sensor.saturated((r, g, b, w)),
                  lux=round(sensor.lux(g), 1),
                  cct=int(cct) if cct else None)
        except OSError as e:
            melding("Verbinding met sensor verloren (%s)" % e)
            sensor = start_sensor()
        # wachten tot de volgende meting klaar is (in stukjes, zodat knoppen snel reageren)
        einde = time.ticks_add(time.ticks_ms(), max(sensor.it, 100))
        while time.ticks_diff(einde, time.ticks_ms()) > 0:
            if poll.poll(0):
                break
            time.sleep_ms(10)
    else:
        time.sleep_ms(50)
