# tcs34725.py - MicroPython driver voor TCS3472x kleursensor
import time
import struct

class TCS34725:
    # Registers
    _CMD      = 0x80
    _CMD_AUTO = 0xA0   # command + auto-increment
    _ENABLE   = 0x00
    _ATIME    = 0x01
    _CONTROL  = 0x0F
    _ID       = 0x12
    _STATUS   = 0x13
    _CDATAL   = 0x14

    _PON = 0x01
    _AEN = 0x02

    _GAINS = {1: 0x00, 4: 0x01, 16: 0x02, 60: 0x03}

    def __init__(self, i2c, address=0x29, integration_ms=154, gain=4):
        self.i2c = i2c
        self.addr = address
        if address not in i2c.scan():
            raise OSError("TCS3472 niet gevonden op adres 0x%02X - controleer bedrading" % address)
        self.chip_id = self._read8(self._ID)
        if self.chip_id not in (0x44, 0x4D):
            print("Waarschuwing: onverwacht chip-ID 0x%02X" % self.chip_id)
        self._atime_ms = 0
        self._gain = 1
        self.integration_time(integration_ms)
        self.set_gain(gain)
        self.enable()

    # ---------- lage-niveau I2C ----------
    def _write8(self, reg, val):
        self.i2c.writeto_mem(self.addr, self._CMD | reg, bytes([val & 0xFF]))

    def _read8(self, reg):
        return self.i2c.readfrom_mem(self.addr, self._CMD | reg, 1)[0]

    # ---------- instellingen ----------
    def enable(self):
        self._write8(self._ENABLE, self._PON)
        time.sleep_ms(3)
        self._write8(self._ENABLE, self._PON | self._AEN)
        time.sleep_ms(int(self._atime_ms) + 5)

    def disable(self):
        self._write8(self._ENABLE, 0x00)

    def integration_time(self, ms=None):
        """Zet integratietijd (2.4 - 614.4 ms). Zonder argument: huidige waarde."""
        if ms is None:
            return self._atime_ms
        atime = int(256 - ms / 2.4)
        atime = max(0, min(255, atime))
        self._write8(self._ATIME, atime)
        self._atime_reg = atime
        self._atime_ms = (256 - atime) * 2.4
        return self._atime_ms

    def set_gain(self, gain):
        """Gain: 1, 4, 16 of 60."""
        if gain not in self._GAINS:
            raise ValueError("gain moet 1, 4, 16 of 60 zijn")
        self._write8(self._CONTROL, self._GAINS[gain])
        self._gain = gain

    def max_count(self):
        return min(65535, (256 - self._atime_reg) * 1024)

    # ---------- uitlezen ----------
    def read_raw(self, timeout_ms=1000):
        """Geeft (clear, red, green, blue) als ruwe getallen."""
        start = time.ticks_ms()
        while not (self._read8(self._STATUS) & 0x01):
            if time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                raise OSError("Timeout: geen geldige meting")
            time.sleep_ms(5)
        data = self.i2c.readfrom_mem(self.addr, self._CMD_AUTO | self._CDATAL, 8)
        c, r, g, b = struct.unpack("<HHHH", data)
        return c, r, g, b

    def saturated(self, c):
        return c >= self.max_count() * 0.95

    def rgb255(self, raw=None):
        """Genormaliseerde RGB-waarden 0-255."""
        c, r, g, b = raw if raw else self.read_raw()
        if c == 0:
            return 0, 0, 0
        return (min(255, int(r / c * 255)),
                min(255, int(g / c * 255)),
                min(255, int(b / c * 255)))

    def lux_cct(self, raw=None):
        """Benadering van lux en kleurtemperatuur (K), volgens AMS DN40."""
        c, r, g, b = raw if raw else self.read_raw()
        if self.saturated(c):
            return None, None
        ir = (r + g + b - c) / 2 if (r + g + b) > c else 0
        r2, g2, b2 = r - ir, g - ir, b - ir
        cpl = (self._atime_ms * self._gain) / 310.0
        lux = (0.136 * r2 + 1.000 * g2 - 0.444 * b2) / cpl
        lux = max(0, lux)
        cct = None
        if r2 > 0:
            cct = 3810 * b2 / r2 + 1391
        return lux, cct