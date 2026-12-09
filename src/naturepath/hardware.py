"""Explicit, lazy hardware access for the agreed Grove Base HAT wiring."""
import math
import os
import random
import signal
import threading
import time

DHT_INTERVAL_S = 3
ADC_MAX_RAW = 4095

WIRING = {
    'moisture': {'port': 'A0', 'channel': 0},
    'water': {'port': 'A2', 'channel': 2},
    'environment': {'port': 'D5', 'gpio': 5},
    'buzzer': {'port': 'D16', 'gpio': 16},
    'led_bar': {'port': 'D22', 'data': 22, 'clock': 23},
    'button': {'port': 'D24', 'led': 24, 'input': 25},
    'lcd': {'port': 'I2C', 'address': 0x3E},
    'accelerometer': {'port': 'I2C', 'address': 0x4C},
}


def tilt_degrees(vector, reference=(0, 0, 1)):
    length = math.sqrt(sum(x*x for x in vector))
    ref_length = math.sqrt(sum(x*x for x in reference))
    if not 0.5 < length < 1.5 or ref_length < 0.1:
        raise ValueError('Keep the accelerometer stationary; gravity magnitude is invalid')
    cosine = sum(a*b for a, b in zip(vector, reference)) / (length*ref_length)
    return math.degrees(math.acos(max(-1, min(1, cosine))))


def signed_axis(value):
    if value & 0x40:
        raise ValueError('Accelerometer ALERT bit set; retry required')
    value &= 0x3F
    return value - 64 if value & 0x20 else value


def _new_dht():
    # Blinka imports PulseIn even in bitbang mode. Some Pi builds install
    # a process-wide SIGTERM handler on import. Preserve the owner's handler,
    # including a termination request arriving while the imports are running.
    main_thread = threading.current_thread() is threading.main_thread()
    if main_thread:
        previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
        previous_handler = signal.getsignal(signal.SIGTERM)
    try:
        os.environ['BLINKA_SKIP_DEPENDENCY_CHECK'] = '1'
        import adafruit_dht
        import board
        return adafruit_dht.DHT11(board.D5, use_pulseio=False)
    finally:
        if main_thread:
            try:
                signal.signal(signal.SIGTERM, previous_handler)
            finally:
                signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)


class Hardware:
    """Construct only on explicit user start; no automatic output pulses."""
    mode = 'hardware'

    def __init__(self):
        from smbus2 import SMBus
        self.bus = SMBus(1)
        self.gpio = None
        self.claimed = set()
        self.accel_ready = False
        self.dht = None
        self.env_last = -math.inf
        self.env_result = None
        self.env_error = None
        self.reference = (0, 0, 1)
        self.lcd_ready = False
        self.lcd_lines = None
        self.led_bar_mask = None
        self.buzzer_on = None
        self.button_led_on = None

    def _gpio(self):
        if self.gpio is None:
            import RPi.GPIO as GPIO
            GPIO.setwarnings(False)
            GPIO.setmode(GPIO.BCM)
            self.gpio = GPIO
        return self.gpio

    def _output(self, pin):
        g = self._gpio()
        if pin not in self.claimed:
            g.setup(pin, g.OUT, initial=g.LOW)
            self.claimed.add(pin)
        return g

    def _adc(self, channel):
        def read(register):
            self.bus.write_byte(0x08, register)
            return self.bus.read_word_data(0x08, register)
        raw, mv = read(0x10 + channel), read(0x20 + channel)
        if not 0 <= raw <= ADC_MAX_RAW or not 0 <= mv <= 3600:
            raise ValueError('ADC response outside expected range')
        return {'raw': raw, 'millivolts': mv}

    def _accel(self):
        address = WIRING['accelerometer']['address']
        if not self.accel_ready:
            self.bus.write_byte_data(address, 0x07, 0)  # standby for configuration
            self.bus.write_byte_data(address, 0x08, 2)  # 32 samples/s
            self.bus.write_byte_data(address, 0x07, 1)
            time.sleep(0.05)
            self.accel_ready = True
        for attempt in range(5):
            values = self.bus.read_i2c_block_data(address, 0, 3)
            if not any(x & 0x40 for x in values):
                axes = [signed_axis(x) / 21.33 for x in values]
                return {'x_g': axes[0], 'y_g': axes[1], 'z_g': axes[2],
                        'tilt_deg': tilt_degrees(axes, self.reference)}
            time.sleep(0.01)
        raise ValueError('Accelerometer did not produce a stable valid register read')

    def _environment(self):
        # DHT measurements are slow and must not be polled at the ADC frequency.
        if time.monotonic() - self.env_last < DHT_INTERVAL_S:
            if self.env_result:
                return {**self.env_result, 'cached': True}
            raise RuntimeError(self.env_error or 'DHT11 unavailable; waiting before the next read attempt')
        self.env_last = time.monotonic()
        try:
            if self.dht is None:
                self.dht = _new_dht()
            temperature, humidity = self.dht.temperature, self.dht.humidity
            values = {'temperature_c': temperature, 'humidity_pct': humidity}
            invalid = [key for key, limit in (('temperature_c', 50), ('humidity_pct', 100))
                       if type(values[key]) not in (int, float) or not 0 <= values[key] <= limit]
            if invalid:
                error = 'Missing or out-of-range DHT11 field: ' + ', '.join(invalid)
                if len(invalid) == 2:
                    raise ValueError(error)
                values[invalid[0]] = None
                values.update(ok=False, partial=True, error=error)
        except Exception as exc:
            self.env_result = None
            self.env_error = str(exc)
            raise
        self.env_error = None
        self.env_result = {**values, 'measured_at': time.time()}
        return self.env_result

    def _button(self):
        g = self._gpio()
        pin = WIRING['button']['input']
        if pin not in self.claimed:
            g.setup(pin, g.IN, pull_up_down=g.PUD_UP)
            self.claimed.add(pin)
        return {'pressed': not bool(g.input(pin))}

    def read_button(self):
        try:
            return {'ok': True, **self._button()}
        except Exception as exc:
            return {'ok': False, 'error': f'{type(exc).__name__}: {exc}'}

    def read(self):
        result = {}
        readers = {'moisture': lambda: self._adc(0), 'water': lambda: self._adc(2),
                   'accelerometer': self._accel, 'environment': self._environment,
                   'button': self._button}
        for name, reader in readers.items():
            try:
                reading = reader()
                reading.setdefault('measured_at', time.time())
                result[name] = {'ok': True, **reading}
            except Exception as exc:
                if name == 'accelerometer':
                    self.accel_ready = False
                if name == 'environment':
                    self.env_result = None
                result[name] = {'ok': False, 'error': f'{type(exc).__name__}: {exc}'}
        return result

    def _bar(self, mask):
        """MY9221 serial frame: command, twelve channels, four-pulse latch."""
        g = self._output(22)
        self._output(23)
        level = False
        words = [0] + [255 if mask & (1 << i) else 0 for i in range(12)]
        for word in words:
            for bit in range(15, -1, -1):
                g.output(22, bool(word & (1 << bit)))
                g.output(23, level)
                level = not level
        g.output(22, False)
        g.output(23, True)
        g.output(23, False)
        g.output(23, True)
        g.output(23, False)
        time.sleep(0.0003)
        for _ in range(4):
            g.output(22, True)
            g.output(22, False)
        g.output(23, True)
        g.output(23, False)

    def set_led_bar(self, mask):
        value = int(mask) & 0x3FF
        if value == self.led_bar_mask:
            return
        self._bar(value)
        self.led_bar_mask = value

    def set_buzzer(self, on):
        state = bool(on)
        if state == self.buzzer_on:
            return
        pin = WIRING['buzzer']['gpio']
        g = self._output(pin)
        g.output(pin, state)
        self.buzzer_on = state

    def set_button_led(self, on):
        state = bool(on)
        if state == self.button_led_on:
            return
        pin = WIRING['button']['led']
        g = self._output(pin)
        g.output(pin, state)
        self.button_led_on = state

    def set_lcd(self, line1, line2=''):
        address = WIRING['lcd']['address']
        if not self.lcd_ready:
            for command in (0x02, 0x0C, 0x28, 0x01):
                self.bus.write_byte_data(address, 0x80, command)
                time.sleep(0.05)
            self.lcd_ready = True
        formatted = (
            str(line1 or '')[:16].ljust(16),
            str(line2 or '')[:16].ljust(16),
        )
        if formatted == self.lcd_lines:
            return
        self.lcd_lines = None  # A partial I2C write invalidates the previous frame.
        for command, message in ((0x80, formatted[0]), (0xC0, formatted[1])):
            self.bus.write_byte_data(address, 0x80, command)
            for char in message:
                self.bus.write_byte_data(address, 0x40, ord(char))
        self.lcd_lines = formatted

    def test_output(self, name):
        if name in ('buzzer', 'button_led'):
            pin = 16 if name == 'buzzer' else 24
            g = self._output(pin)
            try:
                g.output(pin, True)
                time.sleep(0.15 if name == 'buzzer' else 0.8)
            finally:
                g.output(pin, False)
                if name == 'buzzer':
                    self.buzzer_on = False
                else:
                    self.button_led_on = False
        elif name == 'led_bar':
            try:
                for mask in (1, 2, 0x3FC):
                    self._bar(mask)
                    time.sleep(0.6)
            finally:
                self._bar(0)
                self.led_bar_mask = 0
        elif name == 'lcd':
            address = WIRING['lcd']['address']
            for command in (0x02, 0x0C, 0x28, 0x01):
                self.bus.write_byte_data(address, 0x80, command)
                time.sleep(0.1)
            for command, message in ((0x80, 'NaturePath'), (0xC0, 'LCD test OK?')):
                self.bus.write_byte_data(address, 0x80, command)
                for char in message:
                    self.bus.write_byte_data(address, 0x40, ord(char))
            self.lcd_ready = True
            self.lcd_lines = ('NaturePath'.ljust(16), 'LCD test OK?'.ljust(16))
        else:
            raise ValueError('Unknown actuator')

    def close(self):
        errors = []
        if self.dht:
            try:
                self.dht.exit()
            except Exception as exc:
                errors.append(str(exc))
        if getattr(self, 'lcd_ready', False):
            try:
                self.set_lcd('', '')
            except Exception as exc:
                errors.append(str(exc))
        if self.gpio:
            if 22 in self.claimed or 23 in self.claimed:
                try:
                    self._bar(0)
                    self.led_bar_mask = 0
                except Exception as exc:
                    errors.append(str(exc))
            for pin in (16, 24, 22, 23):
                if pin in self.claimed:
                    try:
                        self.gpio.output(pin, False)
                    except Exception as exc:
                        errors.append(str(exc))
            if self.claimed:
                try:
                    self.gpio.cleanup(list(self.claimed))
                except Exception as exc:
                    errors.append(str(exc))
        try:
            self.bus.close()
        except Exception as exc:
            errors.append(str(exc))
        if errors:
            raise RuntimeError('; '.join(errors))


class SimulatedHardware:
    """Only selected by the explicit --simulate CLI flag. Never a fallback."""
    mode = 'simulation'

    def __init__(self):
        self.reference = (0, 0, 1)
        self.levels = {'moisture': 1600, 'water': 3500, 'angle': 0}
        self.button_pressed = False
        self.lcd_lines = ('', '')
        self.led_bar_mask = 0
        self.buzzer_on = False
        self.button_led_on = False
        self.closed = False
        self.events = []

    def read_button(self):
        return {'ok': True, 'pressed': bool(self.button_pressed)}

    def read(self):
        result = {name: {'ok': True, 'raw': round(self.levels[name] + random.uniform(-8, 8)),
                         'millivolts': round(self.levels[name] * 3300 / ADC_MAX_RAW)}
                  for name in ('moisture', 'water')}
        angle = math.radians(self.levels['angle'])
        vector = (math.sin(angle), 0, math.cos(angle))
        result['accelerometer'] = {'ok': True, 'x_g': vector[0], 'y_g': 0,
                                  'z_g': vector[2], 'tilt_deg': tilt_degrees(vector, self.reference)}
        result['environment'] = {'ok': True, 'temperature_c': 22, 'humidity_pct': 55,
                                 'measured_at': time.time()}
        result['button'] = self.read_button()
        for reading in result.values():
            reading.setdefault('measured_at', time.time())
        return result

    def set_led_bar(self, mask):
        value = int(mask) & 0x3FF
        if value != self.led_bar_mask:
            self.led_bar_mask = value

    def set_buzzer(self, on):
        self.buzzer_on = bool(on)

    def set_button_led(self, on):
        self.button_led_on = bool(on)

    def set_lcd(self, line1, line2=''):
        self.lcd_lines = tuple(str(line or '')[:16].ljust(16)
                               for line in (line1, line2))

    def test_output(self, name):
        time.sleep(0.05)

    def close(self):
        self.set_buzzer(False)
        self.set_button_led(False)
        self.set_led_bar(0)
        self.set_lcd('', '')
        self.closed = True
