# veml7700.py - MicroPython driver voor de VEML7700 lichtsensor (lux), I2C-adres 0x10
import time


class VEML7700:
    _CONF = 0x00
    _PSM = 0x03
    _ALS = 0x04
    _WHITE = 0x05
    _ID = 0x07

    # gain -> bits [12:11]
    _GAIN_BITS = {1: 0b00, 2: 0b01, 0.125: 0b10, 0.25: 0b11}
    # integratietijd (ms) -> bits [9:6]
    _IT_BITS = {25: 0b1100, 50: 0b1000, 100: 0b0000,
                200: 0b0001, 400: 0b0010, 800: 0b0011}

    # lux per telwaarde bij gain 2 en 800 ms (Vishay datasheet / application note)
    _MAX_RES = 0.0042

    def __init__(self, i2c, address=0x10, gain=0.125, integration_ms=100):
        self.i2c = i2c
        self.addr = address
        if address not in i2c.scan():
            raise OSError("VEML7700 niet gevonden op adres 0x%02X - controleer bedrading" % address)
        self.chip_id = self._read16(self._ID) & 0xFF      # verwacht 0x81
        self._write16(self._PSM, 0x0000)                   # power saving uit
        self.gain = gain
        self.it = integration_ms
        self.configure(gain, integration_ms, wacht=False)

    # ---------- lage-niveau I2C (16-bit registers, little-endian) ----------
    def _write16(self, reg, waarde):
        self.i2c.writeto_mem(self.addr, reg, bytes([waarde & 0xFF, (waarde >> 8) & 0xFF]))

    def _read16(self, reg):
        d = self.i2c.readfrom_mem(self.addr, reg, 2)
        return d[0] | (d[1] << 8)

    # ---------- instellingen ----------
    def configure(self, gain, integration_ms, wacht=True):
        """gain: 0.125, 0.25, 1 of 2 - integratietijd: 25, 50, 100, 200, 400 of 800 ms.
        wacht=False: niet blokkeren; de aanroeper moet zelf 2x de integratietijd wachten
        voor de eerste geldige meting."""
        if gain not in self._GAIN_BITS:
            raise ValueError("gain moet 0.125, 0.25, 1 of 2 zijn")
        if integration_ms not in self._IT_BITS:
            raise ValueError("integratietijd moet 25, 50, 100, 200, 400 of 800 ms zijn")
        conf = (self._GAIN_BITS[gain] << 11) | (self._IT_BITS[integration_ms] << 6)  # SD=0 -> aan
        self._write16(self._CONF, conf)
        self.gain = gain
        self.it = integration_ms
        if not wacht:
            return
        # eerste meting met de nieuwe instelling laten afronden en weggooien
        time.sleep_ms(integration_ms + 20)
        self.read_raw()
        time.sleep_ms(integration_ms + 20)

    def shutdown(self):
        conf = (self._GAIN_BITS[self.gain] << 11) | (self._IT_BITS[self.it] << 6) | 0x01
        self._write16(self._CONF, conf)

    # ---------- uitlezen ----------
    def read_raw(self):
        """Geeft (als, white) als ruwe 16-bit getallen."""
        return self._read16(self._ALS), self._read16(self._WHITE)

    def resolution(self):
        """Lux per telwaarde bij de huidige gain en integratietijd."""
        return self._MAX_RES * (800 / self.it) * (2 / self.gain)

    def lux(self, als=None):
        if als is None:
            als = self.read_raw()[0]
        l = als * self.resolution()
        if l > 1000:
            # correctie voor de niet-lineariteit bij veel licht (Vishay application note)
            l = (((6.0135e-13 * l - 9.3924e-9) * l + 8.1488e-5) * l + 1.0023) * l
        return l
