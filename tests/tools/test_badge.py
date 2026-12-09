"""Following one badge through a flash, against a fake USB bus."""

from dataclasses import dataclass

import pytest
from tools.lib import badge as badge_module
from tools.lib.badge import BADGE_PID, BADGE_VID, Badge, BadgeError, Port, pick


@dataclass
class FakeDevice:
    serial: str
    device: str
    version: str
    state: str = "serial"           # serial, bootsel or gone
    device_after_flash: str = ""    # some machines name the port anew after a restart
    answers: bool = True


class FakeConnection:
    def __init__(self, badge: FakeDevice, usb: "FakeUsb"):
        self.badge, self.usb = badge, usb

    def exec(self, code, timeout=10, echo=False):  # noqa: ARG002 - the interface
        if not self.badge.answers:
            raise OSError("no answer")
        return f"{self.badge.version}\nTrue\n"

    def reset(self):
        self.usb.log.append(("reset", self.badge.serial))

    def bootloader(self):
        self.usb.log.append(("bootloader", self.badge.serial))
        self.badge.state = "bootsel"

    def close(self):
        pass


class FakeUsb:
    settle = 0

    def __init__(self, *badges: FakeDevice, comes_back: bool = True):
        self.badges = list(badges)
        self.comes_back = comes_back
        self.log: list[tuple] = []

    def serial_ports(self):
        return [Port(b.device, BADGE_VID, BADGE_PID, b.serial) for b in self.badges if b.state == "serial"]

    def connect(self, device, soft_reset):  # noqa: ARG002 - the interface
        badge = next(b for b in self.badges if b.device == device and b.state == "serial")
        return FakeConnection(badge, self)

    def in_bootsel(self, serial):
        return any(b.state == "bootsel" and serial in (None, b.serial) for b in self.badges)

    def load(self, image, serial):
        waiting = [b for b in self.badges if b.state == "bootsel" and serial in (None, b.serial)]
        assert len(waiting) == 1, "loaded with no way to tell badges apart"
        badge = waiting[0]
        self.log.append(("load", serial))
        badge.version = image.read_text()
        badge.state = "serial" if self.comes_back else "gone"
        badge.device = badge.device_after_flash or badge.device


@pytest.fixture
def image(tmp_path):
    path = tmp_path / "new.uf2"
    path.write_text("v3.1.1")
    return path


@pytest.fixture(autouse=True)
def no_override(monkeypatch):
    monkeypatch.delenv("BADGE_PORT", raising=False)


# ── which port is the badge ──

def test_pick_prefers_the_badges_usb_id():
    ports = [Port("/dev/a", BADGE_VID, 0x0005, "x"), Port("/dev/b", BADGE_VID, BADGE_PID, "y"), Port("/dev/c")]
    assert pick(ports).device == "/dev/b"


def test_pick_takes_the_one_raspberry_pi_device():
    assert pick([Port("/dev/a", BADGE_VID, 0x0005, "x"), Port("/dev/c", 0x1234, 1)]).device == "/dev/a"


def test_pick_refuses_to_guess_between_badges():
    ports = [Port("/dev/a", BADGE_VID, BADGE_PID), Port("/dev/b", BADGE_VID, BADGE_PID)]
    with pytest.raises(BadgeError, match="BADGE_PORT"):
        pick(ports)


def test_pick_follows_the_override():
    ports = [Port("/dev/a", BADGE_VID, BADGE_PID, "x"), Port("/dev/b", BADGE_VID, BADGE_PID, "y")]
    assert pick(ports, "/dev/b").serial == "y"
    assert pick(ports, "COM9") == Port("COM9")


def test_no_badge_is_none():
    assert Badge.find(FakeUsb()) is None
    assert pick([Port("/dev/c", 0x1234, 1)]) is None


# ── what it runs ──

def test_firmware_reads_the_version_and_leaves_the_badge_reset():
    usb = FakeUsb(FakeDevice("S1", "/dev/a", "v3.0.0"))
    assert Badge.find(usb).firmware().version == "v3.0.0"
    assert usb.log == [("reset", "S1")]


def test_firmware_that_does_not_answer_is_a_badge_error():
    usb = FakeUsb(FakeDevice("S1", "/dev/a", "v3.0.0", answers=False))
    with pytest.raises(BadgeError, match="couldn't read"):
        Badge.find(usb).firmware()


# ── flashing ──

def test_flash_follows_the_badge_through_the_bootloader(image):
    usb = FakeUsb(FakeDevice("S1", "/dev/a", "v3.0.0", device_after_flash="/dev/a2"))
    badge = Badge.find(usb)
    after = badge.flash(image, say=lambda _: None)
    assert after.version == "v3.1.1"
    assert badge.device == "/dev/a2"
    assert usb.log[:2] == [("bootloader", "S1"), ("load", "S1")]


def test_flash_never_touches_the_other_badge(image, monkeypatch):
    ours = FakeDevice("S1", "/dev/a", "v3.0.0", device_after_flash="/dev/c")
    other = FakeDevice("S2", "/dev/b", "v2.0.0")
    usb = FakeUsb(ours, other)
    monkeypatch.setenv("BADGE_PORT", "/dev/a")
    badge = Badge.find(usb)
    monkeypatch.delenv("BADGE_PORT")   # the override names the old port; the serial still finds it
    badge.flash(image, say=lambda _: None)
    assert badge.device == "/dev/c"
    assert (ours.version, other.version) == ("v3.1.1", "v2.0.0")
    assert ("load", "S1") in usb.log


def test_flash_from_bootsel_skips_the_bootloader_step(image):
    usb = FakeUsb(FakeDevice("S1", "/dev/a", "v3.0.0", state="bootsel"))
    assert Badge.find(usb) is None
    badge = Badge.waiting_in_bootsel(usb)
    with pytest.raises(BadgeError, match="BOOTSEL"):
        _ = badge.device
    assert badge.flash(image, say=lambda _: None).version == "v3.1.1"
    assert usb.log[0] == ("load", None)


def test_a_badge_that_does_not_come_back_is_a_badge_error(image, monkeypatch):
    monkeypatch.setattr(badge_module, "RETURN_TIMEOUT", 0)
    usb = FakeUsb(FakeDevice("S1", "/dev/a", "v3.0.0"), comes_back=False)
    with pytest.raises(BadgeError, match="didn't come back"):
        Badge.find(usb).flash(image, say=lambda _: None)
