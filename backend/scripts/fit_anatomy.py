"""Read a FIT file by hand, byte by byte, to see its real structure.

Educational script: no FIT library, only the specification.
Usage: uv run python scripts/fit_anatomy.py data/raw/garmin/fit/<id>.fit
"""

import struct
import sys
from pathlib import Path

# Global message numbers (FIT profile) for the messages we care about
GLOBAL_NAMES = {
    0: "file_id",
    12: "sport",
    18: "session",
    19: "lap",
    20: "record",
    21: "event",
    23: "device_info",
    34: "activity",
    49: "file_creator",
}
MAX_LINES = 30  # how many messages to print in detail

data = Path(sys.argv[1]).read_bytes()

# --- 1. Header -------------------------------------------------------------------
header_size = data[0]
protocol, profile, data_size = struct.unpack("<BHI", data[1:8])  # little-endian
print(f"File: {len(data)} bytes")
print(
    f"Header: {header_size} bytes | protocol {protocol} | profile {profile} | "
    f"data {data_size} bytes | signature {data[8:12]}\n"
)

# --- 2. Messages ----------------------------------------------------------------
pos = header_size
end = header_size + data_size
definitions: dict[int, tuple[int, int]] = {}  # local type -> (global number, data size)
counts: dict[str, int] = {}
printed = 0

while pos < end:
    start = pos
    record_header = data[pos]
    pos += 1

    if record_header & 0x80:
        # Compressed timestamp header: a data message, local type on bits 5-6
        local = (record_header >> 5) & 0x03
        kind = "DATA*"
    elif record_header & 0x40:
        # Definition message: describes the layout of the next data messages
        local = record_header & 0x0F
        has_dev_fields = bool(record_header & 0x20)
        endian = ">" if data[pos + 1] == 1 else "<"
        global_num = struct.unpack(endian + "H", data[pos + 2 : pos + 4])[0]
        n_fields = data[pos + 4]
        fields = [data[pos + 5 + 3 * i : pos + 8 + 3 * i] for i in range(n_fields)]
        pos += 5 + 3 * n_fields
        size = sum(f[1] for f in fields)  # f = (field number, size, base type)
        if has_dev_fields:  # fields added by Connect IQ apps
            n_dev = data[pos]
            dev = [data[pos + 1 + 3 * i : pos + 4 + 3 * i] for i in range(n_dev)]
            pos += 1 + 3 * n_dev
            size += sum(d[1] for d in dev)
        definitions[local] = (global_num, size)
        if printed < MAX_LINES:
            name = GLOBAL_NAMES.get(global_num, f"global #{global_num}")
            print(
                f"@{start:6}  DEFINITION  local {local:2} -> {name:13} "
                f"{n_fields} fields, {size} bytes per message"
            )
            printed += 1
        continue
    else:
        local = record_header & 0x0F
        kind = "DATA "

    global_num, size = definitions[local]
    name = GLOBAL_NAMES.get(global_num, f"global #{global_num}")
    counts[name] = counts.get(name, 0) + 1
    if printed < MAX_LINES:
        preview = data[pos : pos + min(size, 12)].hex(" ")
        print(f"@{start:6}  {kind}       local {local:2} -> {name:13} {size:3} bytes: {preview}")
        printed += 1
    pos += size


# --- 3. Summary and CRC ------------------------------------------------------------
print("\nData messages per type:")
for name, n in sorted(counts.items(), key=lambda x: -x[1]):
    print(f"  {name:13} {n}")
print(f"\nFinal CRC (2 bytes): {data[end : end + 2].hex(' ')}")
