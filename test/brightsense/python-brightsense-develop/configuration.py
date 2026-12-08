class Configuration:
    DEFAULT_CHANNEL = 0
    DEFAULT_SSID = 'IoT' #'BrightLinQ'
    DEFAULT_SSID_PASSWORD = 'InternetOfThings'  # niet op GitHub zetten #'brightlinq'

    DEFAULT_MQTT_SERVER = '192.168.3.107' # 'brightlinq.local'
    DEFAULT_MQTT_USERNAME = ''
    DEFAULT_MQTT_PASSWORD = ''

    BOARD_CONTROL_RGB_3 = 'CONTROL_RGB_3'
    BOARD_NO_IO = 'NO_IO_1'
    
    BOARD_SENSE_VEML7700_1 = 'SENSE_VEML7700_1' # ambient light (lux)
    BOARD_SENSE_BH1750_1 = 'SENSE_BH1750_1' # lichtintensiteit (lux)
    BOARD_SENSE_AS7341_1 = 'SENSE_AS7341_1' # multi-spectral sensor (rgb)
    BOARD_SENSE_TCS34725_1 = 'SENSE_TCS34725_1'# RGB (rgb)

    BOARD_PROTOTYPE_SETUP_1 = 'FRANKEN_STEIN_1' # PROTOTYPE SETUP: AS7341 + BH1750

    # SELECT ON WHICH TYPE OF BOARD THE SOFTWARE IS USED
    BOARD_TYPE = BOARD_PROTOTYPE_SETUP_1

    FRAMEWORK_VERSION = '0.0.1-beta'

    def __init__(self):
        self._control_rgb_3 = {
            'name': 'Control 3 RGB LEDs',
            'type': self.BOARD_CONTROL_RGB_3,
            'wlan': {
                'ssid': self.DEFAULT_SSID,
                'password': self.DEFAULT_SSID_PASSWORD
            },
            'mqtt': {
                'server': self.DEFAULT_MQTT_SERVER,
                'username': self.DEFAULT_MQTT_USERNAME,
                'password': self.DEFAULT_MQTT_PASSWORD
            },
            'rgb_status_leds': {
                'enabled': True,
                'gpio_status_pin': 16,
                'gpio_error_pin': -1,
            },
            'peripherals': [
                {
                    'type': 'NeoPixelLedModule',
                    'enabled': True,
                    'gpio_pin': 2,
                    'led_count': 3,
                    "channels": [0]
                },
            ],
        }

        # PROTOTYPING SETUP
        self._sense_veml7700_1 = {
            'name': 'VEML7700 Light Sensor',
            'type': self.BOARD_SENSE_VEML7700_1,

            'wlan': {
                'ssid': self.DEFAULT_SSID,
                'password': self.DEFAULT_SSID_PASSWORD
            },

            'mqtt': {
                'server': self.DEFAULT_MQTT_SERVER,
                'username': self.DEFAULT_MQTT_USERNAME,
                'password': self.DEFAULT_MQTT_PASSWORD
            },
            'rgb_status_leds': {
                'enabled': True,
                'gpio_status_pin': 14,
                'gpio_error_pin': 15,
            },
            'peripherals': [
                {
                    'type': 'VEML7700Sensor',
                    'enabled': True,
                    'channels': [0],
                    'i2c': {
                        'sda': 21,
                        'scl': 22,
                        'frequency': 100000,
                        'bus': 0,
                        'address': 0x10
                    },
                    'settings': {
                        'gain': 1,
                        'integration_time': 100,
                    }
                },
            ],
        }
        self._sense_bh1750_1 = {
            'name': 'BH1750 Light Sensor',
            'type': self.BOARD_SENSE_BH1750_1,

            'wlan': {
                'ssid': self.DEFAULT_SSID,
                'password': self.DEFAULT_SSID_PASSWORD
            },

            'mqtt': {
                'server': self.DEFAULT_MQTT_SERVER,
                'username': self.DEFAULT_MQTT_USERNAME,
                'password': self.DEFAULT_MQTT_PASSWORD
            },

            'rgb_status_leds': {
                'enabled': True,
                'gpio_status_pin': 14,
                'gpio_error_pin': 15,
            },

            'peripherals': [
                {
                    'type': 'BH1750Sensor',
                    'enabled': True,
                    'channels': [0],

                    'i2c': {
                        'sda': 21,
                        'scl': 22,
                        'frequency': 100000,
                        'bus': 0,
                        'address': 0x23
                    },

                    'settings': {
                        'measurement_mode': 'CONTINUOUS_HIGH_RES_MODE'
                    }
                },
            ],
        }
        self._sense_as7341_1 = {
            'name': 'AS7341 Spectral Sensor',
            'type': self.BOARD_SENSE_AS7341_1,

            'wlan': {
                'ssid': self.DEFAULT_SSID,
                'password': self.DEFAULT_SSID_PASSWORD
            },

            'mqtt': {
                'server': self.DEFAULT_MQTT_SERVER,
                'username': self.DEFAULT_MQTT_USERNAME,
                'password': self.DEFAULT_MQTT_PASSWORD
            },

            'rgb_status_leds': {
                'enabled': True,
                'gpio_status_pin': 14,
                'gpio_error_pin': 15,
            },

            'peripherals': [
                {
                    'type': 'AS7341Sensor',
                    'enabled': True,
                    'channels': [0],

                    'i2c': {
                        'sda': 21,
                        'scl': 22,
                        'frequency': 100000,
                        'bus': 0,
                        'address': 0x39
                    },

                    'settings': {
                        'atime': 29,
                        'astep': 599,
                        'gain_index': 7,
                        'led_ma': 0
                    }
                },
            ],
        }
        self._sense_tcs34725_1 = {
            'name': 'TCS34725 Color Sensor',
            'type': self.BOARD_SENSE_TCS34725_1,

            'wlan': {
                'ssid': self.DEFAULT_SSID,
                'password': self.DEFAULT_SSID_PASSWORD
            },

            'mqtt': {
                'server': self.DEFAULT_MQTT_SERVER,
                'username': self.DEFAULT_MQTT_USERNAME,
                'password': self.DEFAULT_MQTT_PASSWORD
            },

            'rgb_status_leds': {
                'enabled': True,
                'gpio_status_pin': 14,
                'gpio_error_pin': 15,
            },

            'peripherals': [
                {
                    'type': 'TCS34725Sensor',
                    'enabled': True,
                    'channels': [0],

                    'i2c': {
                        'sda': 21,
                        'scl': 22,
                        'frequency': 100000,
                        'bus': 0,
                        'address': 0x29
                    },

                    'settings': {
                        'integration_ms': 154,
                        'gain': 4
                    }
                },
            ],
        }
        
        # PROTOTYPE SETUP: AS7341 + BH1750
        self._prototype_setup_1 = {
            'name': 'AS7341 + BH1750 Light Sensor Setup',
            'type': self.BOARD_PROTOTYPE_SETUP_1,

            'wlan': {
                'ssid': self.DEFAULT_SSID,
                'password': self.DEFAULT_SSID_PASSWORD
            },

            'mqtt': {
                'server': self.DEFAULT_MQTT_SERVER,
                'username': self.DEFAULT_MQTT_USERNAME,
                'password': self.DEFAULT_MQTT_PASSWORD
            },

            'rgb_status_leds': {
                'enabled': True,
                'gpio_status_pin': 14,
                'gpio_error_pin': 15,
            },

            'peripherals': [
                {
                    # AS7341 multispectral sensor
                    'type': 'AS7341Sensor',
                    'enabled': True,
                    'channels': [0],

                    'i2c': {
                        'sda': 21,
                        'scl': 22,
                        'frequency': 100000,
                        'bus': 0,
                        'address': 0x39
                    },

                    'settings': {
                        'atime': 29,
                        'astep': 599,
                        'gain_index': 7,
                        'led_ma': 0
                    }
                },

                {
                    # BH1750 ambient light sensor
                    'type': 'BH1750Sensor',
                    'enabled': True,
                    'channels': [1],

                    'i2c': {
                        'sda': 21,
                        'scl': 22,
                        'frequency': 100000,
                        'bus': 0,
                        'address': 0x23
                    },

                    'settings': {
                        'measurement_mode': 'CONTINUOUS_HIGH_RES_MODE'
                    }
                },
            ],
        }

        



    def getConfiguration(self):
        print('Using configuration for ' + self.BOARD_TYPE + ' board')
        if self.BOARD_TYPE == self.BOARD_CONTROL_RGB_3:
            return self._control_rgb_3
        elif self.BOARD_TYPE == self.BOARD_SENSE_VEML7700_1:
            return self._sense_veml7700_1
        elif self.BOARD_TYPE == self.BOARD_SENSE_BH1750_1:
            return self._sense_bh1750_1
        elif self.BOARD_TYPE == self.BOARD_SENSE_AS7341_1:
            return self._sense_as7341_1
        elif self.BOARD_TYPE == self.BOARD_SENSE_TCS34725_1:
            return self._sense_tcs34725_1
        elif self.BOARD_TYPE == self.BOARD_PROTOTYPE_SETUP_1:
            return self._prototype_setup_1
        else:
            print('Unknown board type: ' + self.BOARD_TYPE)
            raise Exception('Unknown board type: ' + self.BOARD_TYPE)
    
    def setConfiguration(self, configuration):
        self._configuration = configuration

    configuration = property(getConfiguration, setConfiguration)
