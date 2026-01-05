import hid
import time

VENDOR_ID = 1133
PRODUCT_ID = 49743


class G29:
    def __init__(self):
        self.device = None
        self._flash_on = False
        self._last_flash_toggle = 0.0
        self._flash_period_s = 0.15
        self._reconnect_interval_s = 5.0
        self._next_reconnect_attempt = 0.0
        self._last_connect_error_log = 0.0
        self._connect_error_log_period_s = 30.0
        
    def connect(self):
        try:
            self.device = hid.Device(VENDOR_ID, PRODUCT_ID)
        except hid.HIDException:
            self.device = None
            now = time.monotonic()
            self._next_reconnect_attempt = now + self._reconnect_interval_s
            if (now - self._last_connect_error_log) >= self._connect_error_log_period_s:
                print("G29 not found (will retry)")
                self._last_connect_error_log = now
            return False
        self._next_reconnect_attempt = 0.0
        return True

    def maybe_reconnect(self) -> bool:
        if self.device is not None:
            return True
        now = time.monotonic()
        if now >= self._next_reconnect_attempt:
            self.connect()
        return self.device is not None
    
    def leds_rpm(self, percent):
        # Attempt reconnection if the wheel isn't available.
        if not self.maybe_reconnect():
            return

        # Only start lighting up on the top half of the RPM range.
        if percent <= 50:
            leds = '0'
            self._flash_on = False
        # Top RPM range: all LEDs on (and flashing)
        elif percent >= 95:
            now = time.monotonic()
            if (now - self._last_flash_toggle) >= self._flash_period_s:
                self._flash_on = not self._flash_on
                self._last_flash_toggle = now
            leds = '11111' if self._flash_on else '0'
        elif percent >= 90:
            leds = '11111'
            self._flash_on = False
        # Progressive lighting from 50% to 85%
        elif percent >= 80:
            leds = '1111'
            self._flash_on = False
        elif percent >= 70:
            leds = '111'
            self._flash_on = False
        elif percent >= 60:
            leds = '11'
            self._flash_on = False
        else:
            leds = '1'
            self._flash_on = False

        msg = [0xf8, 0x12, int(leds, 2), 0x00, 0x00, 0x00, 0x01]
        device = self.device
        if device is None:
            return
        try:
            device.write(bytes(msg))
        except hid.HIDException:
            # Device disappeared; trigger reconnect attempts.
            self.device = None
            now = time.monotonic()
            self._next_reconnect_attempt = now + self._reconnect_interval_s
        
