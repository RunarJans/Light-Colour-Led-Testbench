# Sensordata naar Brightsense

Dit document beschrijft welke data elke sensor levert en hoe die als MQTT-bericht naar BrightLinq gaat via het Brightsense-framework. De drivers staan in [code/testbank](../code/testbank/README.md), het framework in [test/brightsense](../test/brightsense/python-brightsense-develop/README.md).

## 1. Hoe het framework data verstuurt

| Wat | Waarde |
|---|---|
| Commando's van de server | topic `<client_id>/cmd` |
| Antwoorden van de ESP32 | topic `<client_id>/rsp` |
| Aanmelden en zoeken | `broadcast/cmd` en `broadcast/rsp` |
| Methodes | `device.get` (één meting op vraag), `device.set` (interval/polling instellen), `device.push` (meting op eigen initiatief, als `polling` aan staat), `device.list` |

Elke module (peripheral) heeft een `channel` en dezelfde vier functies: `setup()`, `main_task()` (pusht elke `interval` seconden als polling aan staat), `handle_message()` (get/set) en `to_device_list()`.

Elk antwoord heeft dezelfde envelop. Alleen `data` hangt af van de sensor:

```json
{
  "client_id": "a1b2c3d4e5f6",
  "method": "device.push",
  "message_id": "NA",
  "epoch": 1733400000,
  "status": 200,
  "message": "OK",
  "data": {
    "type": "VEML7700Module",
    "channel": 0,
    "interval": 5,
    "polling": true,
    "value": { }
  }
}
```

Bij een fout: `status` 500, `message` met de fout, en geen `data`.

Instellen vanaf de server:
```json
{"client_id": "...", "method": "device.set", "message_id": "42", "channel": 0,
 "data": {"interval": 2, "polling": true}}
```

## 2. Welke data elke sensor levert

### VEML7700: lichtsterkte
| Veld | Eenheid | Bereik | Uitleg |
|---|---|---|---|
| `lux` | lux | 0,01 – ±120 000 | Gekalibreerd: vergeleken met een geijkte luxmeter |
| `raw` | telwaarde | 0 – 65535 | ALS-kanaal |
| `white` | telwaarde | 0 – 65535 | Breedbandig kanaal (ook IR) |
| `gain` | × | 0,125 / 0,25 / 1 / 2 | Gekozen door auto-range |
| `it` | ms | 25 – 800 | Integratietijd |
| `sat` | bool | | Verzadigd (raw ≥ 65000): waarde niet te vertrouwen |

Een meting duurt 25–800 ms, afhankelijk van het bereik.

Voorstel voor `value`:
```json
{"lux": 312.45, "raw": 4650, "white": 5210, "gain": 1, "it": 100, "sat": false}
```

### TCS3472: kleur
| Veld | Eenheid | Uitleg |
|---|---|---|
| `raw` | [c, r, g, b] telwaarden 0 – 65535 | Ruwe kanalen; clear = totaal licht |
| `rgb` | [r, g, b] 0 – 255 | sRGB na witkalibratie, dezelfde schaal als HEX-kleuren |
| `hex` | `#rrggbb` | Handig voor een dashboard |
| `lux`, `cct` | lux, K | Benadering volgens AMS DN40 (ongekalibreerd) |
| `gain`, `it` | ×, ms | 1/4/16/60, standaard 154 ms |
| `sat` | bool | Clear ≥ 95 % van het maximum |

Een meting duurt ±154 ms. Zonder witkalibratie zijn `rgb` en `hex` alleen verhoudingen (r/c, g/c, b/c).

Voorstel voor `value`:
```json
{"raw": [12034, 5120, 4210, 2380], "rgb": [255, 180, 120], "hex": "#ffb478",
 "lux": 410.2, "cct": 3120, "gain": 4, "it": 154, "sat": false}
```

### AS7341: spectrum
| Veld | Eenheid | Uitleg |
|---|---|---|
| `f` | 8 telwaarden | Banden 415, 445, 480, 515, 555, 590, 630, 680 nm |
| `clear`, `nir` | telwaarde | Breedband en nabij-infrarood (±910 nm) |
| `bc` | 8 getallen | Basic counts = raw / (gain × ms). Los van de instelling, dus beter om metingen te vergelijken |
| `gain`, `tint` | ×, ms | Gain 0,5 – 512 (auto), integratietijd ±50 ms |
| `flicker` | Hz | 100, 120, 0 (geen) of null. Aparte meting van ±0,6 s, dus niet bij elke push |
| `sat` | bool | |

Een volledige meting duurt ±2 × 50 ms. CIE x,y en kleurtemperatuur uit de AS7341 zijn nog niet gekalibreerd. Stuur daarom de ruwe banden of `bc`, en laat de server rekenen.

Voorstel voor `value`:
```json
{"f": [210, 980, 1430, 1720, 2650, 3010, 3320, 1890], "clear": 9800, "nir": 640,
 "bc": [0.0328, 0.1531, ...], "gain": 128, "tint": 50.0, "flicker": 0, "sat": false}
```

### Servo HXT900 en RGB-led
Dit zijn **actuatoren**, geen sensoren. Ze ontvangen alleen een `device.set`:
```json
{"method": "device.set", "channel": 3, "data": {"angle": 90}}
{"method": "device.set", "channel": 4, "data": {"rgb": [255, 128, 0], "brightness": 50}}
```
Op `device.get` antwoorden ze met hun huidige stand: `{"angle": 90}` of `{"rgb": [...]}`. Voor de RGB-led bestaat al `NeoPixelLedModule` als voorbeeld van een actuator.

## 3. Een module maken met onze driver

Voorbeeld voor de AS7341. Voor de TCS3472 en de VEML7700 is het hetzelfde patroon. Kopieer de envelop-code (`_to_dict`, `main_task`, `handle_message`) uit `framework/veml7700module.py`. Alleen `setup()` en `_get_value()` veranderen:

```python
# framework/as7341module.py
from machine import Pin, SoftI2C
from lib.as7341 import AS7341          # code/testbank/as7341.py naar lib/ kopiëren

class AS7341Module:
    TYPE = "AS7341Module"

    def setup(self):
        self._i2c = SoftI2C(scl=self._scl_pin, sda=self._sda_pin, freq=self._frequency)
        self._as = AS7341(self._i2c, address=self._address)
        return self

    def _get_value(self):
        m = self._as.read_all()
        # auto-gain: zelfde regel als in code/testbank/main.py (AS_HOOG / AS_LAAG)
        mx = max(m["f"] + [m["clear"]]) / self._as.max_count()
        if mx > 0.85 and self._as.gain_index > 0:
            self._as.set_gain(self._as.gain_index - 1)
        elif mx < 0.10 and self._as.gain_index < 10:
            self._as.set_gain(self._as.gain_index + 1)
        return {"f": m["f"], "clear": m["clear"], "nir": m["nir"],
                "bc": [round(self._as.basic_counts(v), 4) for v in m["f"]],
                "gain": self._as.gain, "tint": round(self._as.tint_ms, 1),
                "sat": self._as.saturated(m)}
```

Daarna:
1. In `configuration.py` een bord toevoegen (bv. `SENSE_LAMPTEST_1`) met de drie sensoren als peripherals. Ze staan op dezelfde I2C-pinnen, elk met een eigen `channel` en `address` (TCS 0x29, AS 0x39, VEML 0x10).
2. In `main.py` een `if peripheral['type'] == AS7341Module.TYPE:`-blok toevoegen, net zoals dat voor de VEML7700 er al is.
3. Testen met `device.get` op het juiste channel.

```json
"peripherals": [
  {"type": "VEML7700Module", "enabled": true, "channels": [0], "i2c": {"sda": 21, "scl": 22, "frequency": 100000, "bus": 0, "address": 16}},
  {"type": "RGBSensor",      "enabled": true, "channels": [1], "gpio_pin": 4, "i2c": {"sda": 21, "scl": 22, "frequency": 100000, "bus": 0}},
  {"type": "AS7341Module",   "enabled": true, "channels": [2], "i2c": {"sda": 21, "scl": 22, "frequency": 100000, "bus": 0, "address": 57}}
]
```

## 4. Aandachtspunten in het huidige framework

- **`VEML7700Module` heeft een vaste gain 1 en 100 ms** (`lux = raw * 0.0672`). Daardoor verzadigt hij al bij **±4400 lux**, en onder een Hue-lamp van dichtbij is dat te weinig. De `settings` (gain, integration_time) in `configuration.py` worden niet gebruikt. Oplossing: `lib/veml7700.py` vervangen door onze driver en de auto-range (`LUX_BEREIKEN`) overnemen. Stuur ook `sat` mee.
- **Eén I2C-bus voor drie modules.** Maakt elke module een eigen `I2C(0, ...)` op dezelfde pinnen, dan werkt dat meestal, maar het is netter om één busobject te delen. Doe dit zeker als je `SoftI2C` gebruikt.
- **`main_task` blokkeert** tijdens een meting. AS7341 met flicker-test (0,6 s) of VEML7700 op 800 ms houdt de MQTT-lus even op. Stuur flicker daarom alleen op `device.get` met bv. `"data": {"flicker": true}`, niet bij elke push.
- **De BrightLinq-serverkant** (hoe de server `value` opslaat of toont) hebben we nog niet bekeken. Controleer of hij geneste objecten en lijsten in `value` aanvaardt. Doet hij dat niet, gebruik dan platte velden (`f415`, `f445`, …).
