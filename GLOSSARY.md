# Badgeware Tufty

Apps for a Pimoroni Badgeware Tufty 2350: chiefly the Badge app, which shows who you are on the badge's screen in a choice of looks.

## The badge and its apps

**Badge**:
The Tufty 2350 device itself.
_Avoid_: the badge (meaning the app), Tufty (in prose; it's the product name)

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

## Relationships

- The **Badge app** shows one **Identity** in one **Look** at a time; the two are chosen independently.
- An **Identity** has one or more **Photos**, any number of **Details** and **Socials**, and at most one **QR link**.
- A **Look** draws one **Card** with several **Faces**; a **Glass look** also has **Palettes**.
- The **Selection** records the chosen **Identity**, **Look**, each identity's **Photo**, and the **Slideshow** setting.
