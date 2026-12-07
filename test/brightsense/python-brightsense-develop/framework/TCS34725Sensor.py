import time
from machine import Pin, I2C
import ujson

from lib.umqttsimple import MQTTClient
from framework.mqttmethods import MQTTMethods
from configuration import Configuration
from lib.tcs34725 import TCS34725

class TCS34725Sensor:

    TYPE = "TCS34725Sensor"

    DEFAULT_POLLING_INTERVAL = 5
    DEFAULT_POLLING_ENABLED = False

    SLAVE_ADDRESS = 0x29

    _channel: int
    _scl_pin: Pin
    _sda_pin: Pin
    _i2c_bus: int
    _frequency: int
    _address: int
    _i2c: I2C
    _sensor: TCS34725

    _interval_in_seconds: int
    _polling_enabled: bool

    _last_message = 0

    _last_status: int
    _last_status_message: str
    _has_error: bool

    def __init__(
        self,
        channels: list[int],
        scl_pin: Pin,
        sda_pin: Pin,
        i2c_bus: int = 0,
        frequency: int = 100000,
        address: int = 0x29,
        integration_ms: int = 154,
        gain: int = 4
    ):

        self._channel = channels[0]

        self._scl_pin = scl_pin
        self._sda_pin = sda_pin

        self._i2c_bus = i2c_bus
        self._frequency = frequency
        self._address = address

        self._integration_ms = integration_ms
        self._gain = gain

        self._last_status = 200
        self._last_status_message = 'OK'
        self._has_error = False

        self._interval_in_seconds = self.DEFAULT_POLLING_INTERVAL
        self._polling_enabled = self.DEFAULT_POLLING_ENABLED

    def __str__(self):
        return 'Type: ' + self.TYPE + ', channel: ' + str(self._channel)

    # --------------------------------
    # SETUP
    # --------------------------------

    def setup(self):

        print("Initializing TCS34725 I2C communication")

        self._i2c = I2C(
            self._i2c_bus,
            scl=self._scl_pin,
            sda=self._sda_pin,
            freq=self._frequency
        )

        devices = self._i2c.scan()

        print("I2C devices found:", devices)

        if self._address not in devices:
            raise Exception(
                'TCS34725 not found at address ' + hex(self._address)
            )

        print("Setting up TCS34725 sensor")

        self._sensor = TCS34725(
            self._i2c,
            address=self._address,
            integration_ms=self._integration_ms,
            gain=self._gain
        )

        print(
            "TCS34725 initialized. Chip ID:",
            hex(self._sensor.chip_id)
        )

        print("TCS34725 sensor setup done")

        return self

    def add_device(self, device):
        self.device = device
        return self

    # --------------------------------
    # SENSOR OPERATIONS
    # --------------------------------

    def _get_value(self):

        try:

            # Eén meting uitlezen en voor alle berekeningen hergebruiken

            raw = self._sensor.read_raw()

            clear, red, green, blue = raw

            rgb = self._sensor.rgb255(raw)

            lux, cct = self._sensor.lux_cct(raw)

            saturated = self._sensor.saturated(clear)

            result = {
                'raw': {
                    'clear': clear,
                    'red': red,
                    'green': green,
                    'blue': blue
                },

                'rgb': {
                    'red': rgb[0],
                    'green': rgb[1],
                    'blue': rgb[2]
                },

                'lux': round(lux, 2) if lux is not None else None,

                'cct': round(cct, 2) if cct is not None else None,

                'gain': self._sensor._gain,

                'integration_ms': round(
                    self._sensor.integration_time(), 2
                ),

                'saturated': saturated
            }

            self._last_status = 200
            self._last_status_message = 'OK'
            self._has_error = False

            return result

        except Exception as e:

            self._last_status = 500
            self._last_status_message = str(e)
            self._has_error = True

            return {
                'raw': {
                    'clear': -1,
                    'red': -1,
                    'green': -1,
                    'blue': -1
                },

                'rgb': {
                    'red': -1,
                    'green': -1,
                    'blue': -1
                },

                'lux': -1,
                'cct': -1,
                'gain': -1,
                'integration_ms': -1,
                'saturated': False
            }

    # --------------------------------
    # FRAMEWORK / MQTT
    # --------------------------------

    def _to_class_dict(self):

        return {
            'type': self.TYPE,
            'channel': self._channel,
            'value': self._get_value(),
            'interval': self._interval_in_seconds,
            'polling': self._polling_enabled
        }

    def to_device_list(self):
        return self._to_class_dict()

    def _to_dict(self, client_id, method, message_id):

        return {
            'client_id': client_id,
            'method': method,
            'message_id': message_id,
            'data': self._to_class_dict(),
            'epoch': time.time(),
            'status': self._last_status,
            'message': self._last_status_message
        }

    def _to_error_dict(self, client_id, method, message_id):

        return {
            'client_id': client_id,
            'method': method,
            'message_id': message_id,
            'epoch': time.time(),
            'status': self._last_status,
            'message': self._last_status_message
        }

    # --------------------------------
    # MAIN TASK
    # --------------------------------

    def main_task(
        self,
        topic: str,
        client: MQTTClient,
        client_id: str
    ):

        if (time.time() - self._last_message) > self._interval_in_seconds:

            if self._polling_enabled:

                result = ujson.dumps(
                    self._to_dict(
                        client_id,
                        MQTTMethods.DEVICE_PUSH,
                        'NA'
                    )
                )

                print("TCS34725 PUSH reply:", result)

                client.publish(topic, result)

            self._last_message = time.time()

    # --------------------------------
    # MQTT MESSAGE HANDLING
    # --------------------------------

    def handle_message(
        self,
        message_object: dict,
        topic: str,
        client: MQTTClient
    ):

        message_method = message_object['method']
        message_id = message_object['message_id']

        message_channel = message_object.get(
            'channel',
            Configuration.DEFAULT_CHANNEL
        )

        message_client_id = message_object['client_id']

        if message_channel != self._channel:
            return

        print(
            'This message "' + message_method +
            '" is for the ' + self.TYPE +
            ' on channel ' + str(self._channel)
        )

        # DEVICE GET

        if message_method == MQTTMethods.DEVICE_GET:

            result = ujson.dumps(
                self._to_dict(
                    message_client_id,
                    message_method,
                    message_id
                )
            )

            print("TCS34725 GET reply:", result)
            client.publish(topic, result)

        # DEVICE SET

        elif message_method == MQTTMethods.DEVICE_SET:

            try:

                message_data = message_object.get('data', {})

                # Polling interval

                interval = message_data.get(
                    'interval',
                    self._interval_in_seconds
                )

                if interval <= 0:
                    raise ValueError(
                        'Polling interval must be greater than 0'
                    )

                self._interval_in_seconds = interval

                # Polling enabled

                self._polling_enabled = message_data.get(
                    'polling',
                    self._polling_enabled
                )

                # Gain instellen

                if 'gain' in message_data:

                    gain = int(message_data['gain'])

                    if gain not in (1, 4, 16, 60):
                        raise ValueError(
                            'Gain must be 1, 4, 16 or 60'
                        )

                    self._sensor.set_gain(gain)

                # Integratietijd instellen

                if 'integration_ms' in message_data:

                    integration_ms = float(
                        message_data['integration_ms']
                    )

                    if not 2.4 <= integration_ms <= 614.4:
                        raise ValueError(
                            'Integration time must be between 2.4 and 614.4 ms'
                        )

                    self._sensor.integration_time(integration_ms)

                    # Sensor opnieuw activeren met nieuwe integratietijd

                    self._sensor.enable()

                result = ujson.dumps(
                    self._to_dict(
                        message_client_id,
                        message_method,
                        message_id
                    )
                )

                print("TCS34725 SET reply:", result)
                client.publish(topic, result)

            except Exception as e:

                self._last_status = 500
                self._last_status_message = str(e)
                self._has_error = True

                result = ujson.dumps(
                    self._to_error_dict(
                        message_client_id,
                        message_method,
                        message_id
                    )
                )

                print("TCS34725 SET error:", result)
                client.publish(topic, result)

        # DEVICE LIST

        elif message_method == MQTTMethods.DEVICE_LIST:
            pass

    # --------------------------------
    # STATUS
    # --------------------------------

    def get_status(self):

        return {
            'status': self._last_status,
            'message': self._last_status_message,
            'has_error': self._has_error
        }
