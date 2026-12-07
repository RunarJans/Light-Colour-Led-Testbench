import time
from machine import Pin, I2C
import ujson

from lib.umqttsimple import MQTTClient
from framework.mqttmethods import MQTTMethods
from configuration import Configuration
from lib.as7341 import AS7341

class AS7341Sensor:

    TYPE = "AS7341Sensor"

    DEFAULT_POLLING_INTERVAL = 5
    DEFAULT_POLLING_ENABLED = False

    SLAVE_ADDRESS = 0x39

    _channel: int
    _scl_pin: Pin
    _sda_pin: Pin
    _i2c_bus: int
    _frequency: int
    _address: int
    _i2c: I2C
    _sensor: AS7341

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
        address: int = 0x39,
        atime: int = 29,
        astep: int = 599,
        gain_index: int = 7,
        led_ma: int = 0
    ):

        self._channel = channels[0]

        self._scl_pin = scl_pin
        self._sda_pin = sda_pin

        self._i2c_bus = i2c_bus
        self._frequency = frequency
        self._address = address

        self._atime = atime
        self._astep = astep
        self._gain_index = gain_index
        self._led_ma = led_ma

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

        print("Initializing AS7341 I2C communication")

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
                'AS7341 not found at address ' + hex(self._address)
            )

        print("Setting up AS7341 sensor")

        self._sensor = AS7341(
            self._i2c,
            address=self._address,
            atime=self._atime,
            astep=self._astep,
            gain_index=self._gain_index
        )

        self._sensor.led(self._led_ma)

        print("AS7341 sensor setup done")

        return self

    def add_device(self, device):
        self.device = device
        return self

    # --------------------------------
    # SENSOR OPERATIONS
    # --------------------------------

    def _get_value(self):

        try:

            measurement = self._sensor.read_all()

            saturated = self._sensor.saturated(measurement)

            result = {
                'f': measurement['f'],
                'clear': measurement['clear'],
                'nir': measurement['nir'],
                'gain': self._sensor.gain,
                'gain_index': self._sensor.gain_index,
                'integration_ms': round(self._sensor.tint_ms, 2),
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
                'f': [-1] * 8,
                'clear': -1,
                'nir': -1,
                'gain': -1,
                'gain_index': -1,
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

                print("AS7341 PUSH reply:", result)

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

            print("AS7341 GET reply:", result)
            client.publish(topic, result)

        # DEVICE SET

        elif message_method == MQTTMethods.DEVICE_SET:

            try:

                message_data = message_object.get('data', {})

                interval = message_data.get(
                    'interval',
                    self._interval_in_seconds
                )

                if interval <= 0:
                    raise ValueError(
                        'Polling interval must be greater than 0'
                    )

                self._interval_in_seconds = interval

                self._polling_enabled = message_data.get(
                    'polling',
                    self._polling_enabled
                )

                # Gain instellen

                if 'gain_index' in message_data:

                    gain_index = int(message_data['gain_index'])

                    if not 0 <= gain_index <= 10:
                        raise ValueError(
                            'Gain index must be between 0 and 10'
                        )

                    self._sensor.set_gain(gain_index)

                # Integratietijd instellen

                if 'atime' in message_data or 'astep' in message_data:

                    atime = int(message_data.get(
                        'atime', self._sensor.atime
                    ))

                    astep = int(message_data.get(
                        'astep', self._sensor.astep
                    ))

                    if not 0 <= atime <= 255:
                        raise ValueError('ATIME must be between 0 and 255')

                    if not 0 <= astep <= 65535:
                        raise ValueError('ASTEP must be between 0 and 65535')

                    self._sensor.set_timing(atime, astep)

                # LED instellen

                if 'led_ma' in message_data:

                    led_ma = int(message_data['led_ma'])

                    if led_ma != 0 and not 4 <= led_ma <= 258:
                        raise ValueError(
                            'LED current must be 0 or between 4 and 258 mA'
                        )

                    self._sensor.led(led_ma)

                result = ujson.dumps(
                    self._to_dict(
                        message_client_id,
                        message_method,
                        message_id
                    )
                )

                print("AS7341 SET reply:", result)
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

                print("AS7341 SET error:", result)
                client.publish(topic, result)

        # DEVICE LIST

        elif message_method == MQTTMethods.DEVICE_LIST:
            pass

    # --------------------------------
    # EXTRA SENSOR FUNCTIONS
    # --------------------------------

    def get_flicker(self):

        try:

            result = self._sensor.flicker()

            self._last_status = 200
            self._last_status_message = 'OK'
            self._has_error = False

            return result

        except Exception as e:

            self._last_status = 500
            self._last_status_message = str(e)
            self._has_error = True

            return None

    # --------------------------------
    # STATUS
    # --------------------------------

    def get_status(self):

        return {
            'status': self._last_status,
            'message': self._last_status_message,
            'has_error': self._has_error
        }
