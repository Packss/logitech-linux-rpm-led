import os
import socket
import struct

# BeamNG.drive OutGauge (LFS-compatible) packet.
# The user request only needs RPM, but we unpack the full struct to keep offsets correct.
# Struct (base, without optional id):
#   unsigned time; char car[4]; unsigned short flags; char gear; char plid;
#   float speed; float rpm; float turbo; float engTemp; float fuel;
#   float oilPressure; float oilTemp;
#   unsigned dashLights; unsigned showLights;
#   float throttle; float brake; float clutch;
#   char display1[16]; char display2[16];
# Optional: int id

BUFFER_SIZE = 2048

_OUTGAUGE_BASE_FMT = "<I4sHbb7fII3f16s16s"
_OUTGAUGE_BASE_SIZE = struct.calcsize(_OUTGAUGE_BASE_FMT)

_OUTGAUGE_WITH_ID_FMT = _OUTGAUGE_BASE_FMT + "i"
_OUTGAUGE_WITH_ID_SIZE = struct.calcsize(_OUTGAUGE_WITH_ID_FMT)

# Index of RPM inside the unpacked tuple for _OUTGAUGE_BASE_FMT
# Layout: time(0), car(1), flags(2), gear(3), plid(4), speed(5), rpm(6), ...
_RPM_INDEX = 6


class BeamNGDrive:
    def __init__(self):
        self.ip = "0.0.0.0"
        self.port = 20777

        # OutGauge does not provide max RPM in this packet.
        # Allow overriding for LED percent calculation.
        self.max_rpm = float(os.getenv("BEAMNG_MAX_RPM", "8000"))

    def connect(self):
        udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_socket.bind((self.ip, self.port))
        return udp_socket

    def read_data(self, udp_socket):
        data, _addr = udp_socket.recvfrom(BUFFER_SIZE)
        return data

    def parse_rpm(self, data: bytes) -> float:
        if len(data) >= _OUTGAUGE_WITH_ID_SIZE:
            values = struct.unpack(_OUTGAUGE_WITH_ID_FMT, data[:_OUTGAUGE_WITH_ID_SIZE])
            return float(values[_RPM_INDEX])

        if len(data) >= _OUTGAUGE_BASE_SIZE:
            values = struct.unpack(_OUTGAUGE_BASE_FMT, data[:_OUTGAUGE_BASE_SIZE])
            return float(values[_RPM_INDEX])

        return 0.0

    def get_rpm_percent(self, data: bytes, prev_value: int) -> int:
        rpm = self.parse_rpm(data)
        if rpm <= 0 or self.max_rpm <= 0:
            return prev_value

        percent = int((rpm / self.max_rpm) * 100)
        if percent < 0:
            return 0
        if percent > 100:
            return 100
        return percent
