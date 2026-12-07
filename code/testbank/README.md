# Testbank: alle sensoren samen (ESP32, MicroPython)

Dit is de volledige testbank: kleur (TCS3472), lichtsterkte (VEML7700, met BH1750 als reserve), spectrum (AS7341), een RGB-led om mee te testen, de servo HXT900 en de Hue-lamptest. Alles wordt bediend vanuit één dashboard. Waarom we deze sensoren kozen, staat in de [algemene README](../../README.md#3-sensorkeuze).


## Bestanden
| Bestand | Waar | Wat |
|---|---|---|
| `main.py` | op de ESP32 | Leest de sensor, stuurt de RGB-led, praat via USB-serieel met het dashboard |
| `tcs34725.py` | op de ESP32 | Driver voor de TCS34725-sensor |
| `veml7700.py` | op de ESP32 | Driver voor de VEML7700-luxsensor |
| `bh1750.py` | op de ESP32 | Driver voor de BH1750-luxsensor |
| `as7341.py` | op de ESP32 | Driver voor de AS7341-spectraalsensor |
| `hue.py` | op de ESP32 | Wifi + Hue Bridge (lokale REST API) |
| `dashboard.html` | op de pc | Openen in Chrome of Edge (Web Serial) |

Zet `main.py`, `hue.py`, `tcs34725.py`, `veml7700.py`, `bh1750.py` en `as7341.py` op de ESP32 met Thonny (*File → Save as… → MicroPython device*).
Sluit daarna Thonny of klik er op Stop, anders is de COM-poort bezet voor het dashboard.

## Bedrading
**TCS34725-sensor**
| Sensor | ESP32 |
|---|---|
| VIN | 3V3 |
| GND | GND |
| SDA | GPIO 21 |
| SCL | GPIO 22 |
| LED | GPIO 4 |

**VEML7700-luxsensor** (op dezelfde I2C-draden als de TCS34725, parallel)
| Sensor | ESP32 |
|---|---|
| VIN / VCC | 3V3 |
| GND | GND |
| SDA | GPIO 21 |
| SCL | GPIO 22 |

**BH1750-luxsensor** en **AS7341-spectraalsensor (Adafruit)**: ook parallel op dezelfde draden.
| Sensor | ESP32 |
|---|---|
| VCC / VIN | 3V3 |
| GND | GND |
| SDA | GPIO 21 |
| SCL | GPIO 22 |
| ADDR (BH1750) | los laten of GND → adres 0x23 (3V3 → 0x5C) |

Bij Adafruit-bordjes met STEMMA QT-stekker kan je ook een STEMMA QT-kabel naar de volgende sensor doorlussen.

Adressen op de bus: TCS34725 0x29, VEML7700 0x10, BH1750 0x23, AS7341 0x39. Sluit de VEML6040 niet tegelijk aan:
die heeft ook adres 0x10. Elke sensor is optioneel: ontbreekt er een, dan werkt de rest verder en
zoekt de ESP32 elke 3 s opnieuw.

**RGB-ledmodule (pinnen V-R-B-G, gemeenschappelijke anode)**
| Module | ESP32 |
|---|---|
| V | 3V3 |
| R | GPIO 25 |
| G | GPIO 26 |
| B | GPIO 27 |

Let op: op de module staan B en G in de volgorde V-R-**B**-**G**.
Zonder weerstanden op de module: 150–220 Ω voor R, 47–100 Ω voor G en B.
Bij een module met gemeenschappelijke kathode: zet `RGB_ANODE = False` in `main.py`.

**Servo Hextronik HXT900 (9 g)**
| Servodraad | ESP32 |
|---|---|
| bruin (−) | GND |
| rood (+) | 5V / VIN (USB-5V; niet 3V3) |
| geel of oranje (signaal) | GPIO 13 |

Zet een elco van 470–1000 µF tussen 5V en GND (min aan GND) dicht bij de servo:
de servo trekt stroompieken die anders de ESP32 kunnen laten herstarten of de metingen storen.
Herstart de ESP32 toch nog of trilt de servo, voed hem dan uit een aparte 5V-bron
en verbind de GND van die bron met de GND van de ESP32.
Gebruik een recente MicroPython (1.20 of nieuwer), zodat de servo (50 Hz) en de RGB-led (1 kHz)
elk hun eigen PWM-frequentie kunnen hebben.

## Gebruik
1. Open `dashboard.html`, klik op **Verbinden met ESP32** en kies de COM-poort.
2. Leg een stukje wit papier over de led (diffuser) en zet sensor en led vast tegenover elkaar.
3. Kies de **helderheid** van de led.
4. **▶ Start aanduiden**: stel per punt (rood, groen, blauw, zwart, wit) de led met de schuiven
   op zicht gelijk aan de kleur op het scherm en klik op **✓ Bevestigen**.
5. **▶ Testrun**: de led toont elk punt, de sensor meet en vergelijkt met de doelkleur.
6. **💾 Config downloaden** om de correctie te bewaren; volgende keer **📂 Config laden**
   (zelfde led, zelfde opstelling, zelfde gain en helderheid).

## Lichtsterkte
In het paneel **Lichtsterkte**: **▶ Start meten**, live lux, **maximum** (met tijdstip) en minimum,
**↺ Max/min wissen**, grafiek (venster en log-schaal instelbaar) en **CSV**-export.
Laat het bereik op *automatisch*: de ESP32 kiest zelf gain en integratietijd (0,01 tot ±120 000 lux).

## Spectrum (AS7341)
In het paneel **Spectrum**: **▶ Start meten** toont de 8 banden (415–680 nm) als balken, plus clear en NIR,
een geschatte lichtkleur, CIE x,y en kleurtemperatuur. Die laatste drie zijn **ongekalibreerd**: goed om lampen
onderling te vergelijken, niet als absolute meting. **📌 Referentie vastzetten** bewaart het huidige spectrum
(grijze balken) zodat je het verschil per band ziet. **〰 Flicker testen** meet 100/120 Hz-flikkering (±1 s).
De witte LED op het Adafruit-bordje stel je in mA in (0 = uit).

## Hue-lamptest
**Netwerk:** de Hue Bridge hangt met een netwerkkabel aan een router. De ESP32 moet op het **2,4 GHz**-wifi
van **diezelfde** router (WPA2 met wachtwoord; eduroam/schoolnetwerken met login werken niet).

1. Vul in het paneel **Hue-lamptest** het wifi-netwerk, het wachtwoord en het IP van de bridge in
   (IP: Hue-app → Instellingen → Bridges → ⓘ, of **🔍 Zoek bridge** als de router internet heeft).
   Klik **💾 Opslaan & verbinden**. De ESP32 onthoudt dit in `hue.json` en verbindt voortaan zelf.
2. **🔗 Koppelen** en binnen 30 s op de ronde knop bovenop de bridge drukken (eenmalig; de API-sleutel
   wordt bewaard).
3. **↻ Lampen ophalen** en de lamp kiezen. **💡 Aan / ⏻ Uit** om te controleren of het de juiste is.
4. Zet de sensoren onder de lamp (liefst in de gesloten doos) en klik **▶ Start lamptest**.

De test (±1–2 minuten):
| Fase | Commando naar de bridge | Controle (slaagcriterium) |
|---|---|---|
| Referentie | wit 100 % | bridge bevestigt; kleursensor krijgt genoeg licht |
| Kleuren | rood, groen, blauw, geel, cyaan, magenta (xy, 100 %) | bridge bevestigt (aan, bri, bereikbaar) **én** kleursensor: verwachte kanalen ≥ 45 %, andere ≤ 35 % (t.o.v. de witreferentie) |
| Helderheid | uit, dan wit (±4000 K) 10 → 100 % | bridge bevestigt **én** lux stijgt bij elke stap (marge 2 %) |

Elke stap verschijnt live in de tabel (doelkleur, gemeten kleur, wat de bridge terugmeldt, lux, uitleg, ✓/✗).
Na de test wordt de lamp teruggezet in de beginstand. **⬇ Resultaten (CSV)** voor je verslag.
Kleurcontrole gebeurt met de TCS3472; zonder TCS3472 met de AS7341. Lux met de VEML7700, anders de BH1750.

## Servo
In het paneel **Servo** van het dashboard:
- schuif of getal 0–180°, of de knoppen 0° / 45° / 90° / 135° / 180°;
- **↔ Heen en weer** (traag / normaal / snel);
- **⏻ Servo uit**: geen pulsen meer, de servo staat ontspannen (verbruikt bijna niets);
- **Afstelling**: pulsbreedte bij 0° en 180° (standaard 600 en 2400 µs). Zoemt de servo of
  drukt hij tegen zijn aanslag, maak het bereik kleiner (bv. 700–2300). De ESP32 onthoudt dit in `servo.json`.

Bij het opstarten blijft de servo uit tot je een hoek kiest.

## Commando's (ook te typen in de Thonny-shell)
`START`, `STOP`, `KAL`, `LED 1` / `LED 0`, `GAIN 1|4|16|60`, `RGBH 0..100` (helderheid led),
`RGBC r g b` (led toont kleur, 0..255), `SERVO hoek` (0..180), `SERVOUIT`, `SERVOUS min max` (pulsbreedte in µs),
`LUX 1` / `LUX 0` (VEML7700 + BH1750), `LUXRESET`, `LUXAUTO`, `LUXBEREIK 0..8`,
`AS 1` / `AS 0`, `ASAUTO`, `ASGAIN 0..10`, `ASLED mA`, `ASFLICKER`,
`HUECFG {"ssid":"..","pw":"..","ip":".."}`, `HUEZOEK`, `HUEKOPPEL`, `HUELAMPEN`, `HUELAMP id`, `HUEAAN`, `HUEUIT`,
`HUETEST {"lamp":"3","wacht":1500,"stap":10}`, `HUESTOP`.

## Zo werkt de code

De ESP32 praat met het dashboard via USB-serieel. Het dashboard stuurt tekstcommando's (één per regel). De ESP32 antwoordt met één JSON-object per regel, bv. `{"t": "lux", "lux": 312.4, ...}`. Het veld `t` zegt wat voor bericht het is.

```python
def stuur(**data):
    print(json.dumps(data))          # één JSON-regel naar de pc
```

### I2C-bus: alle sensoren op dezelfde twee draden
Bij het opstarten zoekt `main.py` de bus en kijkt welke sensoren er zijn. Zijn SDA en SCL omgewisseld, dan werkt het ook, maar je krijgt een melding.

```python
PIN_OPTIES = [(21, 22), (22, 21)]   # (sda, scl)

def zoek_bus():
    for sda, scl in PIN_OPTIES:
        bus = SoftI2C(sda=Pin(sda), scl=Pin(scl), freq=100000)
        gevonden = bus.scan()
        if any(a in gevonden for a in (SENSOR_ADDR, LUX_ADDR, AS_ADDR) + BH_ADDRS):
            return bus
    return None
```

### TCS3472: kleur
De driver (`tcs34725.py`) geeft de ruwe kanalen clear, rood, groen en blauw. Een witkalibratie bewaart de R/G/B-waarden van wit. Daarna wordt elke meting gedeeld door wit en omgezet naar sRGB (dezelfde schaal als HEX-kleuren op een scherm).

```python
from tcs34725 import TCS34725
sensor = TCS34725(bus, integration_ms=154, gain=4)   # gain 1, 4, 16 of 60
c, r, g, b = sensor.read_raw()

def naar_rgb(raw, wit):
    c, r, g, b = raw
    return [srgb(r / wit["r"]), srgb(g / wit["g"]), srgb(b / wit["b"])]
```

`sensor.saturated(c)` meldt verzadiging: kies dan een lagere gain.

### VEML7700: lichtsterkte (lux)
De VEML7700 heeft 4 gains en 6 integratietijden. `main.py` gebruikt 9 meetbereiken en kiest er zelf een (auto-range). Is de ruwe waarde te hoog, dan neemt hij een minder gevoelig bereik; is ze te laag, een gevoeliger bereik. Zo meet hij van ±0,01 tot ±120 000 lux. Na een wissel is de eerste meting ongeldig, dus de code wacht 2× de integratietijd.

```python
LUX_BEREIKEN = [(0.125, 25), (0.125, 50), (0.125, 100), (0.25, 100),
                (1, 100), (2, 100), (2, 200), (2, 400), (2, 800)]   # (gain, ms)

als, white = lux_s.read_raw()
if als > LUX_OMLAAG_BOVEN and bereik > 0:
    bereik -= 1                     # te veel licht -> minder gevoelig
elif als < LUX_OMHOOG_ONDER and bereik < len(LUX_BEREIKEN) - 1:
    bereik += 1                     # te weinig licht -> gevoeliger
lux = lux_s.lux(als)
```

In de driver (`veml7700.py`) wordt de ruwe waarde omgerekend met de resolutie uit de Vishay-datasheet. Boven 1000 lux komt er een correctie voor niet-lineariteit bij:

```python
def resolution(self):
    return 0.0042 * (800 / self.it) * (2 / self.gain)      # lux per telwaarde

def lux(self, als):
    l = als * self.resolution()
    if l > 1000:
        l = (((6.0135e-13 * l - 9.3924e-9) * l + 8.1488e-5) * l + 1.0023) * l
    return l
```

We hebben deze luxwaarden vergeleken met een geijkte luxmeter: ze kloppen.

### AS7341: spectrum
De AS7341 heeft 10 fotodiodes en 6 ADC's. De driver (`as7341.py`) meet daarom twee keer, met een andere SMUX-instelling (F1–F4, daarna F5–F8). `read_all()` geeft de 8 banden plus clear en NIR. `main.py` regelt de gain automatisch, net zoals bij de VEML7700.

```python
from as7341 import AS7341, BANDEN      # BANDEN = (415, 445, 480, 515, 555, 590, 630, 680) nm
as_s = AS7341(bus)
m = as_s.read_all()                    # {"f": [8 waarden], "clear": .., "nir": ..}
bc = [as_s.basic_counts(v) for v in m["f"]]   # los van gain en integratietijd
hz = as_s.flicker()                    # 100, 120, 0 (geen) of None
as_s.led(10)                           # witte LED op het bordje, 10 mA
```

Zonder TCS3472 wordt een RGB-signaal gemaakt door banden samen te tellen:
```python
r, g, b = f[6] + f[7], f[3] + f[4], f[1] + f[2]     # 630+680, 515+555, 445+480 nm
```

### RGB-led (test)
Een sRGB-waarde (0..255) wordt eerst omgezet naar lineair licht en pas dan als PWM-duty gebruikt. Zo meet de sensor (die weer `srgb()` toepast) dezelfde waarde terug.

Belangrijk: bij een duty dicht bij 0 % of 100 % loopt de ESP32-PWM over. Een led met gemeenschappelijke anode gaat dan fel aan in plaats van uit. Daarom wordt de pin dan gewoon digitaal gezet:

```python
PWM_MARGE = 64

def zet_kanaal(i, d):                  # d = licht 0..65535
    if d < PWM_MARGE or d > 65535 - PWM_MARGE:
        Pin(RGB_PINS[i], Pin.OUT).value(1 if (d > 32767) != RGB_ANODE else 0)
    else:
        PWM(Pin(RGB_PINS[i]), freq=1000).duty_u16(65535 - d if RGB_ANODE else d)
```

### Servo HXT900
50 Hz: elke 20 ms een puls van 600 µs (0°) tot 2400 µs (180°). Het bereik is in te stellen en wordt bewaard in `servo.json`.

```python
us = servo_instel["min"] + (servo_instel["max"] - servo_instel["min"]) * hoek / 180
servo_pwm = PWM(Pin(13), freq=50, duty_u16=int(us * 65535 / 20000))
```

### Hue Bridge
`hue.py` gebruikt de lokale REST API (v1) van de bridge. Fouten komen terug als `[{"error": {...}}]` en worden een `OSError` met de beschrijving van de bridge.

```python
from hue import Hue
hue = Hue()                       # leest wifi, bridge-IP en sleutel uit hue.json
hue.wifi_start(); hue.wifi_wacht()
hue.koppel_poging()               # eerst op de knop van de bridge drukken
ok, antwoord = hue.zet("3", {"on": True, "bri": 254, "xy": [0.675, 0.322]})
```

Wifi-wachtwoord en API-sleutel staan alleen in `hue.json` op de ESP32, nooit in de code.

### Naar het Brightsense-framework
De drivers (`tcs34725.py`, `veml7700.py`, `as7341.py`, `bh1750.py`) hangen niet af van `main.py` of het dashboard. Een Brightsense-module (zoals `framework/veml7700module.py`) kan ze dus rechtstreeks importeren. Neem in `setup()` de driver, en roep in de polling `lux()`, `read_raw()` of `read_all()` aan. Neem ook de auto-range-logica over (`LUX_BEREIKEN` en `AS_HOOG`/`AS_LAAG`), anders verzadigt de sensor onder een felle lamp.
