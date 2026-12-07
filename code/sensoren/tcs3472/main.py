# main.py - TCS3472 kleurmeter met besturing via dashboard.html (USB-serieel)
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

SENSOR_ADDR = 0x29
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
                s = TCS34725(i2c, address=SENSOR_ADDR,
                             integration_ms=INTEGRATIE_MS, gain=instel["gain"])
                melding("Sensor gevonden (chip ID 0x%02X)" % s.chip_id)
                return s
            except OSError as e:
                melding("Fout bij opstarten: %s" % e)
        melding("Sensor niet gevonden - controleer 3V3, GND, SDA (D21), SCL (D22)")
        time.sleep(2)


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
          servo=servo_hoek, servo_min=servo_instel["min"], servo_max=servo_instel["max"])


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


# ---------------- hoofdprogramma ----------------
sensor = start_sensor()
led = Pin(LED_PIN, Pin.OUT)
led.value(1 if instel["led"] else 0)
zet_rgb((0, 0, 0))
wit = laad_kalibratie()
melding("Klaar - druk op Start")
stuur_status(wit)

while True:
    # alle wachtende commando's verwerken (schuiven sturen er snel veel na elkaar)
    while True:
        cmd = lees_commando()
        if not cmd:
            break
        try:
            if cmd == "START":
                instel["loopt"] = True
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

    if instel["loopt"]:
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
            melding("Verbinding met sensor verloren (%s)" % e)
            sensor = start_sensor()
        except Exception as e:
            melding("Fout bij meten: %s" % e)
            time.sleep_ms(200)
    else:
        time.sleep_ms(50)
