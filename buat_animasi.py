#!/usr/bin/env python3
"""Render a narrated, vertical pixel-art cat-facts video."""

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont


WIDTH, HEIGHT = 360, 640
OUTPUT_WIDTH, OUTPUT_HEIGHT = 720, 1280
FPS = 24
SAMPLE_RATE = 44100
CHANNELS = 2
TARGET_DURATION = 90.0
SILENCE_SECONDS = 0.55
END_HOLD_SECONDS = 2.0
VOICE = "id-ID-ArdiNeural"

SECTIONS = [
    {
        "kind": "intro",
        "title": "MIAU, INI SERU!",
        "caption": "Enam fakta kecil, satu teman berbulu.",
        "speech": "Hai, guys! Gas jalan-jalan bareng si oren. Nih, enam fakta kucing yang bikin kamu bilang: kok bisa?",
        "action": "chase",
        "scene": "street",
    },
    {
        "kind": "fact",
        "title": "RADAR TELINGA",
        "caption": "Setiap telinga punya 32 otot dan bisa berputar hingga sekitar 180 derajat.",
        "speech": "Telinga kucing punya sekitar tiga puluh dua otot. Bisa muter hampir seratus delapan puluh derajat, masing-masing sendiri. Makanya suara snack dari jauh langsung ketahuan!",
        "action": "ears",
        "scene": "building",
    },
    {
        "kind": "fact",
        "title": "DENGKURAN UNIK",
        "caption": "Dengkur kucing bergetar sekitar 25 sampai 150 hertz.",
        "speech": "Dengkuran kucing bergetar sekitar dua puluh lima sampai seratus lima puluh hertz. Biasanya mereka mendengkur saat santai, kadang juga buat nenangin diri. Gemas, ya?",
        "action": "purr",
        "scene": "house",
    },
    {
        "kind": "fact",
        "title": "HIDUNG BERMOTIF",
        "caption": "Pola hidung tiap kucing punya susunan yang unik.",
        "speech": "Pola di hidung kucing itu unik, mirip sidik jari. Jadi tiap hidung punya motif sendiri. Coba lihat si oren lagi sibuk ngendus-ngendus!",
        "action": "sniff",
        "scene": "street",
    },
    {
        "kind": "fact",
        "title": "LONCATAN HEBAT",
        "caption": "Kucing dapat melompat sekitar enam kali panjang tubuhnya.",
        "speech": "Kucing dewasa yang sehat bisa melompat sampai sekitar lima atau enam kali panjang tubuhnya. Dari atap rumah, hop! Bisa lanjut mendarat di dahan pohon.",
        "action": "jump",
        "scene": "roof",
    },
    {
        "kind": "fact",
        "title": "KUMIS SUPER PEKA",
        "caption": "Kumis membantu membaca ruang dan merasakan sekitar.",
        "speech": "Kumis itu sensor, bukan aksesori. Bantu kucing ngerasain benda dekat wajah dan perubahan udara. Jadi jangan dipotong, ya. Itu alat navigasinya!",
        "action": "whiskers",
        "scene": "house",
    },
    {
        "kind": "fact",
        "title": "TUKANG TIDUR",
        "caption": "Banyak kucing tidur 12–16 jam sehari; kebiasaan tiap kucing berbeda.",
        "speech": "Habis keliling, waktunya rebahan. Banyak kucing tidur sekitar dua belas sampai enam belas jam sehari. Durasi tiap kucing beda-beda, tergantung umur dan kebiasaannya.",
        "action": "nap",
        "scene": "tree",
    },
    {
        "kind": "outro",
        "title": "KUCING PENUH KEJUTAN!",
        "caption": "Fakta mana yang paling bikin kamu kaget?",
        "speech": "Nah, itu dia! Dari radar telinga sampai aksi parkour. Fakta mana yang paling bikin kamu melongo? Tulis di komentar, ya. Dadah!",
        "action": "celebrate",
        "scene": "street",
    },
]

COLORS = {
    "background": (18, 19, 51),
    "panel": (31, 34, 75),
    "panel_edge": (83, 91, 157),
    "white": (247, 241, 220),
    "muted": (174, 184, 222),
    "cyan": (94, 226, 232),
    "pink": (255, 143, 180),
    "yellow": (255, 213, 102),
    "orange": (230, 147, 84),
    "dark": (45, 37, 61),
    "cat": (239, 167, 93),
    "cat_light": (255, 205, 132),
    "cat_dark": (180, 103, 65),
    "grass": (45, 59, 83),
}


def load_font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    candidates = [
        Path("/usr/share/fonts/truetype/dejavu") / name,
        Path("/usr/share/fonts/truetype/liberation2") / name,
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size=size)
    return ImageFont.load_default()


FONT_SMALL = load_font(10, bold=True)
FONT_HEADER = load_font(13, bold=True)
FONT_TITLE = load_font(19, bold=True)
FONT_BODY = load_font(13)
FONT_TINY = load_font(9, bold=True)


def wrap_text(draw, text, font, max_width):
    lines, line = [], ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if line and draw.textlength(candidate, font=font) > max_width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def draw_pixel_cat(action, progress, clock, facing):
    """Draw a small, blocky cat; its pose follows the active fact."""
    sprite = Image.new("RGBA", (112, 88), (0, 0, 0, 0))
    d = ImageDraw.Draw(sprite)
    fur, light, shade, ink = (
        COLORS["cat"],
        COLORS["cat_light"],
        COLORS["cat_dark"],
        COLORS["dark"],
    )
    bob = round(math.sin(clock * 5) * 2)
    jumping = action == "jump"
    sleeping = action == "nap"
    ear_twitch = action == "ears" and math.sin(clock * 12) > 0.15
    if facing in ("front", "back"):
        body_bob = bob if not sleeping else 0
        d.rectangle((31, 40 + body_bob, 81, 72 + body_bob), fill=fur)
        d.rectangle((39, 38 + body_bob, 73, 68 + body_bob), fill=light if facing == "front" else fur)
        d.rectangle((34, 17 + body_bob, 79, 53 + body_bob), fill=fur)
        d.polygon([(34, 29 + body_bob), (36, 7 + body_bob), (51, 22 + body_bob)], fill=fur)
        d.polygon([(63, 22 + body_bob), (79, 7 + body_bob), (80, 31 + body_bob)], fill=fur)
        d.polygon([(38, 21 + body_bob), (38, 13 + body_bob), (45, 21 + body_bob)], fill=COLORS["pink"])
        d.polygon([(69, 21 + body_bob), (77, 13 + body_bob), (76, 23 + body_bob)], fill=COLORS["pink"])
        for x in (43, 53, 63):
            d.rectangle((x, 43 + body_bob, x + 3, 54 + body_bob), fill=shade)
        if facing == "front":
            d.rectangle((44, 32 + body_bob, 50, 38 + body_bob), fill=ink)
            d.rectangle((64, 32 + body_bob, 70, 38 + body_bob), fill=ink)
            d.rectangle((55, 39 + body_bob, 60, 43 + body_bob), fill=COLORS["pink"])
            for offset in (-5, 0, 5):
                d.line((54, 42 + body_bob, 38, 40 + offset + body_bob), fill=COLORS["white"], width=1)
                d.line((61, 42 + body_bob, 77, 40 + offset + body_bob), fill=COLORS["white"], width=1)
        else:
            for x in (45, 62):
                d.rectangle((x, 28 + body_bob, x + 6, 32 + body_bob), fill=shade)
            d.line((55, 68 + body_bob, 56, 83 + body_bob, 60, 86 + body_bob), fill=shade, width=8)
        d.rectangle((34, 67 + body_bob, 45, 82 + body_bob), fill=fur)
        d.rectangle((66, 67 + body_bob, 77, 82 + body_bob), fill=fur)
        return sprite
    body_y = 38 + (3 if sleeping else 0) + (bob if not jumping else 0)
    head_y = 17 + (3 if sleeping else 0) + (bob if not jumping else 0)
    if jumping:
        body_y += 4
    # Tail follows the movement instead of staying rigid.
    tail_lift = math.sin(clock * 7) * 8
    d.line(
        [
            (25, body_y + 17),
            (14, body_y + 14),
            (9, body_y + 5 - round(tail_lift)),
            (4, body_y + 3 - round(tail_lift)),
        ],
        fill=shade,
        width=9,
    )
    d.rectangle((19, body_y + 7, 77, body_y + 30), fill=fur)
    d.rectangle((28, body_y + 3, 64, body_y + 34), fill=fur)
    d.rectangle((25, body_y + 10, 70, body_y + 26), fill=light)
    # Head and its pointy pixel ears.
    d.rectangle((62, head_y + 8, 103, head_y + 39), fill=fur)
    d.rectangle((70, head_y + 3, 96, head_y + 44), fill=fur)
    if ear_twitch:
        d.polygon([(67, head_y + 10), (69, head_y - 4), (80, head_y + 7)], fill=fur)
    else:
        d.polygon([(67, head_y + 12), (69, head_y - 7), (83, head_y + 4)], fill=fur)
    d.polygon([(88, head_y + 5), (102, head_y - 5), (101, head_y + 14)], fill=fur)
    d.polygon([(71, head_y + 5), (70, head_y + 1), (77, head_y + 6)], fill=COLORS["pink"])
    d.polygon([(94, head_y + 7), (99, head_y + 3), (98, head_y + 11)], fill=COLORS["pink"])
    # Stripes and legs keep the silhouette readable at pixel-art scale.
    d.rectangle((39, body_y + 6, 43, body_y + 13), fill=shade)
    d.rectangle((52, body_y + 5, 56, body_y + 12), fill=shade)
    if jumping:
        for x in (29, 66):
            d.rectangle((x, body_y + 27, x + 7, body_y + 39), fill=fur)
        d.rectangle((30, body_y + 36, 39, body_y + 39), fill=light)
        d.rectangle((65, body_y + 36, 74, body_y + 39), fill=light)
    else:
        d.rectangle((27, body_y + 25, 38, body_y + 37), fill=fur)
        d.rectangle((62, body_y + 25, 73, body_y + 37), fill=fur)
        d.rectangle((26, body_y + 34, 40, body_y + 38), fill=light)
        d.rectangle((61, body_y + 34, 75, body_y + 38), fill=light)
    # Face turns sleepy for the nap; otherwise the cat tracks the action.
    if sleeping:
        d.line((82, head_y + 26, 87, head_y + 26), fill=ink, width=2)
        d.line((94, head_y + 26, 99, head_y + 26), fill=ink, width=2)
    else:
        blink = int(clock * 2) % 7 == 0
        if blink:
            d.line((81, head_y + 24, 86, head_y + 24), fill=ink, width=2)
            d.line((94, head_y + 24, 99, head_y + 24), fill=ink, width=2)
        else:
            d.rectangle((81, head_y + 21, 85, head_y + 27), fill=ink)
            d.rectangle((94, head_y + 21, 98, head_y + 27), fill=ink)
    d.rectangle((88, head_y + 31, 92, head_y + 34), fill=COLORS["pink"])
    if action in ("whiskers", "sniff"):
        whisker_length = 20 if action == "whiskers" else 13
        for offset in (-5, 0, 5):
            d.line(
                (91, head_y + 32, 91 + whisker_length, head_y + 32 + offset),
                fill=COLORS["white"],
                width=1,
            )
    else:
        d.line((91, head_y + 32, 102, head_y + 30), fill=COLORS["white"], width=1)
        d.line((91, head_y + 32, 103, head_y + 35), fill=COLORS["white"], width=1)
    if sleeping:
        for mark in range(3):
            d.rectangle((4 + mark * 7, 7 + mark * 8, 8 + mark * 7, 12 + mark * 8), fill=COLORS["cyan"])
    return sprite


def draw_background(frame, clock, scene, camera):
    d = ImageDraw.Draw(frame)
    colors = {
        "street": (53, 78, 118),
        "building": (39, 57, 91),
        "house": (110, 75, 74),
        "roof": (75, 61, 105),
        "tree": (47, 76, 80),
    }
    sky = colors[scene]
    for y in range(0, 434, 8):
        shade = 9 if y > 320 else 0
        d.line((0, y, WIDTH, y), fill=(sky[0] + shade, sky[1] + shade, sky[2] + shade))
    for i in range(19):
        x = (i * 71 + 23 - int(camera * 44)) % WIDTH
        y = 93 + (i * 47) % 205
        if (i + int(clock * 2)) % 3:
            d.rectangle((x, y, x + 3, y + 3), fill=(180, 193, 205))
    d.rectangle((286, 86, 312, 112), fill=(255, 222, 157))
    d.rectangle((298, 82, 315, 99), fill=(255, 234, 187))
    offset = int(camera * 74) % 92

    if scene in ("street", "building"):
        # A scrolling row of separate shopfronts and apartment towers.
        for i in range(-1, 6):
            x = i * 92 - offset
            width = 78 if i % 2 else 88
            top = 142 + (i % 3) * 31
            fill = (43 + (i % 2) * 10, 52 + (i % 3) * 7, 81 + (i % 2) * 10)
            d.rectangle((x, top, x + width, 413), fill=fill)
            d.rectangle((x - 3, top, x + width + 3, top + 8), fill=(108, 104, 139))
            for row, wy in enumerate(range(top + 22, 303, 35)):
                for wx in range(x + 9, x + width - 8, 24):
                    glow = (row + wx // 24 + i) % 3 != 0
                    color = (245, 196, 113) if glow else (69, 92, 130)
                    d.rectangle((wx, wy, wx + 12, wy + 18), fill=color)
                    d.line((wx + 6, wy, wx + 6, wy + 18), fill=(78, 81, 105))
            if scene == "street":
                d.rectangle((x + 5, 314, x + width - 5, 381), fill=(104, 119, 147))
                d.rectangle((x + 9, 318, x + width - 9, 375), fill=(44, 75, 104))
                d.rectangle((x + 8, 293, x + width - 8, 305), fill=COLORS["pink"] if i % 2 else COLORS["cyan"])
                d.rectangle((x + 18, 351, x + 29, 381), fill=(221, 175, 117))
                d.rectangle((x + 48, 350, x + 61, 361), fill=(255, 213, 102))
        if scene == "street":
            d.rectangle((0, 390, WIDTH, 432), fill=(48, 53, 70))
            d.rectangle((0, 384, WIDTH, 393), fill=(163, 145, 132))
            for x in range(-20, WIDTH + 20, 72):
                stripe_x = x - int(camera * 145) % 72
                d.rectangle((stripe_x, 409, stripe_x + 31, 412), fill=(242, 211, 156))
            for x in (48, 287):
                d.rectangle((x, 273, x + 4, 385), fill=(61, 66, 82))
                d.rectangle((x - 10, 270, x + 14, 274), fill=(255, 223, 157))
                d.rectangle((x - 6, 276, x + 10, 279), fill=(255, 186, 116))
        else:
            d.rectangle((0, 390, WIDTH, 433), fill=(71, 84, 105))
            d.line((0, 407, WIDTH, 407), fill=(173, 190, 195), width=3)
            for x in range(-10, WIDTH, 42):
                px = x - int(camera * 90) % 42
                d.rectangle((px, 389, px + 3, 410), fill=(173, 190, 195))
                d.rectangle((px - 10, 389, px + 14, 392), fill=(173, 190, 195))

    elif scene == "house":
        # Warm living room with window, couch, plant, and wood floor.
        d.rectangle((17, 116, 196, 288), fill=(167, 130, 116))
        d.rectangle((25, 124, 188, 280), fill=(82, 119, 145))
        d.rectangle((31, 136, 182, 220), fill=(66, 104, 137))
        d.rectangle((99, 126, 105, 279), fill=(205, 190, 155))
        d.rectangle((28, 222, 186, 232), fill=(205, 190, 155))
        d.rectangle((222, 128, 306, 359), fill=(70, 50, 56))
        d.rectangle((232, 136, 297, 353), fill=(145, 95, 78))
        d.rectangle((0, 360, 360, 433), fill=(139, 94, 72))
        for x in range(-20, WIDTH, 34):
            px = x - int(camera * 24) % 34
            d.line((px, 361, px, 431), fill=(105, 70, 59), width=2)
        d.rectangle((25, 329, 138, 379), fill=(53, 77, 103))
        d.rectangle((18, 338, 145, 372), fill=(78, 109, 136))
        d.rectangle((34, 370, 39, 399), fill=(89, 61, 53))
        d.rectangle((124, 370, 129, 399), fill=(89, 61, 53))
        d.rectangle((295, 341, 320, 374), fill=(186, 117, 83))
        d.rectangle((302, 307, 310, 344), fill=(61, 112, 78))
        d.line((306, 324, 287, 309), fill=(71, 137, 86), width=7)
        d.line((306, 327, 327, 306), fill=(71, 137, 86), width=7)
        d.rectangle((266, 151, 283, 181), fill=(235, 206, 154))
        d.rectangle((270, 155, 279, 177), fill=(177, 108, 88))
        d.line((0, 401, WIDTH, 401), fill=(171, 119, 88), width=2)

    elif scene == "roof":
        # Terracotta rooftop above a low skyline; a tree waits at the edge.
        for i in range(-1, 7):
            x = i * 70 - offset
            height = 60 + (i * 27 % 75)
            d.rectangle((x, 330 - height, x + 61, 336), fill=(51, 64, 99))
            for wy in range(345 - height, 325, 29):
                d.rectangle((x + 9, wy, x + 24, wy + 15), fill=(245, 194, 118))
                d.rectangle((x + 37, wy, x + 52, wy + 15), fill=(245, 194, 118))
        d.polygon([(0, 360), (163, 305), (360, 359), (360, 432), (0, 432)], fill=(153, 82, 67))
        d.line((0, 360, 163, 305, 360, 359), fill=(237, 151, 104), width=9)
        for row in range(367, 433, 16):
            d.line((0, row, WIDTH, row + 4), fill=(113, 62, 59), width=3)
            for x in range(-10, WIDTH, 32):
                px = x - int(camera * 44) % 32 + (row // 16 % 2) * 15
                d.line((px, row, px - 7, row + 14), fill=(191, 111, 77), width=2)
        # Branches and a canopy make the rooftop jump land somewhere.
        d.line((319, 401, 313, 315, 334, 257), fill=(92, 74, 56), width=11)
        d.line((324, 327, 285, 297, 260, 292), fill=(92, 74, 56), width=7)
        for x, y in ((303, 265), (327, 243), (345, 277), (278, 274), (322, 291)):
            d.rectangle((x - 17, y - 10, x + 17, y + 13), fill=(56, 117, 78))
            d.rectangle((x - 8, y - 17, x + 11, y + 8), fill=(70, 137, 86))

    elif scene == "tree":
        # A broad branch beside a little house; leaves sway in the breeze.
        d.rectangle((0, 352, 116, 432), fill=(83, 91, 112))
        d.polygon([(0, 352), (58, 309), (129, 352)], fill=(139, 81, 71))
        d.rectangle((15, 369, 97, 432), fill=(212, 154, 111))
        d.rectangle((31, 384, 55, 410), fill=(96, 142, 155))
        d.rectangle((70, 388, 83, 432), fill=(98, 63, 54))
        d.rectangle((185, 344, 239, 452), fill=(110, 75, 54))
        d.line((203, 388, 101, 414, 338, 408), fill=(122, 82, 56), width=17)
        d.line((212, 374, 272, 305, 348, 290), fill=(106, 73, 52), width=11)
        for i in range(18):
            x = (i * 47 + 150 - int(math.sin(clock * 0.8 + i) * 3)) % WIDTH
            y = 157 + (i * 39) % 174
            color = (57, 124, 83) if i % 2 else (74, 144, 91)
            d.rectangle((x, y, x + 27, y + 20), fill=color)
            d.rectangle((x + 6, y - 6, x + 21, y + 5), fill=(90, 159, 93))
        d.rectangle((0, 414, WIDTH, 432), fill=(105, 72, 53))


def draw_action_effects(frame, action, progress, clock, cat_x, cat_y):
    d = ImageDraw.Draw(frame)
    center_x = cat_x + 57
    if action == "chase":
        fx = 38 + int(progress * 260)
        fy = 300 + round(math.sin(clock * 4) * 8)
        d.line((fx - 10, fy + 5, fx + 2, fy - 3), fill=COLORS["yellow"], width=3)
        d.ellipse((fx, fy - 9, fx + 12, fy + 3), fill=COLORS["pink"])
        d.ellipse((fx + 9, fy - 9, fx + 21, fy + 3), fill=COLORS["pink"])
        d.polygon([(fx - 1, fy - 2), (fx + 21, fy - 2), (fx + 10, fy + 12)], fill=COLORS["pink"])
    elif action == "ears":
        for radius in (13, 23, 33):
            if (clock * 2) % 1 < 0.8:
                d.arc(
                    (cat_x + 73 - radius, cat_y - 13 - radius, cat_x + 73 + radius, cat_y - 13 + radius),
                    215,
                    320,
                    fill=COLORS["cyan"],
                    width=2,
                )
        d.rectangle((cat_x + 66, cat_y - 35, cat_x + 68, cat_y - 28), fill=COLORS["yellow"])
    elif action == "purr":
        for ring in range(3):
            radius = 20 + ((clock * 16 + ring * 19) % 45)
            d.arc((center_x - radius, cat_y - radius / 2, center_x + radius, cat_y + radius / 2), 190, 350, fill=COLORS["cyan"], width=2)
        for i in range(3):
            x = cat_x + 75 + i * 18
            y = cat_y - 25 - int((clock * 13 + i * 14) % 31)
            d.rectangle((x, y, x + 5, y + 5), fill=COLORS["pink"])
    elif action == "sniff":
        for i in range(5):
            x = (cat_x - 8 - int((clock * 25 + i * 18) % 60))
            y = cat_y + 11 + (i % 3) * 8
            d.rectangle((x, y, x + 3, y + 3), fill=COLORS["yellow"])
        d.rectangle((cat_x - 13, cat_y + 9, cat_x - 8, cat_y + 14), fill=COLORS["pink"])
    elif action == "jump":
        for i in range(4):
            x = cat_x + 11 + i * 14
            y = 405 - (i % 2) * 7
            d.rectangle((x, y, x + 8, y + 8), fill=COLORS["yellow"])
        d.line((cat_x + 48, cat_y + 68, cat_x + 48, cat_y + 95), fill=COLORS["cyan"], width=2)
        d.polygon([(cat_x + 44, cat_y + 95), (cat_x + 52, cat_y + 95), (cat_x + 48, cat_y + 102)], fill=COLORS["cyan"])
    elif action == "whiskers":
        for i in range(4):
            y = cat_y + 1 + i * 12
            d.line((cat_x + 92, y, cat_x + 127 + int(math.sin(clock + i) * 5), y), fill=COLORS["cyan"], width=2)
    elif action == "nap":
        d.ellipse((cat_x + 76, cat_y - 30, cat_x + 94, cat_y - 12), fill=COLORS["pink"])
        d.ellipse((cat_x + 88, cat_y - 30, cat_x + 106, cat_y - 12), fill=COLORS["pink"])
        d.polygon([(cat_x + 75, cat_y - 22), (cat_x + 107, cat_y - 22), (cat_x + 91, cat_y - 5)], fill=COLORS["pink"])
    elif action == "celebrate":
        for i in range(7):
            x = (cat_x + i * 37 + int(clock * 16)) % WIDTH
            y = cat_y - 28 + int((clock * 17 + i * 19) % 93)
            d.rectangle((x, y, x + 4, y + 6), fill=(COLORS["pink"], COLORS["cyan"], COLORS["yellow"])[i % 3])


def draw_frame(section, section_index, progress, clock):
    frame = Image.new("RGB", (WIDTH, HEIGHT), COLORS["background"])
    draw_background(frame, clock, section["scene"], progress)
    d = ImageDraw.Draw(frame)
    d.text((22, 24), "PIXEL PAWS  /  KISAH KUCING", font=FONT_SMALL, fill=COLORS["cyan"])
    d.text((21, 49), "TAHUKAH KAMU?", font=FONT_HEADER, fill=COLORS["white"])
    d.line((21, 73, 132, 73), fill=COLORS["pink"], width=3)
    places = {
        "street": "JALANAN",
        "building": "GEDUNG",
        "house": "RUMAH",
        "roof": "ATAP + POHON",
        "tree": "POHON",
    }
    d.text((239, 49), places[section["scene"]], font=FONT_TINY, fill=COLORS["yellow"])

    if progress < 0.14:
        facing = "back"
        cat_x = 38 + round(progress / 0.14 * 14)
    elif progress < 0.40:
        facing = "right"
        cat_x = 52 + round((progress - 0.14) / 0.26 * 170)
    elif progress < 0.52:
        facing = "front"
        cat_x = 222
    elif progress < 0.78:
        facing = "left"
        cat_x = 222 - round((progress - 0.52) / 0.26 * 170)
    elif progress < 0.90:
        facing = "back"
        cat_x = 52 + round((progress - 0.78) / 0.12 * 8)
    else:
        facing = "right"
        cat_x = 60 + round((progress - 0.90) / 0.10 * 105)

    cat_y = 342
    if section["action"] == "jump":
        cat_y -= round(max(0, math.sin(progress * math.pi * 4)) * 100)
    elif section["action"] == "nap":
        cat_y += 4 + round(math.sin(clock * 1.5) * 2)

    draw_action_effects(frame, section["action"], progress, clock, cat_x, cat_y)
    sprite = draw_pixel_cat(section["action"], progress, clock, facing)
    if facing == "left":
        sprite = sprite.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    frame.paste(sprite, (cat_x, cat_y), sprite)

    # Pixel-text panel with a concise, narration-synced caption.
    d.rectangle((17, 486, 343, 626), fill=COLORS["panel_edge"])
    d.rectangle((20, 489, 340, 623), fill=COLORS["panel"])
    label = "FAKTA" if section["kind"] == "fact" else "MIAU!"
    d.text((32, 500), label, font=FONT_TINY, fill=COLORS["cyan"])
    d.text((32, 516), section["title"], font=FONT_TITLE, fill=COLORS["white"])
    lines = wrap_text(d, section["caption"], FONT_BODY, 290)
    for i, line in enumerate(lines[:3]):
        d.text((32, 548 + i * 19), line, font=FONT_BODY, fill=COLORS["muted"])
    # A gentle progress bar gives the viewer a sense of the journey.
    d.rectangle((32, 606, 328, 611), fill=(52, 59, 101))
    d.rectangle((32, 606, 32 + int(296 * (section_index + progress) / len(SECTIONS)), 611), fill=COLORS["pink"])
    for i in range(len(SECTIONS)):
        cx = 33 + i * 16
        color = COLORS["yellow"] if i == section_index else COLORS["panel_edge"]
        d.rectangle((cx, 615, cx + 5, 620), fill=color)
    d.text((275, 615), "MIAU!", font=FONT_TINY, fill=COLORS["cyan"])
    return frame


def generate_elevenlabs_clip(text, clip_path, api_key, voice_id):
    endpoint = (
        "https://api.elevenlabs.io/v1/text-to-speech/"
        f"{urllib.parse.quote(voice_id, safe='')}?output_format=mp3_44100_128"
    )
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(
            {"text": text, "model_id": "eleven_multilingual_v2"}
        ).encode("utf-8"),
        headers={
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
            "xi-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            audio_data = response.read()
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"ElevenLabs API returned HTTP {error.code}: {detail}"
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not connect to ElevenLabs: {error.reason}") from error
    if not audio_data:
        raise RuntimeError("ElevenLabs returned an empty audio response.")
    clip_path.write_bytes(audio_data)


def generate_audio(
    temp_dir,
    tts_provider="edge-tts",
    elevenlabs_api_key=None,
    voice_id=None,
):
    if tts_provider == "elevenlabs":
        if not elevenlabs_api_key:
            raise RuntimeError(
                "Set ELEVENLABS_API_KEY to use the ElevenLabs provider."
            )
        if not voice_id:
            raise RuntimeError(
                "Set ELEVENLABS_VOICE_ID or pass --voice-id to use ElevenLabs."
            )

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    audio_path = temp_dir / "narasi.wav"
    frame_bytes = CHANNELS * 2
    raw_clips = []
    raw_duration = 0.0
    for index, section in enumerate(SECTIONS):
        clip_path = temp_dir / f"narasi-{index:02d}.mp3"
        if tts_provider == "elevenlabs":
            generate_elevenlabs_clip(
                section["speech"], clip_path, elevenlabs_api_key, voice_id
            )
        else:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "edge_tts",
                    "--voice",
                    VOICE,
                    "--rate=+5%",
                    "--text",
                    section["speech"],
                    "--write-media",
                    str(clip_path),
                ],
                check=True,
            )
        decoded = subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-i",
                str(clip_path),
                "-f",
                "s16le",
                "-acodec",
                "pcm_s16le",
                "-ac",
                str(CHANNELS),
                "-ar",
                str(SAMPLE_RATE),
                "pipe:1",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ).stdout
        raw_clips.append(decoded)
        raw_duration += len(decoded) / (SAMPLE_RATE * frame_bytes)

    silence_frames = round(SILENCE_SECONDS * SAMPLE_RATE)
    target_frames = round(TARGET_DURATION * SAMPLE_RATE)
    speech_budget = (
        TARGET_DURATION
        - (len(SECTIONS) - 1) * SILENCE_SECONDS
        - END_HOLD_SECONDS
        - 0.15
    )
    tempo = raw_duration / speech_budget
    if not 0.88 <= tempo <= 1.12:
        raise RuntimeError(
            f"Narrasi tidak muat secara natural untuk durasi 90 detik "
            f"(faktor tempo {tempo:.2f}); sesuaikan panjang teks."
        )

    spans = []
    cursor_frames = 0
    with wave.open(str(audio_path), "wb") as audio_file:
        audio_file.setnchannels(CHANNELS)
        audio_file.setsampwidth(2)
        audio_file.setframerate(SAMPLE_RATE)
        for index, decoded in enumerate(raw_clips):
            adjusted = subprocess.run(
                [
                    ffmpeg,
                    "-v",
                    "error",
                    "-f",
                    "s16le",
                    "-ar",
                    str(SAMPLE_RATE),
                    "-ac",
                    str(CHANNELS),
                    "-i",
                    "pipe:0",
                    "-af",
                    f"atempo={tempo:.6f}",
                    "-f",
                    "s16le",
                    "pipe:1",
                ],
                input=decoded,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            ).stdout
            start = cursor_frames / SAMPLE_RATE
            audio_file.writeframesraw(adjusted)
            cursor_frames += len(adjusted) // frame_bytes
            spans.append((start, cursor_frames / SAMPLE_RATE))
            if index < len(raw_clips) - 1:
                audio_file.writeframesraw(bytes(silence_frames * frame_bytes))
                cursor_frames += silence_frames
        if cursor_frames >= target_frames:
            raise RuntimeError("Audio melebihi target 90 detik; tempo perlu disesuaikan.")
        audio_file.writeframesraw(bytes((target_frames - cursor_frames) * frame_bytes))
    return audio_path, spans, TARGET_DURATION


def render_video(output_path, tts_provider="edge-tts", voice_id=None):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory(prefix="pixelstudio-kucing-") as directory:
        temp_dir = Path(directory)
        audio_path, spans, duration = generate_audio(
            temp_dir,
            tts_provider=tts_provider,
            elevenlabs_api_key=os.environ.get("ELEVENLABS_API_KEY"),
            voice_id=voice_id or os.environ.get("ELEVENLABS_VOICE_ID"),
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{WIDTH}x{HEIGHT}",
            "-r",
            str(FPS),
            "-i",
            "pipe:0",
            "-i",
            str(audio_path),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-vf",
            f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:flags=neighbor",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-t",
            f"{duration:.3f}",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        process = subprocess.Popen(command, stdin=subprocess.PIPE)
        frame_count = round(duration * FPS)
        section_index = 0
        try:
            for frame_number in range(frame_count):
                timestamp = frame_number / FPS
                while section_index < len(spans) - 1 and timestamp >= spans[section_index][1] + SILENCE_SECONDS:
                    section_index += 1
                start, end = spans[section_index]
                span_duration = max(end - start, 0.01)
                progress = min(max((timestamp - start) / span_duration, 0), 1)
                frame = draw_frame(
                    SECTIONS[section_index],
                    section_index,
                    progress,
                    timestamp,
                )
                process.stdin.write(frame.tobytes())
            process.stdin.close()
        except BrokenPipeError:
            return_code = process.wait()
            raise RuntimeError(f"FFmpeg stopped while rendering (exit code {return_code}).")
        return_code = process.wait()
        if return_code:
            raise RuntimeError(f"FFmpeg failed to encode the MP4 (exit code {return_code}).")
    print(f"Video selesai: {output_path} ({duration:.1f} detik)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).with_name("fakta-kucing-pixel.mp4"),
        help="Lokasi file MP4 keluaran.",
    )
    parser.add_argument(
        "--tts",
        choices=("edge-tts", "elevenlabs"),
        default="edge-tts",
        help="Penyedia text-to-speech (default: edge-tts).",
    )
    parser.add_argument(
        "--voice-id",
        help="ElevenLabs voice ID; defaults to ELEVENLABS_VOICE_ID.",
    )
    args = parser.parse_args()
    render_video(
        args.output.expanduser().resolve(),
        tts_provider=args.tts,
        voice_id=args.voice_id,
    )


if __name__ == "__main__":
    main()
