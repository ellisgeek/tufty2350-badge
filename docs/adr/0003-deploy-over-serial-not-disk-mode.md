# Deploy over USB serial, remounting /system read-write, not through USB disk mode

The badge's firmware mounts `/system` read-only, and Pimoroni's way to change it is USB disk mode: the badge shows its flash as a drive, the computer writes to it, and ejecting reboots the badge. Our first deploy did that, with rsync and `diskutil`, so it only worked on macOS. Making disk mode work on Linux and Windows too would have meant finding where each system mounts the drive and ejecting it in three different ways, and macOS would keep littering the drive with junk. Instead, deploy, pull and clean talk to the badge over its USB serial port and, for that session only, unmount `/system` and mount the same flash region again read-write (`235e438`). The read-only mount only exists so that the badge and a computer in disk mode never write the drive at once, and over serial no computer is writing it. Files are compared by hash on the badge, so only changed files cross the slow serial link.

## Consequences

- The remount repeats the firmware's flash layout (all of the user flash but the 1 MB LittleFS at the end, from `_boot_fat.py`), so it checks that the new mount is the same size as the old one before writing anything. Firmware v4 has no `/system` and no disk mode, so this goes away with it (see `docs/firmware-v4.md`).
- A deploy over serial is slower per byte than disk mode. That matters only when a lot changes at once, such as after reflashing with the `-with-filesystem` image.
- Disk mode is still there (`uv run badge disk`) for copying files by hand, and `clean` still removes the junk it leaves.
