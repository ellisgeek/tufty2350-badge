# Badgeware Tufty

Apps for a Pimoroni Badgeware Tufty 2350: chiefly the Badge app, which shows who you are on the badge's screen in a choice of looks.

## The badge and its apps

**Badge**:
The Tufty 2350 device itself.
_Avoid_: the badge (meaning the app), Tufty (in prose; it's the product name), board, device

**Badge app**:
Our app that shows identities on the badge's screen, in place of Pimoroni's stock badge app.
_Avoid_: badge_fun, badge_boring_human, personal badge app

**Stock app**:
An app as Pimoroni ships it in the badge's firmware.
_Avoid_: default app, built-in app

**Our app**:
An app of ours that replaces a stock app of the same name entirely.
_Avoid_: custom app, fork

**Overlay**:
A set of our files added to, or swapped into, a stock app without replacing it.
_Avoid_: patch, mod, fork

## What the Badge app shows

**Identity**:
Who the badge says you are: a name, details, photos, socials and an optional QR link. Any look can show any identity.
_Avoid_: profile, person, user, persona

**Detail**:
One labelled fact about an identity, such as "Species: Fox" or "Role: Engineer".
_Avoid_: field, attribute, subtitle

**Photo**:
One of an identity's pictures; an identity can have several and shows one at a time.
_Avoid_: avatar, image, picture

**Social**:
An account an identity lists: a service's icon and a handle.
_Avoid_: link, contact

**QR link**:
The one link an identity offers as a scannable QR code.
_Avoid_: URL, website

**Look**:
A complete visual style the Badge app draws an identity in, such as Tunnel, Stock or NFO.
_Avoid_: theme, skin, style, effect

**Glass look**:
A look with a full-screen moving effect behind a frosted, translucent card.
_Avoid_: fx look, viper look, effect look

**Palette**:
One of a look's colour schemes, stepped through by holding B.
_Avoid_: theme, colourway

**Card**:
The ID card a look draws over its background.
_Avoid_: panel, box

**Face**:
One side of the card: front (photo and name), back (socials), QR, or info.
_Avoid_: page, side, screen

**Flip**:
The animated change from one face to another.
_Avoid_: turn

**Readings**:
Live measurements from the badge: clock, battery and light.
_Avoid_: stats, status, sensors

**Info face**:
The face that shows the readings.
_Avoid_: readings page, status page

**Selection**:
What the badge is showing (which identity, look and photo) and whether the slideshow is on, remembered between launches.
_Avoid_: state, settings

**Slideshow**:
The selection moving to an identity's next photo on its own every few minutes.
_Avoid_: rotation, cycling

## Controls

**Tap**:
A short press of one button, which counts when the button comes back up.
_Avoid_: click, press

**Hold**:
One or more buttons kept down for about a second, with a bar filling along the bottom edge; letting go early cancels it.
_Avoid_: long press

**Chord**:
A hold on two buttons at once, which outranks any tap or hold on either button alone.
_Avoid_: combo, shortcut

**Notice**:
A brief message at the bottom of the screen confirming a change, such as "slideshow every 5 min".
_Avoid_: toast, popup, alert

## Tools

**Firmware**:
The MicroPython build Pimoroni releases for the badge, written to it through its bootloader; the repo pins one release.
_Avoid_: OS, system software

**Flash**:
Writing firmware to the badge.
_Avoid_: deploy, install, upload (for firmware)

**BOOTSEL mode**:
The badge running its chip's boot ROM in place of the firmware, the only state in which it can be flashed. It then shows up on USB as the RP2350 bootloader, not as the badge's serial port.
_Avoid_: DFU mode, bootloader mode, disk mode (that is the firmware's own USB drive for /system)

**/system**:
The folder on the badge holding the menu, the stock apps and ours, and their files.
_Avoid_: the drive, the badge's files

**Simulator**:
A simulated badge on this computer, running the Build. People use it as a web page; agents use the headless badge, the same simulator driven by commands with no browser.
_Avoid_: emulator, agent-sim (for the headless badge)

**Build**:
The repo's copy of what /system should hold: Pimoroni's stock files with our apps and overlays added.
_Avoid_: system/ (in prose), staging, image

**Deploy**:
Making the badge's /system match the build.
_Avoid_: sync, upload, push, flash

**Pull**:
Bringing changes made in the badge's /system back into the build, and through it into our apps.
_Avoid_: download, sync back

**Clean**:
Removing junk from the badge's /system.
_Avoid_: tidy, purge

**Junk**:
Files a computer's operating system leaves on the badge's /system while the badge is a USB drive.
_Avoid_: cruft, OS files

**Sync plan**:
The copies and deletions a deploy, pull or clean would make.
_Avoid_: diff, changeset, delta

**Conflict**:
A file in the build that a pull would overwrite or delete, and that git couldn't give back.
_Avoid_: clash, dirty file

## Relationships

- The **Badge app** shows one **Identity** in one **Look** at a time; the two are chosen independently.
- An **Identity** has one or more **Photos**, any number of **Details** and **Socials**, and at most one **QR link**.
- A **Look** draws one **Card** with several **Faces**; a **Glass look** also has **Palettes**.
- The **Selection** records the chosen **Identity**, **Look**, each identity's **Photo**, and the **Slideshow** setting.
- The **Build** is put together from **Stock apps**, **Our apps** and **Overlays**.
- A **Deploy**, **Pull** or **Clean** works out a **Sync plan** between the **Build** and the badge's **/system**, then carries it out.
- The **Simulator** runs the **Build**: the same files a **Deploy** puts on the badge.
- **Flash** changes the **Firmware**; a **Deploy** changes **/system**. Neither touches the other.
