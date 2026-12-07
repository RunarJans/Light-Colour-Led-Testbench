# veml6040.py - MicroPython driver voor de VEML6040 RGBW-lichtsensor (I2C-adres 0x10)
import time


class VEML6040:
    _CONF = 0x00
    _R = 0x08
    _G = 0x09
    _B = 0x0A
    _W = 0x0B

    # integratietijd (ms) -> bits IT[6:4]
    _IT = {40: 0, 80: 1, 160: 2, 320: 3, 640: 4, 1280: 5}
    # lux per telwaarde van het groene kanaal (datasheet / application note)
    _LUX = {40: 0.25168, 80: 0.12584, 160: 0.06292,
            320: 0.03146, 640: 0.01573, 1280: 0.007865}

    def __init__(self, i2c, address=0x10, integration_ms=160):
        self.i2c = i2c
        self.addr = address
        if address not in i2c.scan():
            raise OSError("VEML6040 niet gevonden op adres 0x%02X - controleer bedrading" % address)
        self.it = 0
        self.set_integration(integration_ms)

    # ---------- lage-niveau I2C (16-bit registers, little-endian) ----------
    def _write_conf(self, waarde):
        self.i2c.writeto_mem(self.addr, self._CONF, bytes([waarde & 0xFF, 0x00]))

    def _read16(self, reg):
        d = self.i2c.readfrom_mem(self.addr, reg, 2)
        return d[0] | (d[1] << 8)

    # ---------- instellingen ----------
    def set_integration(self, ms):
        """Integratietijd: 40, 80, 160, 320, 640 of 1280 ms."""
        if ms not in self._IT:
            raise ValueError("integratietijd moet 40, 80, 160, 320, 640 of 1280 ms zijn")
        # SD=0 (aan), AF=0 (automatisch meten), TRIG=0
        self._write_conf(self._IT[ms] << 4)
        self.it = ms
        time.sleep_ms(ms + 20)   # eerste meting laten afronden

    def shutdown(self):
        self._write_conf((self._IT[self.it] << 4) | 0x01)

    # ---------- uitlezen ----------
    def read_raw(self):
        """Geeft (rood, groen, blauw, wit) als ruwe 16-bit getallen."""
        return (self._read16(self._R), self._read16(self._G),
                self._read16(self._B), self._read16(self._W))

    def saturated(self, raw):
        return max(raw) >= 65535 * 0.95

    def lux(self, g):
        return g * self._LUX[self.it]

    def cct(self, r, g, b):
        """Kleurtemperatuur (K) volgens de Vishay application note."""
        if g == 0:
            return None
        ccti = (r - b) / g + 0.5
        if ccti <= 0:
            return None
        return 4278.6 * (ccti ** -1.2455)
