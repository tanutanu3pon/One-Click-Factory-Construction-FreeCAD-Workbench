# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/PhotoScanEngine.py
"""写真から立体を作る計算部分（画面には依存しない）

方眼付きマットの上に置いた物を、周りから撮った写真を使う。
 1. マットの四隅の位置から、カメラの位置と向きを求める
 2. 写真ごとに物の輪郭を切り抜く
 3. すべての輪郭に合う部分だけを残して立体にする
座標は mm。原点はマットの枠の角で、x が横、y が奥行き、z が上。
"""
import math

import cv2
import numpy as np

SIZE = 1200          # 計算に使う写真の長い辺（画素）


def load_photo(path):
    """写真を読み込み、(縮小した画像, 焦点距離[画素]) を返す"""
    data = np.fromfile(path, dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)      # 撮影時の向きは自動で直る
    if image is None:
        raise ValueError(path)
    scale = SIZE / float(max(image.shape[:2]))
    image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    diagonal = math.hypot(*image.shape[:2])
    return image, _focal_35mm(data.tobytes()) / 43.267 * diagonal


def _focal_35mm(raw):
    """JPEG の撮影情報から35mm換算の焦点距離を読む。なければ一般的なスマホの値 26"""
    start = raw.find(b"Exif\x00\x00", 0, 65536)
    if start < 0:
        return 26.0
    tiff = raw[start + 6:start + 6 + 65536]
    order = "little" if tiff[:2] == b"II" else "big"

    def _int(pos, size):
        return int.from_bytes(tiff[pos:pos + size], order)

    def _entries(pos):
        return {_int(pos + 2 + i * 12, 2): pos + 2 + i * 12 for i in range(min(_int(pos, 2), 200))}

    try:
        sub = _entries(_int(4, 4)).get(0x8769)
        tag = _entries(_int(sub + 8, 4)).get(0xA405)
        value = _int(tag + 8, 2)
        return float(value) if 10 <= value <= 200 else 26.0
    except (TypeError, IndexError):
        return 26.0


class Camera:
    """1枚の写真の撮影位置"""
    def __init__(self, shape, focal, rot, move):
        self.k = np.array([[focal, 0, shape[1] / 2.0], [0, focal, shape[0] / 2.0], [0, 0, 1.0]])
        self.rot = np.asarray(rot, float).ravel()
        self.move = np.asarray(move, float).ravel()

    def project(self, points):
        """マット上の座標 (n, 3) を写真の座標 (n, 2) と奥行きにする"""
        cam = np.asarray(points, float) @ cv2.Rodrigues(self.rot)[0].T + self.move
        depth = cam[:, 2]
        safe = np.where(depth > 1.0, depth, 1.0)
        return cam[:, :2] / safe[:, None] * self.k[0, 0] + self.k[:2, 2], depth

    def position(self):
        return -cv2.Rodrigues(self.rot)[0].T @ self.move


def camera_from_corners(shape, focal, corners, width, depth):
    """マットの枠の四隅（左上→右上→右下→左下。写真の外でもよい）からカメラを求める"""
    mat = np.array([[0, depth, 0], [width, depth, 0], [width, 0, 0], [0, 0, 0]], float)
    k = np.array([[focal, 0, shape[1] / 2.0], [0, focal, shape[0] / 2.0], [0, 0, 1.0]])
    found, rots, moves, _ = cv2.solvePnPGeneric(
        mat, np.asarray(corners, float), k, None, flags=cv2.SOLVEPNP_IPPE)[:4]
    best = None
    for rot, move in zip(rots, moves):
        camera = Camera(shape, focal, rot, move)
        uv, z = camera.project(mat)
        if camera.position()[2] < 1 or (z < 1).any():
            continue
        error = np.abs(uv - corners).max()
        if best is None or error < best[0]:
            best = (error, camera)
    return best[1] if best else None


# ---------------------------------------------------------------- 方眼への位置合わせ
def grid_features(image):
    """(方眼の線までの距離, 線の強さ, 緑色らしさ)"""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    size = max(7, int(max(image.shape[:2]) * 0.008) | 1)
    top = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, np.ones((size, size), np.uint8)).astype(np.float32)
    local = cv2.blur(gray.astype(np.float32), (size * 3, size * 3)) + 8
    line = np.clip(top / local * 2.2, 0, 1)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    green = (cv2.inRange(hsv, (70, 45, 20), (102, 255, 200)) > 0).astype(np.float32)
    green = cv2.blur(green, (size, size))
    mask = ((line > 0.3) & (green > 0.3)).astype(np.uint8)
    return cv2.distanceTransform(1 - mask, cv2.DIST_L2, 5), cv2.GaussianBlur(line, (0, 0), 1.0), green


def _sample(image, uv):
    h, w = image.shape[:2]
    inside = (uv[:, 0] > 2) & (uv[:, 1] > 2) & (uv[:, 0] < w - 3) & (uv[:, 1] < h - 3)
    uv = np.clip(uv, -9999, 9999).astype(np.float32)
    # OpenCV は1辺32767までなので、長い列は折り返して渡す
    rows = -(-len(uv) // 4096)
    grid = np.resize(uv, (rows * 4096, 2)).reshape(rows, 4096, 2) if rows > 1 else uv[None]
    value = cv2.remap(image, grid[..., 0].copy(), grid[..., 1].copy(), cv2.INTER_LINEAR)
    return value.reshape(-1)[:len(uv)], inside


def _grid_points(width, depth, pitch, step):
    xs, ys = np.arange(0, width + .1, step), np.arange(0, depth + .1, step)
    pts = [(x, y, 0) for x in np.arange(0, width + .1, pitch) for y in ys]
    pts += [(x, y, 0) for y in np.arange(0, depth + .1, pitch) for x in xs]
    return np.array(pts, float)


def grid_score(camera, features, width, depth):
    """方眼の線との一致度。合っていれば 0.5 以上、ずれていれば 0 に近い"""
    _, line, green = features
    on = _grid_points(width, depth, 10.0, 1.0)
    off = _grid_points(width - 5, depth - 5, 10.0, 1.0) + [2.5, 2.5, 0]
    values = []
    for pts in (on, off):
        uv, z = camera.project(pts)
        value, inside = _sample(line, uv)
        near, _ = _sample(green, uv)
        ok = inside & (near > .35) & (z > 1)
        if ok.sum() < 80:
            return 0.0
        values.append(value[ok].mean())
    return float(values[0] - values[1])


def fit_grid(camera, features, width, depth):
    """おおよその位置から、方眼の線にぴったり合うまで動かす（ガウス・ニュートン法）"""
    dist, _, green = features
    pts = _grid_points(width, depth, 5.0, 2.0)
    unit = float(max(dist.shape)) / 1600.0
    p = np.r_[camera.rot, camera.move / 100.0]
    k = camera.k

    def _value(q, image, limit):
        cam = Camera(dist.shape, k[0, 0], q[:3], q[3:] * 100.0)
        uv, z = cam.project(pts)
        value, inside = _sample(image, uv)
        near, _ = _sample(green, uv)
        return np.where(inside & (near > .3) & (z > 1), value, limit * .6)

    for limit in (14 * unit, 8 * unit, 4 * unit, 3 * unit):
        image = cv2.GaussianBlur(np.minimum(dist, limit).astype(np.float32), (0, 0), 1)
        r = _value(p, image, limit)
        cost, damp = float((r * r).sum()), 1e-2
        for _ in range(12):
            jac = np.empty((len(r), 6))
            for i in range(6):
                d = np.zeros(6)
                d[i] = 2e-3
                jac[:, i] = (_value(p + d, image, limit) - _value(p - d, image, limit)) / 4e-3
            a, g = jac.T @ jac, jac.T @ r
            step = np.linalg.solve(a + np.diag(np.diag(a) * damp + 1e-6), -g)
            r2 = _value(p + step, image, limit)
            cost2 = float((r2 * r2).sum())
            if cost2 < cost:
                gain = (cost - cost2) / max(cost, 1e-9)
                p, r, cost, damp = p + step, r2, cost2, damp * .4
                if gain < 1e-4:
                    break
            else:
                damp *= 6
                if damp > 1e4:
                    break
    return Camera(dist.shape, k[0, 0], p[:3], p[3:] * 100.0)


# ---------------------------------------------------------------- 自動の位置合わせ
EDGE = 4.5            # マットの縁から方眼の枠までの幅 [mm]
TEXT_BOX = (30.0, 20.0)   # 文字の入った、方眼のない四角の大きさ


def _mat_outline(features):
    """写真に写っているマットの範囲。戻り値: (輪郭の点, 凸の外形, 縮小率, 縮小後の大きさ)"""
    h, w = features[2].shape[:2]
    small = 600.0 / max(h, w)
    green = cv2.resize(features[2], None, fx=small, fy=small, interpolation=cv2.INTER_AREA)
    mask = (green > .5).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count < 2:
        return None
    sizes = stats[1:, 4]
    keep = np.isin(labels, 1 + np.flatnonzero(sizes > sizes.max() * .05)).astype(np.uint8)
    points = np.concatenate([c for c in cv2.findContours(keep, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]])
    return points, cv2.convexHull(points), small, mask.shape


def _mat_lines(image, features):
    """マットの縁に当たる直線の一覧 [(点, 向き), ...]。写真の端で切れた部分は除く"""
    outline = _mat_outline(features)
    if outline is None:
        return []
    points, hull, small, shape = outline
    hull = cv2.approxPolyDP(hull, 3.0, True).reshape(-1, 2).astype(float)
    contour = points.reshape(-1, 2).astype(float)
    sh, sw = shape
    found = []
    for a, b in zip(hull, np.roll(hull, -1, 0)):
        length = np.linalg.norm(b - a)
        middle = (a + b) / 2
        if length < 40 or min(middle[0], middle[1], sw - 1 - middle[0], sh - 1 - middle[1]) < 4:
            continue
        # 実際の縁の点に直線を当て直す（物に隠れてできた見せかけの辺は、点が少ないので落ちる）
        normal = np.array([a[1] - b[1], b[0] - a[0]]) / length
        near = contour[(np.abs((contour - a) @ normal) < 4)
                       & ((contour - a) @ (b - a) > 0) & ((contour - b) @ (a - b) > 0)]
        if len(near) < length * .45:
            continue
        vx, vy, x0, y0 = cv2.fitLine(near.astype(np.float32), cv2.DIST_HUBER, 0, .01, .01).ravel()
        found.append((len(near), np.array([x0, y0]) / small, np.array([vx, vy])))
    found.sort(key=lambda f: -f[0])
    merged = []
    for _, p, v in found:       # ほぼ同じ直線は1本にまとめる
        if all(abs(v @ v2) < .985 or abs((p - p2) @ np.array([-v2[1], v2[0]])) > 25 for p2, v2 in merged):
            merged.append((p, v))
    return merged[:6]


def _box_contrast(camera, features, width, depth, corner):
    """枠の角の四角の中に、方眼の線があるか。corner 0=文字があるはずの角、1=その反対の角"""
    bw, bd = TEXT_BOX
    xs, ys = np.arange(2, bw - 1), np.arange(2, bd - 1)
    on = [(x, y) for x in np.arange(10, bw, 10) for y in ys] + [(x, 10.0) for x in xs]
    off = [(x + 2.5, y) for x in np.arange(10, bw, 10) for y in ys] + [(x, 12.5) for x in xs]
    values = []
    for pts in (on, off):
        pts = np.array([(x, depth - y, 0) if corner == 0 else (width - x, y, 0) for x, y in pts], float)
        uv, z = camera.project(pts)
        value, inside = _sample(features[1], uv)
        near, _ = _sample(features[2], uv)
        ok = inside & (z > 1) & (near > .3)
        if ok.sum() < len(pts) * .6:
            return None
        values.append(value[ok].mean())
    return float(values[0] - values[1])


def settle_direction(camera, features, width, depth):
    """180度の取り違えを、文字の四角の位置で直す。戻り値: (Camera, 向きが確かか)"""
    here = _box_contrast(camera, features, width, depth, 0)
    there = _box_contrast(camera, features, width, depth, 1)
    turn = None
    if here is not None and there is not None:
        if abs(here - there) > .08:
            turn = there < here
    elif here is not None:
        turn = False if here < .14 else True if here > .28 else None
    elif there is not None:
        turn = True if there < .14 else False if there > .28 else None
    return (turn_around(camera, width, depth) if turn else camera), turn is not None


def turn_around(camera, width, depth):
    """マットを180度回したときのカメラ"""
    rot = cv2.Rodrigues(camera.rot)[0]
    move = rot @ np.array([width, depth, 0.0]) + camera.move
    shape = (int(round(camera.k[1, 2] * 2)), int(round(camera.k[0, 2] * 2)))
    return Camera(shape, camera.k[0, 0], cv2.Rodrigues(rot @ np.diag([-1.0, -1.0, 1.0]))[0], move)


def text_patch(image, camera, depth, margin=0.0):
    """文字の四角を真上から見た画像に直す。写真に写っていなければ None"""
    bw, bd = TEXT_BOX
    xs = np.arange(-margin, bw + margin, .25)
    ys = np.arange(-margin, bd + margin, .25)
    gx, gy = np.meshgrid(xs, depth - ys)
    uv, z = camera.project(np.stack([gx.ravel(), gy.ravel(), np.zeros(gx.size)], 1))
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    value, inside = _sample(gray, uv)
    if (inside & (z > 1)).mean() < .9:
        return None
    return cv2.GaussianBlur(value.reshape(gx.shape).astype(np.float32), (0, 0), 1.5)


def same_direction(items, width, depth):
    """何枚かの写真の向きをそろえる。items: [(写真, Camera, 向きが確かか), ...]

    マットに印刷された文字の見え方を、写真どうしで比べる。戻り値: [(Camera, 確かか), ...]
    """
    patches = []
    for image, camera, _ in items:
        both = [camera, turn_around(camera, width, depth)]
        patches.append([(c, text_patch(image, c, depth), text_patch(image, c, depth, 1.5)) for c in both])

    def _alike(small, large):
        if small is None or large is None:
            return None
        return float(cv2.matchTemplate(large, small, cv2.TM_CCOEFF_NORMED).max())

    # 向きの組み合わせごとの似ている度合いを足し、全体で一番つじつまが合う向きを探す
    n = len(items)
    pull = np.zeros((n, n))
    for i in range(n):
        for j in range(i):
            v = [[_alike(patches[i][a][1], patches[j][b][2]) for b in (0, 1)] for a in (0, 1)]
            same = [x for x in (v[0][0], v[1][1]) if x is not None]
            cross = [x for x in (v[0][1], v[1][0]) if x is not None]
            if same and cross:
                pull[i, j] = pull[j, i] = max(same) - max(cross)
    sign = np.ones(n)
    for _ in range(20):
        old = sign.copy()
        for i in range(n):
            total = pull[i] @ sign
            if total:
                sign[i] = np.sign(total)
        if (old == sign).all():
            break
    # 全体が逆さまでないかは、1枚ごとに確かだった写真の多数決で決める
    if sum(s for s, (_, _, sure) in zip(sign, items) if sure) < 0:
        sign = -sign
    out = []
    for i, (_, camera, sure) in enumerate(items):
        firm = abs(pull[i] @ sign) > .15
        out.append((camera if sign[i] > 0 or not firm else patches[i][1][0], bool(firm or sure)))
    return out


def _corner_starts(shape, focal, features, line_a, line_b, count=6):
    """マットの隣り合う2辺から、カメラの位置の候補を作る（どの角かはまだ決めない）

    2本の線の交点が角になる。残る「傾き」と「距離」を総当たりし、方眼の線に合うものを選ぶ。
    戻り値: [(角の位置, 辺の向き p, 辺の向き q), ...]。p, q は角からマットの内側へ向かう
    """
    dist, _, green = features
    h, w = shape[:2]

    def _plane(line):
        p, v = line
        a = np.array([(p[0] - w / 2) / focal, (p[1] - h / 2) / focal, 1.0])
        b = np.array([(p[0] + v[0] * 500 - w / 2) / focal, (p[1] + v[1] * 500 - h / 2) / focal, 1.0])
        n = np.cross(a, b)
        return n / np.linalg.norm(n)

    na, nb = _plane(line_a), _plane(line_b)
    ray = np.cross(na, nb)
    if np.linalg.norm(ray) < .05:
        return []
    ray /= np.linalg.norm(ray)
    if abs(ray[2]) < .2:
        return []
    ray = ray if ray[2] > 0 else -ray
    angle = np.arange(0, 2 * np.pi, np.pi / 90)
    da = np.cos(angle)[:, None] * ray + np.sin(angle)[:, None] * np.cross(na, ray)
    db = np.cross(da, nb)
    size = np.linalg.norm(db, axis=1)
    da, db = da[size > .05], db[size > .05] / size[size > .05][:, None]
    da, db = np.concatenate([da, da]), np.concatenate([db, -db])
    normal = np.cross(da, db)
    flip = normal @ ray > 0          # 上面がカメラを向く並びにそろえる
    p, q = np.where(flip[:, None], db, da), np.where(flip[:, None], da, db)
    slope = np.abs(normal @ ray)
    keep = slope > .08
    p, q = p[keep], q[keep]
    if not len(p):
        return []

    limit = 9.0 * max(h, w) / 1200.0
    image = np.minimum(dist, limit).astype(np.float32)
    grid = _grid_points(60, 60, 10.0, 5.0)[:, :2] + EDGE
    found = []
    for far in 80.0 * 1.035 ** np.arange(70):
        cam = far * ray + p[:, None] * grid[None, :, :1] + q[:, None] * grid[None, :, 1:]
        z = cam[..., 2]
        uv = cam[..., :2] / np.maximum(z, 1.0)[..., None] * focal + [w / 2.0, h / 2.0]
        value, inside = _sample(image, uv.reshape(-1, 2))
        near, _ = _sample(green, uv.reshape(-1, 2))
        ok = (inside & (near > .3)).reshape(z.shape) & (z > 1)
        n = ok.sum(1)
        mean = (value.reshape(z.shape) * ok).sum(1) / np.maximum(n, 1)
        cost = np.where(n > len(grid) * .12, mean - limit * .12 * n / len(grid), 9e9)
        for i in np.argsort(cost)[:4]:
            if cost[i] < 9e8:
                found.append((cost[i], far * ray, p[i], q[i]))
    found.sort(key=lambda f: f[0])
    return [f[1:] for f in found[:count]]


def _corner_cameras(shape, focal, corner, p, q, width, depth):
    """見つけた角が、マットの4つの角のどれかである場合のカメラ4つ"""
    e = EDGE
    for x_axis, y_axis, x, y in (
        (p, q, -e, -e), (-q, p, width + e, -e), (-p, -q, width + e, depth + e), (q, -p, -e, depth + e),
    ):
        rot = np.stack([x_axis, y_axis, np.cross(x_axis, y_axis)], 1)
        yield Camera(shape, focal, cv2.Rodrigues(rot)[0], corner - rot @ np.array([x, y, 0.0]))


def outline_match(camera, outline, width, depth):
    """マットの外形が、写真に写っている範囲とどれだけ重なるか（1 なら完全に一致）"""
    _, hull, small, (sh, sw) = outline
    e = EDGE
    corners = np.array([[-e, -e, 0], [width + e, -e, 0], [width + e, depth + e, 0], [-e, depth + e, 0]], float)
    uv, z = camera.project(corners)
    if (z < 1).any() or np.abs(uv).max() > 1e5:
        return 0.0
    quad = (uv * small).astype(np.float32)
    frame = np.array([[0, 0], [sw - 1, 0], [sw - 1, sh - 1], [0, sh - 1]], np.float32)
    inside, part = cv2.intersectConvexConvex(quad, frame)
    if inside < 100 or part is None:
        return 0.0
    hull = hull.reshape(-1, 2).astype(np.float32)
    both, _ = cv2.intersectConvexConvex(part, hull)
    match = float(both / (inside + cv2.contourArea(hull) - both))
    return match if match < 1.005 else 0.0


def _nudge(camera, features, outline, width, depth, count=500):
    """少しずつずらした位置を多数試し、方眼に一番合うところから合わせ直す"""
    dist, _, green = features
    pts = _grid_points(width, depth, 10.0, 5.0)
    limit = 9.0 * max(dist.shape) / 1200.0
    image = np.minimum(dist, limit).astype(np.float32)
    rng = np.random.default_rng(1)
    far = np.linalg.norm(camera.move)
    focal = camera.k[0, 0]
    # 方眼の真ん中を軸に動かす（見えている場所を保ったまま、傾きと距離だけを変えられる）
    middle = np.array([width / 2, depth / 2, 0.0])
    rot = cv2.Rodrigues(camera.rot)[0]
    base = rot @ middle + camera.move
    found = []
    for i in range(count):
        size = (.4, 1.0, 1.8)[i % 3]
        turn = cv2.Rodrigues(rng.normal(0, .02 * size, 3))[0] @ rot
        center = base * (1 + rng.normal(0, .015 * size)) + rng.normal(0, 2.5 * size, 3) * [1, 1, 0]
        moved = Camera(dist.shape, focal, cv2.Rodrigues(turn)[0], center - turn @ middle)
        uv, z = moved.project(pts)
        value, inside = _sample(image, uv)
        near, _ = _sample(green, uv)
        ok = inside & (near > .3) & (z > 1)
        if ok.sum() > len(pts) * .1:
            found.append((value[ok].mean(), i, moved))
    found.sort(key=lambda f: f[:2])
    best = (grid_score(camera, features, width, depth), camera)
    for _, _, moved in found[:5]:
        if abs(np.linalg.norm(moved.move) / far - 1) > .2:
            continue
        fitted = fit_grid(moved, features, width, depth)
        score = grid_score(fitted, features, width, depth)
        if score > best[0] and outline_match(fitted, outline, width, depth) > .75:
            best = (score, fitted)
        if best[0] > .5:
            break
    return best[1], best[0]


def auto_camera(image, focal, features, width, depth):
    """写真だけからカメラを求める。戻り値: (Camera, 一致度, 向きが確かか) または None"""
    from itertools import combinations
    outline = _mat_outline(features)
    if outline is None:
        return None
    lines = _mat_lines(image, features)[:4]
    starts = []
    for a, b in combinations(lines, 2):
        for corner, p, q in _corner_starts(image.shape, focal, features, a, b, 40):
            # 180度回した2つは外形が同じなので、縦長と横長だけを比べる
            for camera in list(_corner_cameras(image.shape, focal, corner, p, q, width, depth))[:2]:
                match = outline_match(camera, outline, width, depth)
                if match > .6:
                    starts.append((match, camera))
    starts.sort(key=lambda s: -s[0])
    tried, results, best = [], [], None
    for match, camera in starts:
        where = camera.position()
        if any(np.linalg.norm(where - t) < 10 for t in tried):
            continue
        tried.append(where)
        fitted = fit_grid(camera, features, width, depth)
        score = grid_score(fitted, features, width, depth)
        match = outline_match(fitted, outline, width, depth)
        results.append((0, score, match, fitted))
        if best is None or score + match > best[0]:
            best = (score + match, score, match, fitted)
        if len(tried) >= 10 or (score > .45 and match > .93):
            break
    if best is None:
        return None
    if best[1] < .42:
        ranked = sorted(results, key=lambda r: -(r[1] + r[2]))[:2] + sorted(results, key=lambda r: -r[2])[:1]
        for camera in {id(r[3]): r[3] for r in ranked if r[2] > .75}.values():
            fitted, score = _nudge(camera, features, outline, width, depth)
            match = outline_match(fitted, outline, width, depth)
            if score + match > best[0]:
                best = (score + match, score, match, fitted)
            if score > .4:
                break
    if best[1] < .3 or best[2] < (.78 if best[1] > .4 else .88):
        return None
    camera, sure = settle_direction(best[3], features, width, depth)
    return camera, best[1], sure


# ---------------------------------------------------------------- 輪郭の切り抜き
def cut_out(image, camera, width, depth, height, strength=50):
    """物の部分を 255、それ以外を 0 にする。strength (0〜100) が大きいほど物を広く取る"""
    h, w = image.shape[:2]
    small = 520.0 / max(h, w)
    img = cv2.resize(image, None, fx=small, fy=small, interpolation=cv2.INTER_AREA)
    sh, sw = img.shape[:2]

    # 物がありうる範囲: マットの上の箱を写真に写した形
    box = np.array([[x, y, z] for x in (0, width) for y in (0, depth) for z in (0, height)], float)
    uv, z = camera.project(box)
    if (z < 1).any():
        return np.zeros((h, w), np.uint8)
    region = np.zeros((sh, sw), np.uint8)
    cv2.fillConvexPoly(region, cv2.convexHull((np.clip(uv * small, -5000, 5000)).astype(np.int32)), 1)

    # マットの面: 枠より少し広い範囲で、緑の地と白い線を「物ではない」とみなす
    plate = np.array([[-8, -8, 0], [width + 8, -8, 0], [width + 8, depth + 8, 0], [-8, depth + 8, 0]], float)
    uv, _ = camera.project(plate)
    on_mat = np.zeros((sh, sw), np.uint8)
    cv2.fillConvexPoly(on_mat, np.clip(uv * small, -5000, 5000).astype(np.int32), 1)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    # マットの色はその写真から測る（照明や、物が出す光の色に左右されにくくする）
    base = (cv2.inRange(hsv, (65, 60, 40), (105, 255, 190)) > 0) & (on_mat > 0)
    if base.sum() < 50:
        return np.zeros((h, w), np.uint8)
    hue = float(np.median(hsv[..., 0][base]))
    green = (np.abs(hsv[..., 0] - hue) <= 6) & (hsv[..., 1] >= 60) & (hsv[..., 2] >= 26) & (hsv[..., 2] <= 185)
    green &= on_mat > 0
    green = cv2.morphologyEx(green.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
    grown = cv2.morphologyEx(green.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)) > 0

    level = 34 + (strength - 50) * 0.5
    dark = (lab[..., 0] < level * 2.0) & (np.abs(lab[..., 1] - 128) < 9 + strength * .06)
    mask = np.full((sh, sw), cv2.GC_PR_BGD, np.uint8)
    mask[dark & (region > 0) & ~grown] = cv2.GC_PR_FGD
    mask[~dark & (on_mat > 0) & ~grown] = cv2.GC_PR_FGD
    mask[(region == 0) | grown] = cv2.GC_BGD
    if (mask == cv2.GC_PR_FGD).sum() < 50:
        return np.zeros((h, w), np.uint8)
    cv2.grabCut(img, mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 3, cv2.GC_INIT_WITH_MASK)
    out = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    # コードなどの細い部分を落とし、一番大きいかたまりだけ残して穴を埋める
    ksize = max(3, int(max(sh, sw) * .024) | 1)
    out = cv2.morphologyEx(out, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(out)
    if count < 2:
        return np.zeros((h, w), np.uint8)
    out = (labels == 1 + int(np.argmax(stats[1:, 4]))).astype(np.uint8)
    contours, _ = cv2.findContours(out, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = np.zeros_like(out)
    cv2.drawContours(out, contours, -1, 255, -1)
    out = cv2.resize(cv2.GaussianBlur(out, (0, 0), 1.0), (w, h), interpolation=cv2.INTER_LINEAR)
    return ((out > 127) * 255).astype(np.uint8)


# ---------------------------------------------------------------- 立体化
def _agreement(points, views, chunk=500000):
    """各点が「物の中」に写っている写真の割合。点が写っていない写真は数えない"""
    total = np.zeros(len(points), np.float32)
    seen = np.zeros(len(points), np.float32)
    for camera, soft in views:
        for i in range(0, len(points), chunk):
            uv, z = camera.project(points[i:i + chunk])
            value, inside = _sample(soft, uv)
            inside &= z > 1
            total[i:i + chunk] += np.where(inside, value, 0)
            seen[i:i + chunk] += inside
    return total / np.maximum(seen, 1), seen


def carve(views, width, depth, height, detail=1.2, tolerance=0.12, progress=None):
    """輪郭から立体を削り出す。views = [(Camera, 輪郭), ...]。戻り値: (頂点, 三角形)"""
    soft = [(c, cv2.GaussianBlur(m, (0, 0), 1.2).astype(np.float32) / 255.0) for c, m in views]
    level = 1.0 - tolerance
    need = max(2, len(views) * 0.4)

    def _grid(lo, hi, step):
        axes = [np.arange(a, b + step * .5, step) for a, b in zip(lo, hi)]
        mesh = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
        return axes, mesh

    axes, pts = _grid((0, 0, 1), (width, depth, height), 4.0)
    value, seen = _agreement(pts, soft)
    keep = pts[(value > level - .1) & (seen >= need)]
    if not len(keep):
        return None
    if progress:
        progress(35)
    lo = np.maximum(keep.min(0) - 6, (-5, -5, 0))
    hi = keep.max(0) + 6
    axes, pts = _grid(lo, hi, detail)
    value, seen = _agreement(pts, soft)
    value[seen < need] = 0
    field = value.reshape([len(a) for a in axes])
    if progress:
        progress(70)
    field = field.astype(np.float32)
    for _ in range(3):      # 縦・横・高さの順に、軽くならす
        shape = field.shape
        field = cv2.GaussianBlur(field.reshape(shape[0], -1), (1, 5), 0.8).reshape(shape).transpose(1, 2, 0)
    field = np.pad(_largest(field, level), 1, constant_values=0.0)
    verts, faces = marching_tetrahedra(field, level)
    verts = (verts - 1) * detail + lo
    verts[:, 2] = np.maximum(verts[:, 2], 0.0)
    return smooth(verts, faces, 6), faces


def _largest(field, level):
    """一番大きいかたまり以外を消す"""
    try:
        from scipy import ndimage
    except ImportError:
        return field
    label, count = ndimage.label(field > level)
    if count < 2:
        return field
    sizes = np.bincount(label.ravel())
    sizes[0] = 0
    return np.where((label > 0) & (label != int(np.argmax(sizes))), level - .05, field)


def marching_tetrahedra(field, level):
    """立方体を6つの四面体に分けて面を張る。穴のない閉じた面になる"""
    nx, ny, nz = field.shape
    index = np.arange(field.size).reshape(field.shape)
    corner = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 1), (1, 1, 1)]
    cube = np.stack([index[x:nx - 1 + x, y:ny - 1 + y, z:nz - 1 + z].ravel() for x, y, z in corner], 1)
    flat = field.ravel()
    inside = flat > level
    count = inside[cube].sum(1)
    cube = cube[(count > 0) & (count < 8)]
    tets = np.concatenate([cube[:, t] for t in (
        (0, 1, 3, 7), (0, 3, 2, 7), (0, 2, 6, 7), (0, 6, 4, 7), (0, 4, 5, 7), (0, 5, 1, 7))])
    code = (inside[tets] * [1, 2, 4, 8]).sum(1)
    triangles = []
    for c in range(1, 15):
        group = tets[code == c]
        if not len(group):
            continue
        ins = [i for i in range(4) if c >> i & 1]
        out = [i for i in range(4) if not c >> i & 1]
        if len(ins) == 1:
            tris = [[(ins[0], o) for o in out]]
        elif len(ins) == 3:
            tris = [[(i, out[0]) for i in ins]]
        else:
            a, b, d, e = (ins[0], out[0]), (ins[0], out[1]), (ins[1], out[1]), (ins[1], out[0])
            tris = [[a, b, d], [a, d, e]]
        for tri in tris:
            edges = np.stack([group[:, list(e)] for e in tri], 1)
            triangles.append((edges, group[:, ins[0]]))
    edges = np.concatenate([t[0] for t in triangles])
    inner = np.concatenate([t[1] for t in triangles])
    pairs = np.sort(edges, axis=2).reshape(-1, 2)
    unique, inverse = np.unique(pairs[:, 0] * field.size + pairs[:, 1], return_inverse=True)
    a, b = unique // field.size, unique % field.size
    t = (level - flat[a]) / np.where(flat[a] == flat[b], 1, flat[b] - flat[a])
    pa = np.stack(np.unravel_index(a, field.shape), 1).astype(float)
    pb = np.stack(np.unravel_index(b, field.shape), 1).astype(float)
    verts = pa + (pb - pa) * np.clip(t, .001, .999)[:, None]
    faces = inverse.reshape(-1, 3)
    # 外向きにそろえる: 内側の点が裏に来るようにする
    v0, v1, v2 = verts[faces[:, 0]], verts[faces[:, 1]], verts[faces[:, 2]]
    ref = np.stack(np.unravel_index(inner, field.shape), 1).astype(float)
    side = np.einsum("ij,ij->i", np.cross(v1 - v0, v2 - v0), ref - v0)
    faces[side > 0] = faces[side > 0][:, ::-1]
    return verts, faces


def smooth(verts, faces, rounds):
    """体積をほぼ保ったまま表面をなめらかにする。底面の高さは変えない"""
    e = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    n = np.bincount(e[:, 0], minlength=len(verts)).astype(float)[:, None]
    floor = verts[:, 2] < verts[:, 2].min() + 1e-6
    for i in range(rounds * 2):
        mean = np.stack([np.bincount(e[:, 0], verts[e[:, 1], k], len(verts)) for k in range(3)], 1) / n
        move = (mean - verts) * (0.5 if i % 2 == 0 else -0.52)
        move[floor, 2] = 0
        verts = verts + move
    return verts
