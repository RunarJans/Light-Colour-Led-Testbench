# as7341.py - MicroPython driver voor de AS7341 11-kanaals spectraalsensor (I2C-adres 0x39)
# Gebaseerd op de ams-datasheet en de Adafruit-bibliotheek (SMUX-configuraties).
import time

# Kanalen in volgorde van golflengte (nm)
BANDEN = (415, 445, 480, 515, 555, 590, 630, 680)
GAINS = (0.5, 1, 2, 4, 8, 16, 32, 64, 128, 256, 512)   # AGAIN 0..10

# SMUX: F1-F4 + Clear + NIR naar ADC0..5
_SMUX_LAAG = bytes([0x30, 0x01, 0x00, 0x00, 0x00, 0x42, 0x00, 0x00, 0x50, 0x00,
                    0x00, 0x00, 0x20, 0x04, 0x00, 0x30, 0x01, 0x50, 0x00, 0x06])
# SMUX: F5-F8 + Clear + NIR naar ADC0..5
_SMUX_HOOG = bytes([0x00, 0x00, 0x00, 0x40, 0x02, 0x00, 0x10, 0x03, 0x50, 0x10,
                    0x03, 0x00, 0x00, 0x00, 0x24, 0x00, 0x00, 0x50, 0x00, 0x06])
# SMUX: flickerdetectie naar ADC5
_SMUX_FLICKER = bytes([0x00] * 19 + [0x60])


class AS7341:
    _ENABLE = 0x80
    _ATIME = 0x81
    _ID = 0x92
    _ASTATUS = 0x94
    _CH0 = 0x95
    _STATUS2 = 0xA3
    _CFG0 = 0xA9
    _CFG1 = 0xAA
    _CFG6 = 0xAF
    _ASTEP_L = 0xCA
    _FD_STATUS = 0xDB
    _CONFIG = 0x70          # registerbank 1
    _LED = 0x74             # registerbank 1

    _PON = 0x01
    _SP_EN = 0x02
    _SMUXEN = 0x10
    _FDEN = 0x40

    def __init__(self, i2c, address=0x39, atime=29, astep=599, gain_index=7):
        self.i2c = i2c
        self.addr = address
        if address not in i2c.scan():
            raise OSError("AS7341 niet gevonden op adres 0x%02X - controleer bedrading" % address)
        self.chip_id = (self._r8(self._ID) >> 2) & 0x3F      # verwacht 0x09
        self._w8(self._ENABLE, self._PON)
        time.sleep_ms(5)
        self.set_timing(atime, astep)
        self.set_gain(gain_index)
        self.led(0)

    # ---------- lage-niveau I2C ----------
    def _w8(self, reg, val):
        self.i2c.writeto_mem(self.addr, reg, bytes([val & 0xFF]))

    def _r8(self, reg):
        return self.i2c.readfrom_mem(self.addr, reg, 1)[0]

    def _bank(self, hoog):
        """Registerbank 1 kiezen voor registers 0x60-0x74 (LED)."""
        v = self._r8(self._CFG0)
        self._w8(self._CFG0, (v | 0x10) if hoog else (v & ~0x10))

    # ---------- instellingen ----------
    def set_timing(self, atime, astep):
        """Integratietijd = (ATIME+1) x (ASTEP+1) x 2,78 us."""
        self.atime, self.astep = atime, astep
        self._w8(self._ATIME, atime)
        self.i2c.writeto_mem(self.addr, self._ASTEP_L, bytes([astep & 0xFF, (astep >> 8) & 0xFF]))
        self.tint_ms = (atime + 1) * (astep + 1) * 2.78 / 1000

    def set_gain(self, index):
        index = max(0, min(len(GAINS) - 1, int(index)))
        self._w8(self._CFG1, index)
        self.gain_index = index
        self.gain = GAINS[index]

    def max_count(self):
        return min(65535, (self.atime + 1) * (self.astep + 1))

    def led(self, ma):
        """Witte LED op het Adafruit-bordje: 0 = uit, anders stroom in mA (4..258)."""
        self._bank(True)
        cfg = self._r8(self._CONFIG)
        if ma <= 0:
            self._w8(self._CONFIG, cfg & ~0x08)
            self._w8(self._LED, 0x00)
        else:
            drive = max(0, min(127, int((ma - 4) / 2)))
            self._w8(self._CONFIG, cfg | 0x08)        # LED_SEL: LED via LDR-pin
            self._w8(self._LED, 0x80 | drive)         # LED_ACT + stroom
        self._bank(False)
        self.led_ma = 0 if ma <= 0 else 4 + 2 * max(0, min(127, int((ma - 4) / 2)))

    # ---------- meten ----------
    def _smux(self, config):
        en = self._r8(self._ENABLE)
        self._w8(self._ENABLE, (en & ~(self._SP_EN | self._FDEN)) | self._PON)
        self._w8(self._CFG6, 0x10)                    # SMUX-commando: schrijven vanuit RAM
        self.i2c.writeto_mem(self.addr, 0x00, config)
        self._w8(self._ENABLE, self._PON | self._SMUXEN)
        start = time.ticks_ms()
        while self._r8(self._ENABLE) & self._SMUXEN:  # wachten tot SMUX klaar is
            if time.ticks_diff(time.ticks_ms(), start) > 500:
                raise OSError("AS7341: SMUX timeout")
            time.sleep_ms(1)

    def _meet6(self, config):
        self._smux(config)
        self._w8(self._ENABLE, self._PON | self._SP_EN)
        start = time.ticks_ms()
        limiet = int(self.tint_ms * 3) + 200
        while not (self._r8(self._STATUS2) & 0x40):   # AVALID
            if time.ticks_diff(time.ticks_ms(), start) > limiet:
                raise OSError("AS7341: timeout, geen geldige meting")
            time.sleep_ms(2)
        d = self.i2c.readfrom_mem(self.addr, self._ASTATUS, 13)   # ASTATUS + 6 kanalen
        self._w8(self._ENABLE, self._PON)
        return [d[1 + 2 * i] | (d[2 + 2 * i] << 8) for i in range(6)]

    def read_all(self):
        """Geeft dict met f (lijst F1..F8), clear, nir als ruwe getallen."""
        laag = self._meet6(_SMUX_LAAG)
        hoog = self._meet6(_SMUX_HOOG)
        return {"f": laag[0:4] + hoog[0:4], "clear": laag[4], "nir": laag[5]}

    def basic_counts(self, ruw):
        """Ruwe waarde -> 'basic counts' (onafhankelijk van gain en integratietijd)."""
        return ruw / (self.gain * self.tint_ms)

    def saturated(self, meting):
        mx = max(meting["f"] + [meting["clear"], meting["nir"]])
        return mx >= self.max_count() * 0.95

    def flicker(self):
        """Flickerdetectie: geeft 100, 120, 0 (geen flicker), -1 (verzadigd) of None (onbekend)."""
        self._smux(_SMUX_FLICKER)
        self._w8(self._ENABLE, self._PON | self._SP_EN | self._FDEN)
        time.sleep_ms(600)
        st = self._r8(self._FD_STATUS)
        self._w8(self._ENABLE, self._PON)
        self._w8(self._FD_STATUS, 0x3C)               # statusbits wissen
        if st & 0x10:
            return -1
        if not st & 0x20:
            return None
        if st & 0x01 and st & 0x04:
            return 100
        if st & 0x02 and st & 0x08:
            return 120
        return 0
