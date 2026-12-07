"""The fx kernels in plain Python, for when viper isn't there (the agent
simulator). Slow on the badge; here to show the picture. Keep each in step
with its twin in fx/viper.py."""

from struct import pack_into

COOLING = const(5)     # fire: heat lost per row (const: a number viper can use)
BIAS = const(1 << 22)  # dots: added to signed values so they store as unsigned words


def metaballs(buf, w, h, balls, n, lut, phase):
    """See fx/viper.py."""
    centres = [(balls[k * 3], balls[k * 3 + 1], balls[k * 3 + 2] << 8) for k in range(n)]
    i = 0
    for y in range(h):
        qy = (y << 2) + 2
        for x in range(w):
            qx = (x << 2) + 2
            total = 0
            for bx, by, r2 in centres:
                dx = qx - bx
                dy = qy - by
                total += r2 // (dx * dx + dy * dy + 1)
            if total < 256:
                buf[i] = lut[total >> 2]
            else:
                total = min(total, 1791)
                buf[i] = lut[64 + ((((total - 256) >> 4) + phase) & 63)]
            i += 1


def plasma(buf, w, h, sine, lut, t1, t2, t3, t4):
    """See fx/viper.py."""
    s = sine
    i = 0
    for y in range(h):
        row = s[(y * 5 + t2) & 255]
        for x in range(w):
            v = (s[(x * 4 + t1) & 255] + row + s[((x + y) * 3 + t3) & 255]
                 + s[(s[(x * 2 + t2) & 255] + y * 3) & 255])
            buf[i] = lut[((v >> 1) + t4) & 255]
            i += 1


def fire(heat, buf, w, h, lut, seed):
    """See fx/viper.py."""
    fuel = h * w
    for x in range(w):
        seed = (seed * 1664525 + 1013904223) & 0x3FFFFFFF
        hot = 255 if (seed >> 22) & 3 else 0
        heat[fuel + x] = hot
        heat[fuel + w + x] = hot
    i = 0
    for _ in range(h):
        for x in range(w):
            below = i + w
            left = below - 1 if x > 0 else below
            right = below + 1 if x < w - 1 else below
            v = max(0, ((heat[left] + heat[below] + heat[right] + heat[below + w]) >> 2) - COOLING)
            heat[i] = v
            buf[i] = lut[v]
            i += 1
    return seed


def caustics(buf, w, h, sine, lut, t1, t2, t3):
    """See fx/viper.py."""
    s = sine
    i = 0
    for y in range(h):
        for x in range(w):
            wx = x + ((s[(y * 3 + t1) & 255] - 127) >> 4)
            wy = y + ((s[(x * 3 + t2) & 255] - 127) >> 4)
            a = abs(s[(wx * 5 + t1) & 255] + s[(wy * 4 - t2) & 255] - 254)
            b = abs(s[((wx + wy) * 3 + t3) & 255] + s[((wx - wy) * 4 - t1) & 255] - 254)
            buf[i] = lut[min(a, b, 127)]
            i += 1


def voxel(buf, w, h, hmap, cmap, lut, sky, rays, depth, steps, cx, cy, cam_h, horizon):
    """See fx/viper.py."""
    for sx in range(w):
        dx = rays[sx * 2] - 32768
        dy = rays[sx * 2 + 1] - 32768
        ybuf = h
        z = 1
        while z < steps and ybuf > 0:
            m = (((cy + dy * z) >> 8) & 127) * 128 + (((cx + dx * z) >> 8) & 127)
            top = max(0, (((cam_h - hmap[m]) * depth[z * 2]) >> 8) + horizon)
            if top < ybuf:
                colour = lut[depth[z * 2 + 1] + cmap[m]]
                for row in range(top, ybuf):
                    buf[row * w + sx] = colour
                ybuf = top
            z += 1
        for row in range(ybuf):
            buf[row * w + sx] = sky[row]


def dots(fb, stride, w, h, rings, n, dirs, m):
    """See fx/viper.py."""
    for k in range(n):
        cx = rings[k * 5] - BIAS
        cy = rings[k * 5 + 1] - BIAS
        rc = rings[k * 5 + 2] - BIAS
        rs = rings[k * 5 + 3] - BIAS
        colour = rings[k * 5 + 4]
        for j in range(m):
            c = dirs[j * 2] - 256
            s = dirs[j * 2 + 1] - 256
            x = (cx + ((c * rc - s * rs) >> 8)) >> 8
            y = (cy + ((s * rc + c * rs) >> 8)) >> 8
            if x >= 0 and x < w and y >= 0 and y < h:
                pack_into("<I", fb, (y * stride + x) * 4, colour)
