# Runs ON the badge (MicroPython), via tools/badge deploy, pull and clean.
# Read-only: lists everything under /system, one entry per line:
#   ALGO <sha256|crc32>      first line: how the hashes below were made
#   D <path>                 a folder
#   F <hash> <path>          a file
# Paths are relative to /system. The host compares them with system/ and
# copies only what differs.
import binascii
import os

try:
    from hashlib import sha256
except ImportError:  # a build without it: CRC-32 is weaker but enough to spot changes
    sha256 = None

CHUNK = 4096


def digest(path):
    crc = 0
    h = sha256() if sha256 else None
    with open(path, "rb") as f:
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            if h:
                h.update(block)
            else:
                crc = binascii.crc32(block, crc)
    return binascii.hexlify(h.digest()).decode() if h else "{:08x}".format(crc & 0xFFFFFFFF)


def walk(folder, rel):
    for entry in os.ilistdir(folder):
        name, kind = entry[0], entry[1]
        path = folder + "/" + name
        child = rel + name
        if kind == 0x4000:
            print("D", child)
            walk(path, child + "/")
        else:
            print("F", digest(path), child)


print("ALGO", "sha256" if sha256 else "crc32")
walk("/system", "")
