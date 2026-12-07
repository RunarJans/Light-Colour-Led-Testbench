# VEML6040: geteste kleursensor (niet gekozen)

Deze RGBW-sensor hebben we getest als alternatief voor de TCS3472. We gebruiken hem **niet** in de testbank. Waarom niet, staat hieronder en in de [algemene README](../../../README.md#3-sensorkeuze). De code blijft hier als bewijs van de test.

## Bestanden
| Bestand | Waar | Wat |
|---|---|---|
| `main.py` | ESP32 | Meet R, G, B, W; witkalibratie; stuurt JSON naar het dashboard |
| `veml6040.py` | ESP32 | Driver (I2C-adres 0x10) |
| `dashboard.html` | pc | Chrome/Edge (Web Serial) |

## Aansluiten
| VEML6040 | ESP32 |
|---|---|
| VIN | 3V3 |
| GND | GND |
| SDA | GPIO 21 |
| SCL | GPIO 22 |

Commando's: `START`, `STOP`, `KAL`, `IT 40|80|160|320|640|1280`.

## Code
```python
from veml6040 import VEML6040
s = VEML6040(i2c, integration_ms=160)
r, g, b, w = s.read_raw()
print(s.lux(g), "lux", s.cct(r, g, b), "K")
```

De **integratietijd is de enige instelling**: er is geen gain.
```python
_IT = {40: 0, 80: 1, 160: 2, 320: 3, 640: 4, 1280: 5}   # ms -> bits IT[6:4]
```

## Waarom niet gekozen
- **Geen gain.** Het bereik regel je alleen met de integratietijd. Onder een felle Hue-lamp verzadigt hij snel. Bij weinig licht moet je lang (tot 1280 ms) meten.
- **Zelfde I2C-adres (0x10) als de VEML7700.** Beide kunnen niet op dezelfde bus zonder extra multiplexer.
- **Geen witte LED op het bordje.** Daarmee kan je dus niet meten met teruggekaatst licht (op papier of een voorwerp).
- De TCS3472 doet hetzelfde (RGB + clear), maar heeft wel gain (1–60×) en een IR-filter. Hij heeft ook al een driver in het Brightsense-framework (`lib/tcs3472.py`).
