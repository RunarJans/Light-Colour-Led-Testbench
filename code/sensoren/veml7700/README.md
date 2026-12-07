# VEML7700: lichtsterktemeter (los)

Een losse luxmeter met de VEML7700 en een eigen dashboard. Daarmee hebben we de sensor getest en vergeleken met een **geijkte luxmeter: de waarden klopten**. In de [testbank](../../testbank/README.md) zit dezelfde code, samen met de andere sensoren.

## Bestanden
| Bestand | Waar | Wat |
|---|---|---|
| `main.py` | ESP32 | Meet en kiest zelf het bereik; stuurt JSON naar het dashboard |
| `veml7700.py` | ESP32 | Driver (I2C-adres 0x10) |
| `dashboard.html` | pc | Openen in Chrome of Edge (Web Serial): live lux, min/max, grafiek, CSV-export |

## Aansluiten
| VEML7700 | ESP32 |
|---|---|
| VIN | 3V3 |
| GND | GND |
| SDA | GPIO 21 |
| SCL | GPIO 22 |

Sluit niet tegelijk een VEML6040 aan: die heeft ook adres 0x10.

## Gebruik
1. Zet `main.py` en `veml7700.py` op de ESP32 met Thonny. Sluit Thonny daarna, of klik op Stop.
2. Open `dashboard.html`, klik op **Verbinden** en daarna op **Start**.

Commando's: `START`, `STOP`, `RESET` (max/min wissen), `AUTO`, `BEREIK 0..8`.

## Code
Driver gebruiken:
```python
from machine import SoftI2C, Pin
from veml7700 import VEML7700

i2c = SoftI2C(sda=Pin(21), scl=Pin(22), freq=100000)
s = VEML7700(i2c, gain=0.125, integration_ms=100)
als, white = s.read_raw()
print(s.lux(als), "lux")
```

Automatisch meetbereik: 9 combinaties van gain en integratietijd, van fel licht naar donker.
```python
BEREIKEN = [(0.125, 25), (0.125, 50), (0.125, 100), (0.25, 100),
            (1, 100), (2, 100), (2, 200), (2, 400), (2, 800)]
OMHOOG_ONDER = 500       # ruwe waarde lager -> gevoeliger bereik
OMLAAG_BOVEN = 50000     # ruwe waarde hoger -> minder gevoelig bereik
```

Na elke wissel gooit de code de eerste meting weg, want die is nog met de oude instelling gemaakt. Boven 1000 lux past de driver de correctie voor niet-lineariteit uit de Vishay application note toe.
