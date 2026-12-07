"""The fx kernels, compiled to machine code. Keep each in step with its twin
in fx/python.py: same arguments, same maths, same pixels."""

COOLING = const(5)     # fire: heat lost per row (const: a number viper can use)
BIAS = const(1 << 22)  # dots: added to signed values so they store as unsigned words


@micropython.viper
def metaballs(buf, w: int, h: int, balls, n: int, lut, phase: int):
    """Fill a w x h buffer with the metaball field of n balls.

    balls holds x, y, r2 for each ball, in quarter pixels (so they glide
    between pixels) with r2 the radius squared in those units. The field at
    a pixel is the sum of r2 / distance squared over the balls, times 256;
    it passes 256 at a ball's edge. lut is 128 color.p words: 0-63 the
    glow outside a ball, by field / 4; 64-127 a ramp that repeats in bands
    inside, scrolled by phase, until the field caps out and the core is
    solid."""
    p = ptr32(buf)
    b = ptr32(balls)
    c = ptr32(lut)
    i = 0
    y = 0
    while y < h:
        qy = (y << 2) + 2
        x = 0
        while x < w:
            qx = (x << 2) + 2
            total = 0
            k = 0
            while k < n:
                dx = qx - b[k * 3]
                dy = qy - b[k * 3 + 1]
                total += (b[k * 3 + 2] << 8) // (dx * dx + dy * dy + 1)
                k += 1
            if total < 256:
                p[i] = c[total >> 2]
            else:
                if total > 1791:
                    total = 1791
                p[i] = c[64 + ((((total - 256) >> 4) + phase) & 63)]
            i += 1
            x += 1
        y += 1


@micropython.viper
def plasma(buf, w: int, h: int, sine, lut, t1: int, t2: int, t3: int, t4: int):
    """Four sine waves summed per pixel, one of them warped by another, then
    looked up in a 256-colour lut, twice round, that t4 rotates (colour
    cycling). sine is
    256 entries of 0-254."""
    p = ptr32(buf)
    s = ptr32(sine)
    c = ptr32(lut)
    i = 0
    y = 0
    while y < h:
        row = s[(y * 5 + t2) & 255]
        x = 0
        while x < w:
            v = (s[(x * 4 + t1) & 255] + row + s[((x + y) * 3 + t3) & 255]
                 + s[(s[(x * 2 + t2) & 255] + y * 3) & 255])
            p[i] = c[((v >> 1) + t4) & 255]
            i += 1
            x += 1
        y += 1


@micropython.viper
def fire(heat, buf, w: int, h: int, lut, seed: int) -> int:
    """The classic fire. heat is w x (h + 2) bytes; the two rows below the
    picture are fuel, re-lit at random each frame (3 cells in 4 burn). Every
    other cell becomes the average of the four below it, less COOLING, so heat
    rises and fades over about 255 / COOLING rows. Each
    cell's heat (0-255) picks its colour from a 256-colour lut. Returns the
    random seed for next time."""
    hp = ptr8(heat)
    p = ptr32(buf)
    c = ptr32(lut)
    x = 0
    fuel = h * w
    while x < w:
        seed = (seed * 1664525 + 1013904223) & 0x3FFFFFFF
        hot = 255 if (seed >> 22) & 3 else 0
        hp[fuel + x] = hot
        hp[fuel + w + x] = hot
        x += 1
    i = 0
    y = 0
    while y < h:
        x = 0
        while x < w:
            below = i + w
            left = below - 1 if x > 0 else below
            right = below + 1 if x < w - 1 else below
            v = ((hp[left] + hp[below] + hp[right] + hp[below + w]) >> 2) - COOLING
            if v < 0:
                v = 0
            hp[i] = v
            p[i] = c[v]
            i += 1
            x += 1
        y += 1
    return seed


@micropython.viper
def caustics(buf, w: int, h: int, sine, lut, t1: int, t2: int, t3: int):
    """Light rippling on a pool floor: two sets of warped sine contours, and
    a pixel is bright where either crosses zero (the light's focus lines).
    lut is 128 colours, 0 brightest, by distance from the nearest line."""
    p = ptr32(buf)
    s = ptr32(sine)
    c = ptr32(lut)
    i = 0
    y = 0
    while y < h:
        x = 0
        while x < w:
            wx = x + ((s[(y * 3 + t1) & 255] - 127) >> 4)
            wy = y + ((s[(x * 3 + t2) & 255] - 127) >> 4)
            a = s[(wx * 5 + t1) & 255] + s[(wy * 4 - t2) & 255] - 254
            b = s[((wx + wy) * 3 + t3) & 255] + s[((wx - wy) * 4 - t1) & 255] - 254
            if a < 0:
                a = 0 - a
            if b < 0:
                b = 0 - b
            m = a if a < b else b
            if m > 127:
                m = 127
            p[i] = c[m]
            i += 1
            x += 1
        y += 1


@micropython.viper
def voxel(buf, w: int, h: int, hmap, cmap, lut, sky, rays, depth, steps: int,
          cx: int, cy: int, cam_h: int, horizon: int):
    """A Comanche-style voxel landscape on a 128 x 128 map that wraps.

    For each screen column, march out along its ray (rays: dx, dy per step in
    1/256 cells, biased by 32768 to stay positive), project each map cell's
    height (hmap) and draw the part of the column it shows above what's
    already drawn. depth holds, per step, the projection scale (times 256)
    and the fog band's lut offset. A cell's colour is lut[fog + cmap].
    Whatever's left at the top of the column is sky: sky[row]. Camera at
    cx, cy (1/256 cells), height cam_h."""
    p = ptr32(buf)
    hp = ptr8(hmap)
    cp = ptr8(cmap)
    c = ptr32(lut)
    sk = ptr32(sky)
    r = ptr32(rays)
    d = ptr32(depth)
    sx = 0
    while sx < w:
        dx = r[sx * 2] - 32768
        dy = r[sx * 2 + 1] - 32768
        ybuf = h
        z = 1
        while z < steps and ybuf > 0:
            m = (((cy + dy * z) >> 8) & 127) * 128 + (((cx + dx * z) >> 8) & 127)
            top = (((cam_h - hp[m]) * d[z * 2]) >> 8) + horizon
            if top < 0:
                top = 0
            if top < ybuf:
                colour = c[d[z * 2 + 1] + cp[m]]
                row = top
                while row < ybuf:
                    p[row * w + sx] = colour
                    row += 1
                ybuf = top
            z += 1
        row = 0
        while row < ybuf:
            p[row * w + sx] = sk[row]
            row += 1
        sx += 1


@micropython.viper
def dots(fb, stride: int, w: int, h: int, rings, n: int, dirs, m: int):
    """Plot n rings of m one-pixel dots straight into a framebuffer (stride:
    words per row), in order, so later rings land on top.

    rings holds 5 words a ring: centre x and y in 1/256 pixels, then the
    ring's rotated radius as (cos, sin) in 1/256 pixels, all biased by BIAS
    to stay positive, then the dots' colour (a color.p word). dirs holds
    each dot's direction round the ring as (cos, sin) in 1/256, biased by
    256. Dots off the screen are skipped."""
    p = ptr32(fb)
    r = ptr32(rings)
    d = ptr32(dirs)
    k = 0
    while k < n:
        cx = r[k * 5] - BIAS
        cy = r[k * 5 + 1] - BIAS
        rc = r[k * 5 + 2] - BIAS
        rs = r[k * 5 + 3] - BIAS
        colour = r[k * 5 + 4]
        j = 0
        while j < m:
            c = d[j * 2] - 256
            s = d[j * 2 + 1] - 256
            x = (cx + ((c * rc - s * rs) >> 8)) >> 8
            y = (cy + ((s * rc + c * rs) >> 8)) >> 8
            if x >= 0 and x < w and y >= 0 and y < h:
                p[y * stride + x] = colour
            j += 1
        k += 1
