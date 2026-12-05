# TCS3472: kleurmeter met test-RGB-led en servo (los)

De losse versie van de kleurmeter. De TCS3472 meet de kleur van een RGB-led. Met een kalibratie in 5 punten zorg je dat de led-kleur, de gemeten kleur en de kleur op het scherm overeenkomen. Er zit ook servobediening (HXT900) in. In de [testbank](../../testbank/README.md) zit dezelfde code, samen met de andere sensoren.

## Bestanden
| Bestand | Waar | Wat |
|---|---|---|
| `main.py` | ESP32 | Sensor lezen, RGB-led en servo sturen, JSON naar het dashboard |
| `tcs34725.py` | ESP32 | Driver (I2C-adres 0x29) |
| `dashboard.html` | pc | Chrome/Edge (Web Serial) |

## Aansluiten
**TCS34725**
| Sensor | ESP32 |
|---|---|
| VIN | 3V3 |
| GND | GND |
| SDA | GPIO 21 |
| SCL | GPIO 22 |
| LED | GPIO 4 |

**RGB-ledmodule** (pinnen V-R-B-G, gemeenschappelijke anode)
| Module | ESP32 |
|---|---|
| V | 3V3 |
| R | GPIO 25 |
| G | GPIO 26 |
| B | GPIO 27 |

**Servo HXT900**
| Draad | ESP32 |
|---|---|
| bruin | GND |
| rood | 5V / VIN (niet 3V3) |
| geel / oranje | GPIO 13 |

Een elco hoort **tussen 5V en GND** (min aan GND), nooit op de signaaldraad.

## Gebruik
1. Open `dashboard.html`, klik op **Verbinden met ESP32** en kies de COM-poort.
2. Leg wit papier over de led (diffuser). Zet sensor en led vast tegenover elkaar.
3. **▶ Start aanduiden**: stel voor elk punt (rood, groen, blauw, zwart, wit) de led op zicht gelijk aan het scherm, en klik op **✓ Bevestigen**.
4. **▶ Testrun**: de led toont elke kleur, de sensor meet en het dashboard vergelijkt.
5. **💾 Config downloaden** / **📂 Config laden** om de correctie te bewaren voor dezelfde led.

Commando's: `START`, `STOP`, `KAL`, `LED 1|0`, `GAIN 1|4|16|60`, `RGBH 0..100`, `RGBC r g b`, `SERVO hoek`, `SERVOUIT`, `SERVOUS min max`.

## Code
```python
from tcs34725 import TCS34725
s = TCS34725(i2c, integration_ms=154, gain=4)
c, r, g, b = s.read_raw()
if s.saturated(c):
    s.set_gain(1)                       # te veel licht
lux, cct = s.lux_cct((c, r, g, b))      # benadering volgens AMS DN40
```

Witkalibratie: meet 10 keer op wit, bewaar het gemiddelde en deel elke meting erdoor:
```python
c, r, g, b = gemiddelde(sensor, 10)
wit = {"r": r, "g": g, "b": b, "gain": gain, "ms": 154}
rgb = [srgb(r / wit["r"]), srgb(g / wit["g"]), srgb(b / wit["b"])]
```

Kalibratie in 5 punten (in `dashboard.html`): uit de ruwe metingen van zwart, rood, groen, blauw en wit berekent het dashboard een 3×3-matrix M, een offset k en een schaal s. Elke meting wordt zo gecorrigeerd: `rgb = s ⊙ (M · (raw − k))`, waarbij s per kanaal werkt.
