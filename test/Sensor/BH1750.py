from machine import Pin, I2C
from time import sleep, sleep_ms

# =====================================
# ESP32 I2C CONFIGURATION
# =====================================

i2c = I2C(
    0,
    scl=Pin(22),
    sda=Pin(21),
    freq=100000
)

## results 3.3V flash gsm
## 18 cm = 870 lux
##

BH1750_ADDR = 0x23

# Check sensor
devices = i2c.scan()
print("I2C devices:", devices)

if BH1750_ADDR not in devices:
    raise Exception("BH1750 sensor not found!")


# =====================================
# BH1750 INITIALIZATION
# =====================================

i2c.writeto(BH1750_ADDR, bytes([0x01]))  # Power ON
sleep_ms(10)


# =====================================
# READ LUX VALUE
# =====================================

def read_lux():
    # One-time high resolution measurement
    i2c.writeto(BH1750_ADDR, bytes([0x20]))

    sleep_ms(180)

    data = i2c.readfrom(BH1750_ADDR, 2)

    raw = (data[0] << 8) | data[1]

    lux = raw / 1.2

    return lux


# =====================================
# MAIN LOOP
# =====================================

while True:
    try:
        lux = read_lux()

        print("Light intensity: {:.2f} lux".format(lux))

    except OSError as e:
        print("Sensor error:", e)

    sleep(1)
