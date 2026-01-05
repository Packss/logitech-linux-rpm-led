import os
import socket
import struct

# BeamNG.drive OutGauge (LFS-compatible) packet.
# The user request only needs RPM, but we unpack the full struct to keep offsets correct.
# Struct (base, without optional id):
#   unsigned time; char car[4]; unsigned short flags; char gear; char plid;
#   float speed; float rpm; float maxrpm; float turbo; float engTemp; float fuel;
#   float oilPressure; float oilTemp;
#   unsigned dashLights; unsigned showLights;
#   float throttle; float brake; float clutch;
#   char display1[16]; char display2[16];
# Optional: int id

BUFFER_SIZE = 2048

_OUTGAUGE_BASE_FMT_V2 = "<I4sHbb8fII3f16s16s"  # includes maxrpm after rpm
_OUTGAUGE_BASE_SIZE_V2 = struct.calcsize(_OUTGAUGE_BASE_FMT_V2)

_OUTGAUGE_WITH_ID_FMT_V2 = _OUTGAUGE_BASE_FMT_V2 + "i"
_OUTGAUGE_WITH_ID_SIZE_V2 = struct.calcsize(_OUTGAUGE_WITH_ID_FMT_V2)

# Backward-compatible (older packets without maxrpm)
_OUTGAUGE_BASE_FMT_V1 = "<I4sHbb7fII3f16s16s"
_OUTGAUGE_BASE_SIZE_V1 = struct.calcsize(_OUTGAUGE_BASE_FMT_V1)

_OUTGAUGE_WITH_ID_FMT_V1 = _OUTGAUGE_BASE_FMT_V1 + "i"
_OUTGAUGE_WITH_ID_SIZE_V1 = struct.calcsize(_OUTGAUGE_WITH_ID_FMT_V1)

# Indexes inside the unpacked tuple
# Layout: time(0), car(1), flags(2), gear(3), plid(4), speed(5), rpm(6), ...
_RPM_INDEX = 6
_MAX_RPM_INDEX_V2 = 7


class BeamNGDrive:
    def __init__(self):
        self.ip = "0.0.0.0"
        self.port = 20777

        # Default max RPM fallback (if packet doesn't provide maxrpm).
        self.max_rpm = float(os.getenv("BEAMNG_MAX_RPM", "8000"))

    def connect(self):
        udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_socket.bind((self.ip, self.port))
        return udp_socket

    def read_data(self, udp_socket):
        data, _addr = udp_socket.recvfrom(BUFFER_SIZE)
        return data

    def parse_rpm(self, data: bytes) -> float:
        rpm, _max_rpm = self.parse_rpm_and_maxrpm(data)
        return rpm

    def parse_rpm_and_maxrpm(self, data: bytes) -> tuple[float, float]:
        # Prefer v2 (has maxrpm)
        if len(data) >= _OUTGAUGE_WITH_ID_SIZE_V2:
            values = struct.unpack(_OUTGAUGE_WITH_ID_FMT_V2, data[:_OUTGAUGE_WITH_ID_SIZE_V2])
            return float(values[_RPM_INDEX]), float(values[_MAX_RPM_INDEX_V2])

        if len(data) >= _OUTGAUGE_BASE_SIZE_V2:
            values = struct.unpack(_OUTGAUGE_BASE_FMT_V2, data[:_OUTGAUGE_BASE_SIZE_V2])
            return float(values[_RPM_INDEX]), float(values[_MAX_RPM_INDEX_V2])

        # Fallback v1 (no maxrpm)
        if len(data) >= _OUTGAUGE_WITH_ID_SIZE_V1:
            values = struct.unpack(_OUTGAUGE_WITH_ID_FMT_V1, data[:_OUTGAUGE_WITH_ID_SIZE_V1])
            return float(values[_RPM_INDEX]), 0.0

        if len(data) >= _OUTGAUGE_BASE_SIZE_V1:
            values = struct.unpack(_OUTGAUGE_BASE_FMT_V1, data[:_OUTGAUGE_BASE_SIZE_V1])
            return float(values[_RPM_INDEX]), 0.0

        return 0.0, 0.0

    def get_rpm_percent(self, data: bytes, prev_value: int) -> int:
        rpm, packet_max_rpm = self.parse_rpm_and_maxrpm(data)
        max_rpm = packet_max_rpm if packet_max_rpm > 0 else self.max_rpm

        if rpm <= 0 or max_rpm <= 0:
            return prev_value

        percent = int((rpm / max_rpm) * 100)
        if percent < 0:
            return 0
        if percent > 100:
            return 100
        return percent
