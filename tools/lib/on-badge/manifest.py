# Runs ON the badge (MicroPython), via tools/lib/badgesync.py. Read-only: lists
# everything under ROOT, one entry per line, paths relative to ROOT:
#   D <path>            a folder
#   F <hash> <path>     a file, hashed with ALGO (sha256 or crc32)
# The host puts `ALGO = ...` and `ROOT = ...` in front of this file; run on
# its own, it lists /system with sha256.
import binascii
import os

try:
    ALGO  # noqa: B018 - set by the host
except NameError:
    ALGO = "sha256"
try:
    ROOT  # noqa: B018 - set by the host
except NameError:
    ROOT = "/system"

if ALGO == "sha256":
    from hashlib import sha256

CHUNK = 4096


def digest(path):
    crc = 0
    h = sha256() if ALGO == "sha256" else None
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


walk(ROOT, "")
