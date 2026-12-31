"""Small RenderWare DFF reader + 3D software preview.

Reads vertex positions and triangles of all mesh parts in a GTA SA (.dff)
file and renders a flat-shaded, rotatable preview image (PNG).

Only the standard library is used.
"""

import math
import struct
import zlib

CHUNK_STRUCT = 0x00000001
CHUNK_GEOMETRY = 0x0000000F

GEOM_PRELIT = 0x08
GEOM_TEXTURED = 0x04
GEOM_TEXTURED2 = 0x80
GEOM_NATIVE = 0x01000000

# Triangles kept for the preview. Large triangles first (they make the
# shape readable), small detail triangles are dropped when the model is
# very dense.
MAX_PREVIEW_TRIS = 60000
DRAG_PREVIEW_TRIS = 4000

BG_COLOR = (11, 16, 23)
BASE_COLOR = (96, 165, 250)


def repair_dff(path):
    """Repair a known corrupted byte in some DFF files.

    Some DFF files have byte 19 set to 0x01 instead of 0x00. This breaks
    the RenderWare header and MTA cannot load the model. Fix it in the
    given file. Returns True if the file was changed.
    """
    try:
        with open(path, "rb") as f:
            data = bytearray(f.read())
        if len(data) >= 20 and data[16:20] == b"\x0c\x00\x00\x01":
            data[19] = 0
            with open(path, "wb") as f:
                f.write(data)
            return True
    except OSError:
        pass
    return False


def _iter_chunks(data, start, end):
    pos = start
    while pos + 12 <= end:
        ctype, csize, cver = struct.unpack_from("<III", data, pos)
        body = pos + 12
        cend = body + csize
        if csize < 0 or cend > end or cend < body:
            break
        yield ctype, cver, body, cend
        pos = cend


def _parse_geometry_struct(data, ver, start, end, depth=0):
    """Parse the Struct chunk inside a Geometry chunk. Returns None on failure."""
    if depth > 6:
        return None
    for ctype, cver, body, cend in _iter_chunks(data, start, end):
        if ctype != CHUNK_STRUCT:
            continue
        try:
            p = body
            flags, ntri, nvert, nmorph = struct.unpack_from("<4I", data, p)
            p += 16
            if ver < 0x34000:
                p += 12  # old surface properties
            if ntri <= 0 or nvert <= 0 or ntri > 400000 or nvert > 400000:
                return None
            if nmorph <= 0 or nmorph > 8:
                return None

            native = bool(flags & GEOM_NATIVE)
            if native:
                return None  # native (OpenGL) geometry has no plain arrays

            if flags & GEOM_PRELIT:
                p += nvert * 4
            num_uv = (flags >> 16) & 0xFF
            if num_uv == 0:
                if flags & GEOM_TEXTURED2:
                    num_uv = 2
                elif flags & GEOM_TEXTURED:
                    num_uv = 1
            p += num_uv * nvert * 8

            tris = []
            unpack_tri = struct.Struct("<4H").unpack_from
            for _ in range(ntri):
                a, b, mat, c = unpack_tri(data, p)
                p += 8
                if a < nvert and b < nvert and c < nvert:
                    tris.append((a, b, c))

            verts = None
            unpack_sphere = struct.Struct("<4fII").unpack_from
            for m in range(nmorph):
                _cx, _cy, _cz, _rad, has_v, has_n = unpack_sphere(data, p)
                p += 24
                if has_v:
                    if m == 0:
                        verts = list(struct.iter_unpack(
                            "<3f", data[p:p + nvert * 12]))
                    p += nvert * 12
                if has_n:
                    p += nvert * 12

            if not verts or not tris:
                return None

            return {
                "vertices": verts,
                "triangles": tris,
                "tri_count": len(tris),
                "vert_count": nvert,
            }
        except (struct.error, ValueError, MemoryError):
            return None
    return None


def _find_geometries(data, start, end, out, depth=0):
    if depth > 16:
        return
    for ctype, cver, body, cend in _iter_chunks(data, start, end):
        if ctype == CHUNK_GEOMETRY:
            g = _parse_geometry_struct(data, cver, body, cend)
            if g:
                out.append(g)
        else:
            _find_geometries(data, body, cend, out, depth + 1)


def _parse_frames(data, body, end):
    """Frame list struct: numFrames u32, then 56-byte frames."""
    try:
        n = struct.unpack_from("<I", data, body)[0]
        if n <= 0 or n > 100000 or body + 4 + n * 56 > end:
            return None
        frames = []
        p = body + 4
        for _ in range(n):
            v = struct.unpack_from("<12f", data, p)
            parent = struct.unpack_from("<i", data, p + 48)[0]
            frames.append((v, parent))
            p += 56
        return frames
    except struct.error:
        return None


def _compute_world_matrices(frames):
    """Compose parent chain. Returns list of 12-tuples (3x4 row-major) or None."""
    n = len(frames)
    cache = [None] * n
    visiting = [False] * n

    def get(i):
        if i < 0 or i >= n:
            return None
        if cache[i] is not None:
            return cache[i]
        if visiting[i]:
            return None
        visiting[i] = True
        v, parent = frames[i]
        r = [[v[0], v[1], v[2]],
             [v[3], v[4], v[5]],
             [v[6], v[7], v[8]]]
        t = [v[9], v[10], v[11]]
        pm = get(parent) if parent >= 0 else None
        if pm is None:
            m = (r[0][0], r[0][1], r[0][2], t[0],
                 r[1][0], r[1][1], r[1][2], t[1],
                 r[2][0], r[2][1], r[2][2], t[2])
        else:
            pr = [[pm[0], pm[1], pm[2]], [pm[4], pm[5], pm[6]], [pm[8], pm[9], pm[10]]]
            pt = [pm[3], pm[7], pm[11]]
            wr = [[0.0] * 3 for _ in range(3)]
            for a in range(3):
                for b in range(3):
                    wr[a][b] = (pr[a][0] * r[0][b] + pr[a][1] * r[1][b]
                                + pr[a][2] * r[2][b])
            wt = [
                pr[0][0] * t[0] + pr[0][1] * t[1] + pr[0][2] * t[2] + pt[0],
                pr[1][0] * t[0] + pr[1][1] * t[1] + pr[1][2] * t[2] + pt[1],
                pr[2][0] * t[0] + pr[2][1] * t[1] + pr[2][2] * t[2] + pt[2],
            ]
            m = (wr[0][0], wr[0][1], wr[0][2], wt[0],
                 wr[1][0], wr[1][1], wr[1][2], wt[1],
                 wr[2][0], wr[2][1], wr[2][2], wt[2])
        visiting[i] = False
        cache[i] = m
        return m

    for i in range(n):
        get(i)
    return cache


def _tri_area(v0, v1, v2):
    ux = v1[0] - v0[0]
    uy = v1[1] - v0[1]
    uz = v1[2] - v0[2]
    wx = v2[0] - v0[0]
    wy = v2[1] - v0[1]
    wz = v2[2] - v0[2]
    nx = uy * wz - uz * wy
    ny = uz * wx - ux * wz
    nz = ux * wy - uy * wx
    return nx * nx + ny * ny + nz * nz


def parse_dff(path):
    """Return mesh info for the model (all atomics joined), or None."""
    with open(path, "rb") as f:
        data = f.read()

    frames = None
    geoms = []
    atomics = []
    found_clump = False

    top = list(_iter_chunks(data, 0, len(data)))
    if top and top[0][0] == 0x00000010:  # Clump
        found_clump = True
        ctype, cver, cbody, cend = top[0]
        for t, v, b, ce in _iter_chunks(data, cbody, cend):
            if t == 0x0000000E:  # Frame List
                for t2, v2, b2, ce2 in _iter_chunks(data, b, ce):
                    if t2 == CHUNK_STRUCT:
                        frames = _parse_frames(data, b2, ce2)
            elif t == 0x0000001A:  # Geometry List
                for t2, v2, b2, ce2 in _iter_chunks(data, b, ce):
                    if t2 == CHUNK_GEOMETRY:
                        # Keep None placeholders so atomic indexes stay correct
                        geoms.append(_parse_geometry_struct(data, v2, b2, ce2))
            elif t == 0x00000014:  # Atomic
                for t2, v2, b2, ce2 in _iter_chunks(data, b, ce):
                    if t2 == CHUNK_STRUCT and ce2 - b2 >= 16:
                        frm, geo = struct.unpack_from("<II", data, b2)
                        atomics.append((frm, geo))

    ok_geoms = [g for g in geoms if g]
    used = [g for g in ok_geoms]

    if not found_clump or not ok_geoms or not frames or not atomics:
        # Fallback: plain scan, use the biggest geometry
        ok_geoms = []
        _find_geometries(data, 0, len(data), ok_geoms)
        if not ok_geoms:
            return None
        used = [max(ok_geoms, key=lambda g: g["tri_count"])]

    all_verts = []
    all_tris = []
    tri_geom = []
    tri_count = 0

    world = _compute_world_matrices(frames) if frames else []
    if world:
        for frm, geo in atomics:
            if geo >= len(geoms) or geoms[geo] is None:
                continue
            g = geoms[geo]
            base = len(all_verts)
            m = world[frm] if frm < len(world) else None
            if m is None:
                all_verts.extend(g["vertices"])
            else:
                m00, m01, m02, m03, m10, m11, m12, m13, m20, m21, m22, m23 = m
                for (x, y, z) in g["vertices"]:
                    all_verts.append((
                        m00 * x + m01 * y + m02 * z + m03,
                        m10 * x + m11 * y + m12 * z + m13,
                        m20 * x + m21 * y + m22 * z + m23,
                    ))
            _gi = 0
            for _i, _og in enumerate(ok_geoms):
                if _og is g:
                    _gi = _i
                    break
            for (a, b, c) in g["triangles"]:
                all_tris.append((base + a, base + b, base + c))
                tri_geom.append(_gi)
            tri_count += g["tri_count"]
    else:
        for _ui, g in enumerate(used):
            base = len(all_verts)
            all_verts.extend(g["vertices"])
            for (a, b, c) in g["triangles"]:
                all_tris.append((base + a, base + b, base + c))
                tri_geom.append(_ui)
            tri_count += g["tri_count"]

    if not all_tris:
        return None

    # Keep only vertices that triangles use (some DFFs have junk unused vertices)
    index_map = {}
    verts = []
    compact_tris = []
    compact_tri_geom = []
    for _ti, tri in enumerate(all_tris):
        nt = []
        for idx in tri:
            ni = index_map.get(idx)
            if ni is None:
                ni = len(verts)
                index_map[idx] = ni
                verts.append(all_verts[idx])
            nt.append(ni)
        compact_tris.append((nt[0], nt[1], nt[2]))
        compact_tri_geom.append(tri_geom[_ti] if _ti < len(tri_geom) else 0)

    min_x = min(v[0] for v in verts)
    max_x = max(v[0] for v in verts)
    min_y = min(v[1] for v in verts)
    max_y = max(v[1] for v in verts)
    min_z = min(v[2] for v in verts)
    max_z = max(v[2] for v in verts)

    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0
    cz = (min_z + max_z) / 2.0
    sx = max_x - min_x
    sy = max_y - min_y
    sz = max_z - min_z
    extent = max(sx, sy, sz, 0.001)
    scale = 2.0 / extent

    norm_verts = [
        ((v[0] - cx) * scale, (v[1] - cy) * scale, (v[2] - cz) * scale)
        for v in verts
    ]

    # Sort triangles by area (big first) so the preview keeps the shape.
    scored = []
    for i, (a, b, c) in enumerate(compact_tris):
        scored.append((_tri_area(norm_verts[a], norm_verts[b], norm_verts[c]), i))
    scored.sort(key=lambda s: s[0], reverse=True)
    sorted_tris = [compact_tris[i] for _a, i in scored]
    sorted_indices = [i for _a, i in scored]

    return {
        "vertices": norm_verts,
        "triangles": compact_tris,
        "sorted_tris": sorted_tris,
        "sorted_indices": sorted_indices,
        "tri_geom": compact_tri_geom,
        "tri_count": tri_count,
        "vert_count": len(verts),
        "size": (sx, sy, sz),
        "geometry_count": len(ok_geoms),
    }


# ---------------------------------------------------------------------------
# Software renderer (z-buffer) -> PNG bytes
# ---------------------------------------------------------------------------
def _raster_tri(zbuf, buf, w, h, x0, y0, d0, x1, y1, d1, x2, y2, d2,
                red, green, blue):
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    if -0.01 < area < 0.01:
        return
    if area < 0:
        x1, y1, d1, x2, y2, d2 = x2, y2, d2, x1, y1, d1
        area = -area
    minx = int(math.floor(min(x0, x1, x2)))
    maxx = int(math.ceil(max(x0, x1, x2)))
    miny = int(math.floor(min(y0, y1, y2)))
    maxy = int(math.ceil(max(y0, y1, y2)))
    if minx < 0:
        minx = 0
    if miny < 0:
        miny = 0
    if maxx > w - 1:
        maxx = w - 1
    if maxy > h - 1:
        maxy = h - 1
    if minx > maxx or miny > maxy:
        return

    inv = 1.0 / area
    # Edge p1->p2 (weight of vertex 0), p2->p0 (vertex 1), p0->p1 (vertex 2)
    dx0 = x2 - x1
    dy0 = y2 - y1
    dx1 = x0 - x2
    dy1 = y0 - y2
    dx2 = x1 - x0
    dy2 = y1 - y0

    for py in range(miny, maxy + 1):
        yy = py + 0.5
        px0 = minx + 0.5
        e0 = dx0 * (yy - y1) - dy0 * (px0 - x1)
        e1 = dx1 * (yy - y2) - dy1 * (px0 - x2)
        e2 = dx2 * (yy - y0) - dy2 * (px0 - x0)
        row = py * w
        for px in range(minx, maxx + 1):
            if e0 >= 0 and e1 >= 0 and e2 >= 0:
                l0 = e0 * inv
                l1 = e1 * inv
                z = l0 * d0 + l1 * d1 + (1.0 - l0 - l1) * d2
                idx = row + px
                if z > zbuf[idx]:
                    zbuf[idx] = z
                    o = idx * 3
                    buf[o] = red
                    buf[o + 1] = green
                    buf[o + 2] = blue
            e0 -= dy0
            e1 -= dy1
            e2 -= dy2


def _png_bytes(width, height, buf):
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(buf[y * stride:(y + 1) * stride])

    def chunk(tag, payload):
        c = struct.pack(">I", len(payload)) + tag + payload
        return c + struct.pack(">I", zlib.crc32(tag + payload) & 0xffffffff)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def _norm_color(c):
    if isinstance(c, str):
        h = c.strip().lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) != 6:
            return BASE_COLOR
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            return BASE_COLOR
    if isinstance(c, (tuple, list)):
        r, g, b = (list(c) + [0, 0, 0])[:3]
        return (max(0, min(255, int(r))), max(0, min(255, int(g))),
                max(0, min(255, int(b))))
    return BASE_COLOR


def render_png(mesh, yaw, pitch, width, height, zoom=1.0,
               max_tris=MAX_PREVIEW_TRIS, colors=None):
    """Render the mesh to PNG bytes (z-buffer, flat shading)."""
    width = max(16, int(width))
    height = max(16, int(height))
    buf = bytearray(bytes(BG_COLOR) * (width * height))
    if not mesh:
        return _png_bytes(width, height, buf)

    zbuf = [-1e9] * (width * height)
    verts = mesh["vertices"]
    if colors:
        color_list = [_norm_color(c) for c in colors]
    else:
        color_list = [BASE_COLOR]
    if not color_list:
        color_list = [BASE_COLOR]
    tri_list = mesh["triangles"]
    tri_geom = mesh.get("tri_geom") or [0] * len(tri_list)
    order = mesh.get("sorted_indices")
    if order is None:
        order = list(range(len(tri_list)))
    if max_tris and len(order) > max_tris:
        order = order[:max_tris]

    cy_, sy_ = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    focal = min(width, height) * 1.35 * zoom
    cam = 3.3
    cx = width / 2.0
    cy = height / 2.0

    # Light in view space (pointing from the surface to the light)
    lx, ly, lz = -0.35, 0.55, 0.76
    llen = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / llen, ly / llen, lz / llen
    # Half vector for a soft highlight (view direction is +Z)
    hx, hy, hz = lx, ly, lz + 1.0
    hlen = math.sqrt(hx * hx + hy * hy + hz * hz)
    hx, hy, hz = hx / hlen, hy / hlen, hz / hlen

    nv = len(verts)
    sxv = [0.0] * nv
    syv = [0.0] * nv
    dzv = [0.0] * nv
    vxv = [0.0] * nv
    vyv = [0.0] * nv
    vzv = [0.0] * nv
    done = [False] * nv

    total = width * height
    for _ti in order:
        a, b, c = tri_list[_ti]
        _gi = tri_geom[_ti] if _ti < len(tri_geom) else 0
        _ci = _gi % len(color_list)
        br, bgc, bb = color_list[_ci]
        for idx in (a, b, c):
            if not done[idx]:
                done[idx] = True
                x, y, z = verts[idx]
                x1 = x * cy_ - y * sy_
                y1 = x * sy_ + y * cy_
                vz = y1
                vy = z * cp - vz * sp
                vz = z * sp + vz * cp
                d = cam + vz
                if d < 0.25:
                    d = 0.25
                invd = 1.0 / d
                vxv[idx] = x1
                vyv[idx] = vy
                vzv[idx] = vz
                sxv[idx] = cx + x1 * focal * invd
                syv[idx] = cy - vy * focal * invd
                dzv[idx] = invd

        ax, ay, az = vxv[a], vyv[a], vzv[a]
        ux, uy, uz = vxv[b] - ax, vyv[b] - ay, vzv[b] - az
        wx, wy, wz = vxv[c] - ax, vyv[c] - ay, vzv[c] - az
        nx = uy * wz - uz * wy
        ny = uz * wx - ux * wz
        nz = ux * wy - uy * wx
        nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
        if nlen < 1e-12:
            continue
        nx /= nlen
        ny /= nlen
        nz /= nlen
        # Face the camera
        if nz < 0:
            nx, ny, nz = -nx, -ny, -nz
        diff = nx * lx + ny * ly + nz * lz
        if diff < 0.0:
            diff = 0.0
        inten = 0.22 + 0.78 * diff
        spec = nx * hx + ny * hy + nz * hz
        if spec > 0.0:
            spec = (spec ** 28) * 0.45
        else:
            spec = 0.0
        red = int(br * inten + 255 * spec)
        green = int(bgc * inten + 255 * spec)
        blue = int(bb * inten + 255 * spec)
        if red > 255:
            red = 255
        if green > 255:
            green = 255
        if blue > 255:
            blue = 255

        _raster_tri(zbuf, buf, width, height,
                    sxv[a], syv[a], dzv[a],
                    sxv[b], syv[b], dzv[b],
                    sxv[c], syv[c], dzv[c],
                    red, green, blue)

    return _png_bytes(width, height, buf)
