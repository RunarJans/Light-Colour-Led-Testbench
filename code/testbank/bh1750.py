# bh1750.py - MicroPython driver voor de BH1750 lichtsensor (I2C-adres 0x23 of 0x5C)
import time


class BH1750:
    _POWER_ON = 0x01
    _RESET = 0x07
    _CONT_H = 0x10      # continu, 1 lx resolutie, tot ±54 600 lx
    _CONT_H2 = 0x11     # continu, 0,5 lx resolutie, tot ±27 300 lx

    def __init__(self, i2c, address=0x23):
        self.i2c = i2c
        self.addr = address
        if address not in i2c.scan():
            raise OSError("BH1750 niet gevonden op adres 0x%02X" % address)
        self._cmd(self._POWER_ON)
        self._cmd(self._RESET)
        self.modus = None
        self.set_modus(2)

    def _cmd(self, c):
        self.i2c.writeto(self.addr, bytes([c]))

    def set_modus(self, modus):
        """modus 1: 1 lx stappen (fel licht), modus 2: 0,5 lx stappen (weinig licht)."""
        if modus == self.modus:
            return
        self._cmd(self._CONT_H if modus == 1 else self._CONT_H2)
        self.modus = modus
        time.sleep_ms(180)      # eerste meting duurt max. 180 ms

    def read_raw(self):
        d = self.i2c.readfrom(self.addr, 2)
        return (d[0] << 8) | d[1]

    def lux(self, raw=None):
        if raw is None:
            raw = self.read_raw()
        lx = raw / 1.2
        return lx / 2 if self.modus == 2 else lx

    def meet(self):
        """Meet en schakelt automatisch tussen modus 1 en 2. Geeft (lux, raw, verzadigd)."""
        raw = self.read_raw()
        lx = self.lux(raw)
        sat = raw >= 65535
        if self.modus == 2 and raw > 60000:
            self.set_modus(1)
        elif self.modus == 1 and lx < 20000:
            self.set_modus(2)
        return lx, raw, sat
