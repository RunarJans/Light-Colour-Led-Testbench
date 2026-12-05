# main.py - Testbank: TCS3472 kleur + VEML7700/BH1750 lichtsterkte + AS7341 spectrum
#           + RGB-led + servo
# Besturing via dashboard.html (USB-serieel). Elke sensor is optioneel: ontbreekt er
# een, dan werkt de rest gewoon verder en wordt hij om de 3 s opnieuw gezocht.
# Lichtsterkte (VEML7700): LUX 1 / LUX 0 (meten aan/uit), LUXRESET (max/min wissen),
#   LUXAUTO (automatisch bereik), LUXBEREIK n (vast bereik 0..8). De BH1750 meet mee
#   zodra LUX 1 aan staat.
# Spectrum (AS7341): AS 1 / AS 0 (meten aan/uit), ASAUTO (automatische gain),
#   ASGAIN n (vaste gain 0..10 = 0,5x..512x), ASLED mA (0 = uit, 4..258), ASFLICKER
# Hue (via wifi naar de Hue Bridge): HUECFG {"ssid":..,"pw":..,"ip":..}, HUEZOEK, HUEKOPPEL,
#   HUELAMPEN, HUELAMP id, HUEAAN, HUEUIT, HUETEST {"lamp":..,"wacht":ms,"stap":%}, HUESTOP
# Commando's (één per regel): START, STOP, KAL, LED 1, LED 0, GAIN 1/4/16/60,
#   RGB 1 (test-RGB-led: eerst 3 s wit = witkalibratie, dan elke 5 s rood/groen/blauw),
#   RGB 0 (test stoppen), RGBH 0..100 (helderheid),
#   RGBC r g b (led toont vaste kleur 0..255, kommagetallen mogen, bv. RGBC 255 97.5 0)
#   SERVO hoek (0..180), SERVOUIT (servo ontspannen), SERVOUS min max (pulsbreedte in us bij 0 en 180 graden)
# Uitvoer: JSON-regels die het dashboard leest. Werkt ook in de Thonny-shell:
# typ daar START en druk op Enter.
from machine import SoftI2C, Pin, PWM
import sys
import time
import json
import select
from tcs34725 import TCS34725
from veml7700 import VEML7700
from as7341 import AS7341, GAINS as AS_GAINS, BANDEN as AS_BANDEN
from bh1750 import BH1750
from hue import Hue

SENSOR_ADDR = 0x29              # TCS3472
LUX_ADDR = 0x10                 # VEML7700 (let op: VEML6040 heeft hetzelfde adres)
AS_ADDR = 0x39                  # AS7341
BH_ADDRS = (0x23, 0x5C)         # BH1750 (ADDR-pin laag of hoog)
ZOEK_INTERVAL_MS = 3000
LED_PIN = 4
INTEGRATIE_MS = 154
PIN_OPTIES = [(21, 22), (22, 21)]   # (sda, scl)

# Test-RGB-led: elke poot via een weerstand van ~220 ohm naar de GPIO
RGB_PINS = (25, 26, 27)          # (rood, groen, blauw)
RGB_ANODE = True                 # module met pinnen V-R-B-G: V = gemeenschappelijke anode (3V3)
RGB_INTERVAL_MS = 5000
RGB_KAL_S = 3                    # duur van de witkalibratie met de RGB-led
RGB_KLEUREN = [("rood", (255, 0, 0)), ("groen", (0, 255, 0)), ("blauw", (0, 0, 255))]

instel = {"gain": 4, "led": True, "loopt": False, "rgb": False, "helder": 100}


# ---------------- communicatie ----------------
def stuur(**data):
    print(json.dumps(data))


def melding(tekst):
    stuur(t="msg", tekst=tekst)


poll = select.poll()
poll.register(sys.stdin, select.POLLIN)
_buffer = ""
uitgesteld = []                 # commando's ontvangen tijdens een lopende test
laatste_ruw = ""                # laatste commando met hoofd-/kleine letters (voor wachtwoorden e.d.)


def json_arg():
    """JSON-deel van het laatste commando, bv. HUECFG {"ssid": "..."}."""
    i = laatste_ruw.find("{")
    return json.loads(laatste_ruw[i:]) if i >= 0 else {}


def lees_commando():
    """Niet-blokkerend: geeft een volledige commandoregel terug of None."""
    global _buffer, laatste_ruw
    if uitgesteld:                  # commando's die tijdens een Hue-test binnenkwamen
        laatste_ruw = uitgesteld.pop(0)
        return laatste_ruw.upper()
    while poll.poll(0):
        ch = sys.stdin.read(1)
        if ch in ("\n", "\r"):
            if _buffer:
                laatste_ruw, _buffer = _buffer.strip(), ""
                return laatste_ruw.upper()
        else:
            _buffer += ch
    return None


# ---------------- sensoren ----------------
i2c = None
sensor = None                   # TCS3472 (kleur)
lux_s = None                    # VEML7700 (lichtsterkte)
as_s = None                     # AS7341 (spectrum)
bh_s = None                     # BH1750 (lichtsterkte)
volgende_zoek = 0


def zoek_bus():
    """Zoekt de I2C-bus (ook met omgewisselde SDA/SCL) waarop een bekende sensor zit."""
    for sda, scl in PIN_OPTIES:
        bus = SoftI2C(sda=Pin(sda), scl=Pin(scl), freq=100000)
        time.sleep_ms(20)
        gevonden = bus.scan()
        if any(a in gevonden for a in (SENSOR_ADDR, LUX_ADDR, AS_ADDR) + BH_ADDRS):
            if (sda, scl) != PIN_OPTIES[0]:
                melding("Let op: SDA en SCL zijn omgewisseld aangesloten.")
            return bus
    return None


def sensoren_zoeken(eerste=False):
    """Zoekt ontbrekende sensoren. Geeft True als er iets veranderd is."""
    global i2c, sensor, lux_s, as_s, bh_s
    veranderd = False
    if i2c is None or (sensor is None and lux_s is None and as_s is None and bh_s is None):
        i2c = zoek_bus()
    if i2c is None:
        if eerste:
            melding("Geen sensoren gevonden - controleer 3V3, GND, SDA (D21), SCL (D22). Servo en RGB-led werken wel.")
        return False
    if sensor is None:
        try:
            sensor = TCS34725(i2c, address=SENSOR_ADDR,
                              integration_ms=INTEGRATIE_MS, gain=instel["gain"])
            melding("TCS3472 (kleur) gevonden, chip ID 0x%02X" % sensor.chip_id)
            veranderd = True
        except OSError:
            sensor = None
            if eerste:
                melding("TCS3472 (kleur) niet gevonden op 0x29")
    if lux_s is None:
        try:
            g, it = LUX_BEREIKEN[lux_instel["bereik"]]
            lux_s = VEML7700(i2c, address=LUX_ADDR, gain=g, integration_ms=it)
            lux_wacht_na_instellen()
            melding("VEML7700 (lichtsterkte) gevonden, ID 0x%02X" % lux_s.chip_id)
            veranderd = True
        except OSError:
            lux_s = None
            if eerste:
                melding("VEML7700 (lichtsterkte) niet gevonden op 0x10")
    if as_s is None:
        try:
            as_s = AS7341(i2c, address=AS_ADDR, gain_index=as_instel["gain"])
            melding("AS7341 (spectrum) gevonden, ID 0x%02X" % as_s.chip_id)
            veranderd = True
        except OSError:
            as_s = None
            if eerste:
                melding("AS7341 (spectrum) niet gevonden op 0x39")
    if bh_s is None:
        for adr in BH_ADDRS:
            try:
                bh_s = BH1750(i2c, address=adr)
                melding("BH1750 (lichtsterkte) gevonden op 0x%02X" % adr)
                veranderd = True
                break
            except OSError:
                bh_s = None
        if bh_s is None and eerste:
            melding("BH1750 (lichtsterkte) niet gevonden op 0x23 / 0x5C")
    return veranderd


def geen_kleursensor():
    melding("Geen kleursensor (TCS3472) aangesloten")


def gemiddelde(sensor, n=5):
    tot = [0, 0, 0, 0]
    for _ in range(n):
        raw = sensor.read_raw()
        for i in range(4):
            tot[i] += raw[i]
    return [t / n for t in tot]


# ---------------- kalibratie ----------------
def kal_bestand():
    # Aparte kalibratie voor LED aan (papier) en LED uit (scherm/lichtbron)
    return "wit_led1.json" if instel["led"] else "wit_led0.json"


def laad_kalibratie():
    try:
        with open(kal_bestand()) as f:
            wit = json.load(f)
        if wit.get("gain") == instel["gain"] and wit.get("ms") == INTEGRATIE_MS:
            return wit
    except (OSError, ValueError):
        pass
    return None


def witkalibratie(sensor):
    if instel["led"]:
        melding("Kalibratie (LED aan): leg de sensor op WIT PAPIER")
    else:
        melding("Kalibratie (LED uit): houd de sensor tegen een WIT scherm/lichtbron")
    for i in range(5, 0, -1):
        stuur(t="kal", aftellen=i)
        time.sleep(1)
    c, r, g, b = gemiddelde(sensor, 10)
    if sensor.saturated(c):
        melding("Verzadigd tijdens kalibratie - kies een lagere gain")
        return None
    if min(r, g, b) < 20:
        melding("Te weinig licht tijdens kalibratie")
        return None
    wit = {"r": r, "g": g, "b": b, "gain": instel["gain"], "ms": INTEGRATIE_MS}
    try:
        with open(kal_bestand(), "w") as f:
            json.dump(wit, f)
    except OSError:
        pass
    melding("Kalibratie opgeslagen")
    return wit


# ---------------- kleurberekening ----------------
def srgb(x):
    """Lineair licht (0..1) -> sRGB-waarde (0..255), zoals HEX-codes werken."""
    x = max(0.0, min(1.0, x))
    if x <= 0.0031308:
        y = 12.92 * x
    else:
        y = 1.055 * (x ** (1 / 2.4)) - 0.055
    return int(round(y * 255))


def naar_rgb(raw, wit):
    c, r, g, b = raw
    if wit:
        return [srgb(r / wit["r"]), srgb(g / wit["g"]), srgb(b / wit["b"])]
    if not c:
        return [0, 0, 0]
    return [max(0, min(255, int(x / c * 255))) for x in (r, g, b)]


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
    stuur(t="status", loopt=instel["loopt"], led=instel["led"],
          gain=instel["gain"], gekalibreerd=wit is not None,
          rgb=instel["rgb"], helder=instel["helder"],
          servo=servo_hoek, servo_min=servo_instel["min"], servo_max=servo_instel["max"],
          tcs=sensor is not None, veml=lux_s is not None,
          lux_aan=lux_instel["aan"], lux_auto=lux_instel["auto"], lux_bereik=lux_instel["bereik"],
          as7341=as_s is not None, bh=bh_s is not None,
          as_aan=as_instel["aan"], as_auto=as_instel["auto"], as_gain=as_instel["gain"],
          as_led=as_instel["led"])


# ---------------- test-RGB-led ----------------
rgb_pwm = [None, None, None]     # PWM-object per kanaal, of None als de pin digitaal staat
PWM_MARGE = 64                   # duty dichter dan dit bij 0% of 100% -> gewone digitale pin
rgb_index = 0
rgb_tijd = 0
rgb_doel = None          # (r, g, b) 0..255 die de led nu toont, of None als hij uit is


def lineair(v):
    """sRGB-waarde 0..255 -> lineair licht 0..1 (omgekeerde van srgb())."""
    x = v / 255
    return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4


def zet_rgb(kleur):
    """kleur = (r, g, b) 0..255. PWM is lineair licht, dus eerst gamma terugrekenen
    zodat de sensor (die weer srgb() toepast) dezelfde waarden kan teruggeven."""
    global rgb_doel
    rgb_doel = tuple(kleur) if any(kleur) else None
    for i, v in enumerate(kleur):
        zet_kanaal(i, int(lineair(v) * instel["helder"] * 655.35))


def zet_kanaal(i, d):
    """d = hoeveelheid licht 0..65535. Bij (bijna) 0% of 100% wordt de pin digitaal
    gezet: de ESP32-PWM loopt bij duty_u16 dicht bij 65535 over naar 0, waardoor
    een led met gemeenschappelijke anode dan vol aan zou gaan i.p.v. uit."""
    pin = RGB_PINS[i]
    if d < PWM_MARGE or d > 65535 - PWM_MARGE:
        aan = d > 32767
        if rgb_pwm[i]:
            rgb_pwm[i].deinit()
            rgb_pwm[i] = None
        Pin(pin, Pin.OUT).value(1 if aan != RGB_ANODE else 0)
    else:
        duty = 65535 - d if RGB_ANODE else d
        if rgb_pwm[i] is None:
            rgb_pwm[i] = PWM(Pin(pin), freq=1000)
        rgb_pwm[i].duty_u16(duty)


def rgb_toon(index):
    """Zet kleur nummer index aan en meld het aan het dashboard."""
    global rgb_index, rgb_tijd
    rgb_index = index % len(RGB_KLEUREN)
    rgb_tijd = time.ticks_ms()
    naam, kleur = RGB_KLEUREN[rgb_index]
    zet_rgb(kleur)
    stuur(t="rgb", kleur=naam, hex="#%02X%02X%02X" % kleur, duur=RGB_INTERVAL_MS)


def hexcode(kleur):
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in kleur)


def rgb_hand(kleur):
    """Vaste kleur tonen (stopt de kleurcyclus)."""
    instel["rgb"] = False
    zet_rgb(kleur)
    stuur(t="rgb", kleur="hand", hex=hexcode(kleur), duur=0)


def rgb_uit():
    zet_rgb((0, 0, 0))
    stuur(t="rgb", kleur=None, hex="#000000", duur=0)


def rgb_kalibratie(sensor):
    """Witkalibratie met de RGB-led zelf (alle kleuren aan). Geeft wit-dict of None."""
    melding("RGB-test: %d s witkalibratie met de RGB-led - sensor niet bewegen" % RGB_KAL_S)
    zet_rgb((255, 255, 255))
    stuur(t="rgb", kleur="wit", hex="#FFFFFF", duur=RGB_KAL_S * 1000)
    tot, n, sat = [0, 0, 0, 0], 0, False
    for i in range(RGB_KAL_S, 0, -1):
        stuur(t="kal", aftellen=i, tekst="Witkalibratie RGB-led")
        eind = time.ticks_add(time.ticks_ms(), 1000)
        if i == RGB_KAL_S:
            time.sleep_ms(300)          # led en sensor laten stabiliseren
        while time.ticks_diff(eind, time.ticks_ms()) > 0:
            raw = sensor.read_raw()
            sat = sat or sensor.saturated(raw[0])
            for k in range(4):
                tot[k] += raw[k]
            n += 1
    if sat:
        melding("Verzadigd tijdens RGB-kalibratie - verlaag de helderheid of de gain")
        return None
    c, r, g, b = [t / max(n, 1) for t in tot]
    if min(r, g, b) < 20:
        melding("Te weinig licht van de RGB-led - houd de sensor dichterbij of verhoog de gain")
        return None
    melding("RGB-witkalibratie klaar - kleurcyclus start")
    return {"r": r, "g": g, "b": b, "gain": instel["gain"], "ms": INTEGRATIE_MS}


def rgb_actief():
    return RGB_KLEUREN[rgb_index][0] if instel["rgb"] else None


# ---------------- servo (HXT900) ----------------
# Signaal (geel/oranje) -> GPIO 13, plus (rood) -> 5V/VIN, min (bruin) -> GND
SERVO_PIN = 13
SERVO_FREQ = 50                  # 50 Hz = elke 20 ms een puls
SERVO_BESTAND = "servo.json"
servo_instel = {"min": 600, "max": 2400}   # pulsbreedte (us) bij 0 en 180 graden
try:
    with open(SERVO_BESTAND) as f:
        servo_instel.update(json.load(f))
except (OSError, ValueError):
    pass
servo_pwm = None
servo_hoek = None                # None = servo uit (geen pulsen, ontspannen)


def servo_zet(hoek):
    global servo_pwm, servo_hoek
    hoek = max(0.0, min(180.0, hoek))
    us = servo_instel["min"] + (servo_instel["max"] - servo_instel["min"]) * hoek / 180
    duty = int(us * 65535 / 20000)
    if servo_pwm is None:
        try:
            servo_pwm = PWM(Pin(SERVO_PIN), freq=SERVO_FREQ, duty_u16=duty)
        except TypeError:        # oudere MicroPython zonder duty_u16-argument
            servo_pwm = PWM(Pin(SERVO_PIN), freq=SERVO_FREQ)
            servo_pwm.duty_u16(duty)
    else:
        servo_pwm.duty_u16(duty)
    servo_hoek = hoek


def servo_uit():
    global servo_pwm, servo_hoek
    if servo_pwm:
        servo_pwm.deinit()
        servo_pwm = None
    Pin(SERVO_PIN, Pin.OUT).value(0)
    servo_hoek = None


def servo_bereik(mn, mx):
    if not (400 <= mn < mx <= 2600):
        raise ValueError("bereik moet tussen 400 en 2600 us liggen, min kleiner dan max")
    servo_instel["min"], servo_instel["max"] = mn, mx
    try:
        with open(SERVO_BESTAND, "w") as f:
            json.dump(servo_instel, f)
    except OSError:
        pass
    if servo_hoek is not None:
        servo_zet(servo_hoek)    # huidige hoek opnieuw zetten met het nieuwe bereik


# ---------------- lichtsterkte (VEML7700) ----------------
# Meetbereiken van minst gevoelig (fel licht) naar meest gevoelig (donker): (gain, ms)
LUX_BEREIKEN = [(0.125, 25), (0.125, 50), (0.125, 100), (0.25, 100),
                (1, 100), (2, 100), (2, 200), (2, 400), (2, 800)]
LUX_OMHOOG_ONDER = 500          # ruwe waarde lager -> gevoeliger bereik
LUX_OMLAAG_BOVEN = 50000        # ruwe waarde hoger -> minder gevoelig bereik
lux_instel = {"aan": False, "auto": True, "bereik": 2}
lux_stats = {"max": None, "min": None}
lux_volgende = 0                # tijdstip (ms) van de volgende lux-meting


def lux_wacht_na_instellen():
    """Na een nieuwe instelling 2x de integratietijd wachten (eerste meting is ongeldig)."""
    global lux_volgende
    lux_volgende = time.ticks_add(time.ticks_ms(), 2 * lux_s.it + 40)


def lux_zet_bereik(index):
    index = max(0, min(len(LUX_BEREIKEN) - 1, index))
    lux_instel["bereik"] = index
    if lux_s:
        g, it = LUX_BEREIKEN[index]
        lux_s.configure(g, it, wacht=False)
        lux_wacht_na_instellen()


def lux_meting():
    """Doet een lux-meting als het tijd is. Geeft True als het bereik veranderde."""
    global lux_volgende
    if time.ticks_diff(time.ticks_ms(), lux_volgende) < 0:
        return False
    als, white = lux_s.read_raw()
    lux_volgende = time.ticks_add(time.ticks_ms(), lux_s.it + 5)
    if lux_instel["auto"]:
        nieuw = lux_instel["bereik"]
        if als > LUX_OMLAAG_BOVEN and nieuw > 0:
            nieuw -= 1
        elif als < LUX_OMHOOG_ONDER and nieuw < len(LUX_BEREIKEN) - 1:
            nieuw += 1
        if nieuw != lux_instel["bereik"]:
            lux_zet_bereik(nieuw)
            return True
    lux = lux_s.lux(als)
    if lux_stats["max"] is None or lux > lux_stats["max"]:
        lux_stats["max"] = lux
    if lux_stats["min"] is None or lux < lux_stats["min"]:
        lux_stats["min"] = lux
    stuur(t="lux", lux=round(lux, 3), raw=als, white=white, sat=als >= 65000,
          gain=lux_s.gain, it=lux_s.it,
          max=round(lux_stats["max"], 3), min=round(lux_stats["min"], 3))
    return False


# ---------------- lichtsterkte (BH1750) ----------------
bh_stats = {"max": None, "min": None}
bh_volgende = 0


def bh_meting():
    global bh_volgende
    if time.ticks_diff(time.ticks_ms(), bh_volgende) < 0:
        return
    bh_volgende = time.ticks_add(time.ticks_ms(), 200)
    modus = bh_s.modus
    lx, raw, sat = bh_s.meet()
    if bh_stats["max"] is None or lx > bh_stats["max"]:
        bh_stats["max"] = lx
    if bh_stats["min"] is None or lx < bh_stats["min"]:
        bh_stats["min"] = lx
    stuur(t="bh", lux=round(lx, 2), raw=raw, sat=sat, modus=modus,
          max=round(bh_stats["max"], 2), min=round(bh_stats["min"], 2))


# ---------------- spectrum (AS7341) ----------------
as_instel = {"aan": False, "auto": True, "gain": 7, "led": 0}
AS_HOOG = 0.85                  # hoogste kanaal boven 85 % van max -> gain omlaag
AS_LAAG = 0.10                  # hoogste kanaal onder 10 % van max -> gain omhoog


as_volgende = 0
AS_INTERVAL_MS = 250


def as_meting():
    """Doet een volledige spectrale meting (2 x ~50 ms). Geeft True als de gain veranderde."""
    global as_volgende
    if time.ticks_diff(time.ticks_ms(), as_volgende) < 0:
        return False
    as_volgende = time.ticks_add(time.ticks_ms(), AS_INTERVAL_MS)
    m = as_s.read_all()
    if as_instel["auto"]:
        mx = max(m["f"] + [m["clear"]]) / as_s.max_count()
        nieuw = as_s.gain_index
        if mx > AS_HOOG and nieuw > 0:
            nieuw -= 1
        elif mx < AS_LAAG and nieuw < len(AS_GAINS) - 1:
            nieuw += 1
        if nieuw != as_s.gain_index:
            as_s.set_gain(nieuw)
            as_instel["gain"] = nieuw
            return True
    stuur(t="as", f=m["f"], clear=m["clear"], nir=m["nir"],
          bc=[round(as_s.basic_counts(v), 4) for v in m["f"]],
          bc_clear=round(as_s.basic_counts(m["clear"]), 4),
          bc_nir=round(as_s.basic_counts(m["nir"]), 4),
          gain=as_s.gain, tint=round(as_s.tint_ms, 1), sat=as_s.saturated(m))
    return False


# ---------------- Hue Bridge + lamptest ----------------
hue = Hue()
hue_wifi_vorig = None
hue_volgende_check = 0

# Testkleuren: naam, xy voor de lamp, verwachte sterke kanalen (R, G, B), weergavekleur
HUE_KLEUREN = [
    ("rood",    [0.675, 0.322], "R",   "#FF0000"),
    ("groen",   [0.170, 0.700], "G",   "#00FF00"),
    ("blauw",   [0.153, 0.048], "B",   "#0000FF"),
    ("geel",    [0.443, 0.515], "RG",  "#FFFF00"),
    ("cyaan",   [0.225, 0.329], "GB",  "#00FFFF"),
    ("magenta", [0.385, 0.155], "RB",  "#FF00FF"),
]
HUE_WIT_CT = 250                # ±4000 K wit voor de helderheidstest
KLEUR_HOOG = 0.45               # verwacht kanaal minstens 45 % van het sterkste
KLEUR_LAAG = 0.35               # niet-verwacht kanaal hoogstens 35 %
WIT_MIN = 0.70                  # bij wit moeten alle kanalen boven 70 % liggen


def hue_status():
    stuur(t="hue", wifi=hue.wifi_ok(), esp_ip=hue.esp_ip(), ssid=hue.cfg["ssid"],
          bridge_ip=hue.cfg["ip"], bridge=hue.bridge_naam, gekoppeld=bool(hue.cfg["user"]),
          lamp=hue.cfg["lamp"])


def hue_bridge_check():
    try:
        hue.check()
    except Exception as e:
        hue.bridge_naam = None
        melding("Bridge niet bereikbaar op %s (%s)" % (hue.cfg["ip"] or "?", e))


def hue_onderbroken():
    """Tijdens een test: HUESTOP onderbreekt, andere commando's worden bewaard voor later."""
    if not poll.poll(0):
        return False
    bewaard = list(uitgesteld)
    uitgesteld.clear()
    c = lees_commando()
    uitgesteld.extend(bewaard)
    if c is None:
        return False
    if c == "HUESTOP":
        return True
    uitgesteld.append(laatste_ruw)
    return False


def wacht_of_stop(ms):
    eind = time.ticks_add(time.ticks_ms(), ms)
    while time.ticks_diff(eind, time.ticks_ms()) > 0:
        if hue_onderbroken():
            return True
        time.sleep_ms(20)
    return False


def tcs_meet_auto():
    """TCS3472 meten met automatische gain (de lamp kan fel of zwak zijn)."""
    gains = [1, 4, 16, 60]
    for _ in range(5):
        time.sleep_ms(int(INTEGRATIE_MS) + 10)
        raw = sensor.read_raw()
        i = gains.index(instel["gain"]) if instel["gain"] in gains else 1
        if sensor.saturated(raw[0]) and i > 0:
            i -= 1
        elif raw[0] < sensor.max_count() * 0.02 and i < 3:
            i += 1
        else:
            break
        sensor.set_gain(gains[i])
        instel["gain"] = gains[i]
    tot = [0, 0, 0, 0]
    for _ in range(3):
        raw = sensor.read_raw()
        for k in range(4):
            tot[k] += raw[k]
    return [t / 3 for t in tot], sensor.saturated(tot[0] / 3)


def lux_meet_stabiel():
    """VEML7700 met automatisch bereik tot de waarde binnen het bereik valt."""
    for _ in range(6):
        time.sleep_ms(2 * lux_s.it + 40)
        als, _w = lux_s.read_raw()
        nieuw = lux_instel["bereik"]
        if als > LUX_OMLAAG_BOVEN and nieuw > 0:
            nieuw -= 1
        elif als < LUX_OMHOOG_ONDER and nieuw < len(LUX_BEREIKEN) - 1:
            nieuw += 1
        else:
            return lux_s.lux(als)
        lux_zet_bereik(nieuw)
    return lux_s.lux(als)


def meet_licht():
    """Meet met alle aanwezige sensoren. Geeft een dict met de resultaten."""
    res = {}
    if sensor is not None:
        try:
            raw, sat = tcs_meet_auto()
            res["tcs"] = [int(v) for v in raw]
            res["tcs_sat"] = sat
        except OSError:
            pass
    if as_s is not None:
        try:
            for _ in range(4):
                m = as_s.read_all()
                mx = max(m["f"] + [m["clear"]]) / as_s.max_count()
                if mx > AS_HOOG and as_s.gain_index > 0:
                    as_s.set_gain(as_s.gain_index - 1)
                elif mx < AS_LAAG and as_s.gain_index < len(AS_GAINS) - 1:
                    as_s.set_gain(as_s.gain_index + 1)
                else:
                    break
            as_instel["gain"] = as_s.gain_index
            res["as"] = [round(as_s.basic_counts(v), 4) for v in m["f"]]
            res["as_piek"] = AS_BANDEN[res["as"].index(max(res["as"]))]
        except OSError:
            pass
    if lux_s is not None:
        try:
            res["lux"] = round(lux_meet_stabiel(), 2)
            res["lux_bron"] = "VEML7700"
        except OSError:
            pass
    if "lux" not in res and bh_s is not None:
        try:
            time.sleep_ms(200)
            res["lux"] = round(bh_s.meet()[0], 2)
            time.sleep_ms(200)
            res["lux"] = round(bh_s.meet()[0], 2)     # 2e meting na eventuele moduswissel
            res["lux_bron"] = "BH1750"
        except OSError:
            pass
    return res


def kanaal_rgb(res):
    """R, G, B-signaal uit de TCS3472, anders uit de AS7341 (banden gegroepeerd)."""
    if "tcs" in res:
        c, r, g, b = res["tcs"]
        return [r, g, b], "TCS3472"
    if "as" in res:
        f = res["as"]
        return [f[6] + f[7], f[3] + f[4], f[1] + f[2]], "AS7341"
    return None, None


def normaliseer(rgb, wit):
    n = [v / w if w > 0 else 0 for v, w in zip(rgb, wit)]
    m = max(n)
    return [round(x / m, 3) if m > 0 else 0 for x in n]


def hue_test(opties):
    """Volledige lamptest: kleuren en helderheid 0..100 %, elke stap gecontroleerd."""
    lid = str(opties.get("lamp") or hue.cfg["lamp"])
    wacht = int(opties.get("wacht", 1500))
    stap = max(5, min(50, int(opties.get("stap", 10))))
    if not lid:
        melding("Kies eerst een lamp")
        return
    if sensor is None and as_s is None and lux_s is None and bh_s is None:
        melding("Geen enkele lichtsensor aangesloten - test kan niets controleren")
        return

    # beginstand onthouden om achteraf terug te zetten
    try:
        oud = hue.lamp_state(lid)
    except Exception as e:
        melding("Lamp %s niet op te vragen: %s" % (lid, e))
        return
    if not oud.get("reachable", False):
        melding("Lamp %s is niet bereikbaar voor de bridge (stroom aan? gekoppeld?)" % lid)
        stuur(t="huetest", status="fout", reden="lamp niet bereikbaar")
        return

    # sensor-led's uit: we meten het licht van de lamp
    oude_led, oude_gain = instel["led"], instel["gain"]
    instel["led"] = False
    led.value(0)
    if as_s is not None:
        as_s.led(0)

    helder_stappen = list(range(0, 101, stap))
    if helder_stappen[-1] != 100:
        helder_stappen.append(100)
    totaal = 1 + len(HUE_KLEUREN) + len(helder_stappen)
    stuur(t="huetest", status="start", stappen=totaal, lamp=lid)
    resultaten = {"kleur_ok": 0, "kleur_tot": 0, "helder_ok": 0, "helder_tot": 0}
    nr = 0
    gestopt = False

    def stapje(fase, naam, state, beoordeel, doel=None, pct=None):
        nonlocal nr
        nr += 1
        try:
            ok_cmd, _antw = hue.zet(lid, state)
        except Exception as e:
            ok_cmd = False
            melding("Commando mislukt: %s" % e)
        if wacht_of_stop(wacht):
            return None
        try:
            st = hue.lamp_state(lid)
            br = {"on": st.get("on"), "bri": st.get("bri"), "reachable": st.get("reachable"),
                  "xy": st.get("xy"), "ct": st.get("ct"), "mode": st.get("colormode")}
        except Exception:
            br = None
        bridge_ok = ok_cmd and br is not None and br["reachable"] and br["on"] == state.get("on", True) \
            and ("bri" not in state or br["bri"] == state["bri"])
        meting = meet_licht()
        ok_sensor, reden, extra = beoordeel(meting)
        uit = dict(t="huestap", nr=nr, totaal=totaal, fase=fase, naam=naam, doel=doel, pct=pct,
                   cmd=state, bridge=br, bridge_ok=bridge_ok, ok=bool(bridge_ok and ok_sensor),
                   reden=reden if bridge_ok else ("bridge bevestigt commando niet; " + reden),
                   lux=meting.get("lux"), lux_bron=meting.get("lux_bron"),
                   as_piek=meting.get("as_piek"), as_bc=meting.get("as"))
        uit.update(extra)
        stuur(**uit)
        return uit

    try:
        # 1) referentie: wit op 100 %
        ref = {}

        def beoordeel_ref(m):
            rgb, bron = kanaal_rgb(m)
            ref["rgb"], ref["bron"] = rgb, bron
            if rgb is None:
                return True, "geen kleursensor - alleen helderheid wordt gecontroleerd", {}
            if min(rgb) <= 0:
                return False, "te weinig licht op de kleursensor", {}
            return True, "witreferentie opgenomen (%s)" % bron, {"n": [1, 1, 1]}

        if stapje("referentie", "wit 100 %", {"on": True, "ct": HUE_WIT_CT, "bri": 254, "transitiontime": 0},
                  beoordeel_ref, doel="#FFFFFF") is None:
            gestopt = True

        # 2) kleuren
        for naam, xy, verwacht, hexdoel in ([] if gestopt else HUE_KLEUREN):
            def beoordeel_kleur(m, verwacht=verwacht):
                rgb, bron = kanaal_rgb(m)
                if rgb is None or not ref.get("rgb"):
                    return True, "geen kleursensor - niet gecontroleerd", {}
                n = normaliseer(rgb, ref["rgb"])
                fouten = []
                for k, letter in enumerate("RGB"):
                    if letter in verwacht and n[k] < KLEUR_HOOG:
                        fouten.append("%s te zwak (%d %%)" % (letter, int(n[k] * 100)))
                    if letter not in verwacht and n[k] > KLEUR_LAAG:
                        fouten.append("%s te sterk (%d %%)" % (letter, int(n[k] * 100)))
                if m.get("tcs_sat"):
                    fouten.append("TCS verzadigd")
                reden = "R %d / G %d / B %d %%" % (int(n[0] * 100), int(n[1] * 100), int(n[2] * 100))
                return not fouten, (reden if not fouten else reden + " - " + ", ".join(fouten)), {"n": n, "bron": bron}

            r = stapje("kleur", naam, {"on": True, "xy": xy, "bri": 254, "transitiontime": 0},
                       beoordeel_kleur, doel=hexdoel)
            if r is None:
                gestopt = True
                break
            resultaten["kleur_tot"] += 1
            resultaten["kleur_ok"] += 1 if r["ok"] else 0

        # 3) helderheid 0..100 % in wit
        vorige = None
        lux_lijst = []
        for pct in ([] if gestopt else helder_stappen):
            if pct == 0:
                state = {"on": False, "transitiontime": 0}
            else:
                state = {"on": True, "ct": HUE_WIT_CT, "bri": max(1, round(pct / 100 * 254)), "transitiontime": 0}

            def beoordeel_helder(m, pct=pct):
                lx = m.get("lux")
                if lx is None:
                    rgb, _b = kanaal_rgb(m)
                    lx = sum(rgb) if rgb else None
                if lx is None:
                    return True, "geen lichtsensor - niet gecontroleerd", {}
                if vorige is None:
                    return True, "uit: %s lux (donkerreferentie)" % lx, {}
                marge = max(0.3, vorige * 0.02)
                if lx > vorige + marge:
                    return True, "%s lux > vorige %s lux" % (lx, vorige), {}
                return False, "%s lux is niet hoger dan vorige %s lux" % (lx, vorige), {}

            r = stapje("helder", "%d %%" % pct, state, beoordeel_helder, doel="#FFF4E0", pct=pct)
            if r is None:
                gestopt = True
                break
            resultaten["helder_tot"] += 1
            resultaten["helder_ok"] += 1 if r["ok"] else 0
            if r.get("lux") is not None:
                vorige = r["lux"]
                lux_lijst.append(r["lux"])

        if lux_lijst and min(lux_lijst) > 0:
            resultaten["dynamiek"] = round(max(lux_lijst) / min(lux_lijst), 1)
    finally:
        # lamp terug naar beginstand, sensoren terug zoals ze waren
        try:
            terug = {"on": oud.get("on", False), "transitiontime": 4}
            if oud.get("on"):
                terug["bri"] = oud.get("bri", 254)
                if oud.get("colormode") == "ct" and oud.get("ct"):
                    terug["ct"] = oud["ct"]
                elif oud.get("xy"):
                    terug["xy"] = oud["xy"]
            hue.zet(lid, terug)
        except Exception:
            pass
        instel["led"] = oude_led
        led.value(1 if oude_led else 0)
        if sensor is not None and instel["gain"] != oude_gain:
            try:
                sensor.set_gain(oude_gain)
            except OSError:
                pass
            instel["gain"] = oude_gain
    alles_ok = (not gestopt and resultaten["kleur_ok"] == resultaten["kleur_tot"]
                and resultaten["helder_ok"] == resultaten["helder_tot"])
    stuur(t="huetest", status="gestopt" if gestopt else "klaar", geslaagd=alles_ok, **resultaten)


def hue_commando(cmd):
    """Verwerkt een HUE...-commando."""
    if cmd.startswith("HUECFG"):
        a = json_arg()
        for k in ("ssid", "ip"):
            if k in a:
                hue.cfg[k] = str(a[k]).strip()
        if a.get("pw"):
            hue.cfg["pw"] = a["pw"]
        hue.bewaar()
        melding("Wifi verbinden met '%s'..." % hue.cfg["ssid"])
        hue.wifi_start()
        if hue.wifi_wacht(15):
            melding("Wifi verbonden, IP van de ESP32: %s" % hue.esp_ip())
            if hue.cfg["ip"]:
                hue_bridge_check()
                if hue.bridge_naam:
                    melding("Bridge gevonden: " + hue.bridge_naam)
        else:
            melding("Wifi verbinden mislukt (2,4 GHz-netwerk? juist wachtwoord?)")
    elif cmd == "HUEZOEK":
        try:
            ips = hue.zoek()
            stuur(t="huezoek", ips=ips)
            melding("Gevonden bridges: %s" % (", ".join(ips) if ips else "geen"))
        except Exception as e:
            melding("Zoeken mislukt (%s) - zoek het IP in de Hue-app: Instellingen > Bridges > i" % e)
    elif cmd == "HUEKOPPEL":
        melding("Druk nu op de ronde knop bovenop de Hue Bridge (30 s)...")
        eind = time.ticks_add(time.ticks_ms(), 30000)
        gelukt = False
        while time.ticks_diff(eind, time.ticks_ms()) > 0:
            try:
                if hue.koppel_poging():
                    gelukt = True
                    break
            except Exception as e:
                melding("Koppelen mislukt: %s" % e)
                break
            stuur(t="huekoppel", rest=time.ticks_diff(eind, time.ticks_ms()) // 1000)
            if wacht_of_stop(1000):
                break
        melding("Gekoppeld met de bridge!" if gelukt else "Niet gekoppeld (knop niet op tijd ingedrukt?)")
        stuur(t="huekoppel", rest=0, gelukt=gelukt)
    elif cmd == "HUELAMPEN":
        lijst = hue.lampen()
        stuur(t="huelampen", lampen=lijst)
    elif cmd.startswith("HUELAMP "):
        hue.cfg["lamp"] = laatste_ruw.split(None, 1)[1].strip()
        hue.bewaar()
    elif cmd in ("HUEAAN", "HUEUIT"):
        hue.zet(hue.cfg["lamp"], {"on": cmd == "HUEAAN", "bri": 254} if cmd == "HUEAAN" else {"on": False})
    elif cmd.startswith("HUETEST"):
        hue_test(json_arg())
    elif cmd in ("HUESTATUS", "HUESTOP"):
        pass
    else:
        melding("Onbekend commando: " + cmd)
    hue_status()


# ---------------- hoofdprogramma ----------------
sensoren_zoeken(eerste=True)
volgende_zoek = time.ticks_add(time.ticks_ms(), ZOEK_INTERVAL_MS)
led = Pin(LED_PIN, Pin.OUT)
led.value(1 if instel["led"] else 0)
zet_rgb((0, 0, 0))
wit = laad_kalibratie()
melding("Klaar - druk op Start")
stuur_status(wit)
if hue.cfg["ssid"]:
    melding("Wifi verbinden met '%s' (op de achtergrond)..." % hue.cfg["ssid"])
    hue.wifi_start()
hue_status()

while True:
    # alle wachtende commando's verwerken (schuiven sturen er snel veel na elkaar)
    while True:
        cmd = lees_commando()
        if not cmd:
            break
        try:
            if cmd.startswith("HUE"):
                hue_commando(cmd)
            elif cmd.startswith("AS"):
                if as_s is None:
                    melding("Geen spectraalsensor (AS7341) aangesloten")
                if cmd == "AS 1":
                    as_instel["aan"] = True
                elif cmd == "AS 0":
                    as_instel["aan"] = False
                elif cmd == "ASAUTO":
                    as_instel["auto"] = True
                elif cmd.startswith("ASGAIN"):
                    as_instel["auto"] = False
                    as_instel["gain"] = max(0, min(len(AS_GAINS) - 1, int(cmd.split()[1])))
                    if as_s:
                        as_s.set_gain(as_instel["gain"])
                elif cmd.startswith("ASLED"):
                    ma = max(0, min(258, int(cmd.split()[1])))
                    if as_s:
                        as_s.led(ma)
                        as_instel["led"] = as_s.led_ma
                elif cmd == "ASFLICKER":
                    if as_s:
                        melding("Flickerdetectie bezig (±1 s)...")
                        hz = as_s.flicker()
                        stuur(t="flicker", hz=hz)
                else:
                    melding("Onbekend commando: " + cmd)
            elif cmd.startswith("LUX"):
                if cmd == "LUX 1":
                    lux_instel["aan"] = True
                elif cmd == "LUX 0":
                    lux_instel["aan"] = False
                elif cmd == "LUXRESET":
                    lux_stats["max"] = lux_stats["min"] = None
                    bh_stats["max"] = bh_stats["min"] = None
                    melding("Lux max/min gewist")
                elif cmd == "LUXAUTO":
                    lux_instel["auto"] = True
                elif cmd.startswith("LUXBEREIK"):
                    lux_instel["auto"] = False
                    lux_zet_bereik(int(cmd.split()[1]))
                else:
                    melding("Onbekend commando: " + cmd)
                if lux_instel["aan"] and lux_s is None and bh_s is None:
                    melding("Geen lichtsterktesensor (VEML7700 of BH1750) aangesloten")
            elif sensor is None and (cmd in ("KAL",) or cmd.startswith("GAIN") or cmd == "RGB 1"):
                geen_kleursensor()
            elif cmd == "START":
                instel["loopt"] = True
                if sensor is None:
                    geen_kleursensor()
            elif cmd == "STOP":
                instel["loopt"] = False
            elif cmd == "KAL":
                wit = witkalibratie(sensor) or wit
            elif cmd.startswith("LED"):
                instel["led"] = cmd.endswith("1")
                led.value(1 if instel["led"] else 0)
                wit = laad_kalibratie()   # elke LED-stand heeft zijn eigen kalibratie
            elif cmd.startswith("RGBH"):
                try:
                    instel["helder"] = max(0, min(100, int(cmd.split()[1])))
                    if rgb_doel:
                        zet_rgb(rgb_doel)
                except (ValueError, IndexError):
                    melding("Ongeldige helderheid (0..100)")
            elif cmd.startswith("RGBC"):
                try:
                    kleur = [max(0, min(255, float(x))) for x in cmd.split()[1:4]]
                    if len(kleur) != 3:
                        raise ValueError
                    instel["led"] = False
                    led.value(0)
                    rgb_hand(kleur)
                except ValueError:
                    melding("Gebruik: RGBC r g b (elk 0..255)")
            elif cmd.startswith("RGB"):
                if cmd.endswith("1"):
                    instel["led"] = False           # witte sensor-led stoort de meting
                    led.value(0)
                    rgb_wit = rgb_kalibratie(sensor)
                    instel["rgb"] = rgb_wit is not None
                    if instel["rgb"]:
                        wit = rgb_wit               # geldt zolang de RGB-test loopt
                        instel["loopt"] = True
                        rgb_toon(0)
                    else:
                        rgb_uit()
                else:
                    instel["rgb"] = False
                    rgb_uit()
                    wit = laad_kalibratie()         # terug naar de gewone kalibratie
            elif cmd.startswith("SERVOUS"):
                d = cmd.split()
                servo_bereik(int(d[1]), int(d[2]))
            elif cmd == "SERVOUIT":
                servo_uit()
            elif cmd.startswith("SERVO"):
                servo_zet(float(cmd.split()[1]))
            elif cmd.startswith("GAIN"):
                try:
                    g = int(cmd.split()[1])
                    sensor.set_gain(g)
                    instel["gain"] = g
                    wit = laad_kalibratie()
                    if instel["rgb"]:
                        melding("Nieuwe gain: zet de RGB-test uit en weer aan voor een nieuwe witkalibratie")
                    elif wit is None:
                        melding("Nieuwe gain: kalibreer opnieuw")
                except (ValueError, IndexError):
                    melding("Ongeldige gain (kies 1, 4, 16 of 60)")
            elif cmd == "STATUS":
                pass
            else:
                melding("Onbekend commando: " + cmd)
        except Exception as e:                  # nooit vastlopen op een fout commando
            melding("Fout bij commando %s: %s" % (cmd, e))
        stuur_status(wit)
    if instel["rgb"] and time.ticks_diff(time.ticks_ms(), rgb_tijd) >= RGB_INTERVAL_MS:
        rgb_toon(rgb_index + 1)

    # wifi-status volgen (verbinding komt op de achtergrond tot stand)
    if time.ticks_diff(time.ticks_ms(), hue_volgende_check) >= 0:
        hue_volgende_check = time.ticks_add(time.ticks_ms(), 1000)
        w = hue.wifi_ok()
        if w != hue_wifi_vorig:
            hue_wifi_vorig = w
            if w:
                melding("Wifi verbonden, IP van de ESP32: %s" % hue.esp_ip())
                if hue.cfg["ip"]:
                    hue_bridge_check()
            hue_status()

    # ontbrekende sensoren periodiek opnieuw zoeken
    if (sensor is None or lux_s is None or as_s is None or bh_s is None) and time.ticks_diff(time.ticks_ms(), volgende_zoek) >= 0:
        if sensoren_zoeken():
            stuur_status(wit)
        volgende_zoek = time.ticks_add(time.ticks_ms(), ZOEK_INTERVAL_MS)

    # lichtsterkte
    if lux_instel["aan"] and lux_s is not None:
        try:
            if lux_meting():
                stuur_status(wit)
        except OSError as e:
            melding("VEML7700 verbinding verloren (%s)" % e)
            lux_s = None
            stuur_status(wit)
    if lux_instel["aan"] and bh_s is not None:
        try:
            bh_meting()
        except OSError as e:
            melding("BH1750 verbinding verloren (%s)" % e)
            bh_s = None
            stuur_status(wit)

    # spectrum
    if as_instel["aan"] and as_s is not None:
        try:
            if as_meting():
                stuur_status(wit)
        except OSError as e:
            melding("AS7341 verbinding verloren (%s)" % e)
            as_s = None
            stuur_status(wit)

    if instel["loopt"] and sensor is not None:
        try:
            raw = sensor.read_raw()
            c, r, g, b = raw
            sat = sensor.saturated(c)
            R, G, B = naar_rgb(raw, wit)
            lux, cct = sensor.lux_cct(raw)
            stuur(t="data", raw=[c, r, g, b], rgb=[R, G, B],
                  hex="#%02X%02X%02X" % (R, G, B), naam=kleurnaam(R, G, B),
                  sat=sat, lux=round(lux, 1) if lux is not None else None,
                  cct=int(cct) if cct else None, rgbled=rgb_actief(),
                  doel=hexcode(rgb_doel) if rgb_doel else None)
        except OSError as e:
            melding("TCS3472 verbinding verloren (%s) - wordt opnieuw gezocht" % e)
            sensor = None
            i2c = None
            stuur_status(wit)
        except Exception as e:
            melding("Fout bij meten: %s" % e)
            time.sleep_ms(200)
    elif (lux_instel["aan"] and (lux_s is not None or bh_s is not None)) or \
            (as_instel["aan"] and as_s is not None):
        time.sleep_ms(5)
    else:
        time.sleep_ms(50)
