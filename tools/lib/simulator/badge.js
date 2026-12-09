/* A flat stand-in for the simulator's 3D badge (simulator/badge3d.js).
   tools/sim.py serves this file at that path, so boot.js loads it unchanged:
   same export, same returned controls. It draws the screen into a <canvas>,
   puts the buttons around it and shows the four case lights as glows in the
   corners. No three.js, no model download.

   Buttons: click or tap them, or use the keyboard anywhere on the page:
   arrows = A / C / Up / Down (as on the website), A B C keys, space = B.

   No Home button: the simulator doesn't fire the pin interrupt launch() sets
   up on it, so it does nothing. The console's Home button restarts BadgeOS. */

export function initBadge3D(simulator, _appendOut, wrap) {
  const BTN = {
    a:  simulator.BUTTON_LEFT, b:    simulator.BUTTON_SELECT, c:    simulator.BUTTON_RIGHT,
    up: simulator.BUTTON_UP,   down: simulator.BUTTON_DOWN,
  };

  wrap.innerHTML = `
    <div class="badge">
      <i class="led" data-led="0"></i><i class="led" data-led="1"></i>
      <i class="led" data-led="2"></i><i class="led" data-led="3"></i>
      <div class="bezel"><canvas class="screen" width="320" height="240"></canvas></div>
      <div class="side">
        <button data-btn="up" title="Up (↑)">▲</button>
        <button data-btn="down" title="Down (↓)">▼</button>
      </div>
      <div class="face">
        <button data-btn="a" title="A (← or A)">A</button>
        <button data-btn="b" title="B (space or B)">B</button>
        <button data-btn="c" title="C (→ or C)">C</button>
      </div>
    </div>`;
  const canvas  = wrap.querySelector('.screen');
  const ctx     = canvas.getContext('2d');
  const leds    = [...wrap.querySelectorAll('.led')];
  const buttons = [...wrap.querySelectorAll('[data-btn]')];

  /* -- Screen ----------------------------------------------------------- */
  let frame = null, live = false, queued = false;
  const blank = () => { ctx.fillStyle = 'rgb(6, 6, 9)'; ctx.fillRect(0, 0, canvas.width, canvas.height); };
  const paint = () => {
    queued = false;
    if (!live || !frame) return;
    const { buffer, width, height } = frame;
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;   // 160x120 LORES or 320x240 HIRES
      canvas.height = height;
    }
    ctx.putImageData(new ImageData(new Uint8ClampedArray(buffer), width, height), 0, 0);
  };
  simulator.onframe = (f) => {
    frame = f;
    if (!queued) { queued = true; requestAnimationFrame(paint); }   // at most one paint per display frame
  };
  blank();

  /* -- Case lights: badge.caselights() sends 4 levels, 0..1 ------------- */
  simulator.caselights = (values) => {
    leds.forEach((el, i) => el.style.setProperty('--level', Math.max(0, Math.min(1, values[i] ?? 0))));
  };

  /* -- Buttons ---------------------------------------------------------- */
  const setButton = (name, down) => {
    const mask = BTN[name];
    if (down) simulator.buttons |= mask;
    else      simulator.buttons &= ~mask;
    buttons.forEach((b) => b.classList.toggle('down', !!(simulator.buttons & BTN[b.dataset.btn])));
    simulator.micropython?.postMessage({ buttons: simulator.buttons });
  };

  for (const b of buttons) {
    const name = b.dataset.btn;
    b.addEventListener('pointerdown', (ev) => {
      ev.preventDefault();
      b.setPointerCapture(ev.pointerId);
      setButton(name, true);
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      b.addEventListener(type, () => { if (simulator.buttons & BTN[name]) setButton(name, false); });
    }
  }

  const keyMap = {
    ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'a', ArrowRight: 'c',
    ' ': 'b', a: 'a', b: 'b', c: 'c', A: 'a', B: 'b', C: 'c',
  };
  const onKey = (down) => (ev) => {
    const name = keyMap[ev.key];
    if (!name || ev.metaKey || ev.ctrlKey || ev.altKey) return;
    if (ev.target.closest?.('input, textarea, [contenteditable]')) return;
    ev.preventDefault();
    if (down && ev.repeat) return;
    setButton(name, down);
  };
  document.addEventListener('keydown', onKey(true));
  document.addEventListener('keyup', onKey(false));
  // Let go of everything if the window loses focus mid-press.
  window.addEventListener('blur', () => Object.keys(BTN).forEach((n) => setButton(n, false)));

  return {
    applyCanvasToScreen: () => { live = true; paint(); },
    pauseScreen:         () => { live = false; frame = null; blank(); },
    rotateView:          () => {},   // nothing to spin
  };
}
