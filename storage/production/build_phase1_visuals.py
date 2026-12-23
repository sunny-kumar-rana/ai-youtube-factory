from __future__ import annotations

import base64
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "storage/production/assets/silphium"
COIN = OUT / "coin/silphium-coin.png"
AMPHORA = OUT / "objects/met-terracotta-amphora-dp115270.jpg"
CYRENE = OUT / "archaeology/cyrene-site-109031.jpg"


def data_uri(path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


COIN_URI = data_uri(COIN)
AMPHORA_URI = data_uri(AMPHORA)
CYRENE_URI = data_uri(CYRENE)


BG = "#07151d"
BLUE = "#0b2734"
BLUE2 = "#123b4a"
AMBER = "#c99755"
PALE = "#e8e0ce"
MUTED = "#9aa8a3"
GREEN = "#7d9a7c"


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg(body: str, title: str = "") -> str:
    title_el = f"<title>{esc(title)}</title>" if title else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080">
    {title_el}
    <defs>
      <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{BG}"/><stop offset="1" stop-color="{BLUE}"/></linearGradient>
      <linearGradient id="sand" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#263d3c"/><stop offset="1" stop-color="#b78f57"/></linearGradient>
      <filter id="shadow"><feGaussianBlur stdDeviation="14"/></filter>
    </defs>
    <rect width="1920" height="1080" fill="url(#bg)"/>
    {body}
    </svg>'''


def render(name: str, content: str, title: str) -> None:
    target = OUT / "shots" / name
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    source = target.with_suffix(".svg")
    source.write_text(svg(content, title), encoding="utf-8")
    subprocess.run(["convert", "-background", "none", str(source), str(target)], check=True)
    source.unlink()


def write_layer(name: str, content: str, title: str) -> None:
    target = OUT / "graphics" / name
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    source = target.with_suffix(".svg")
    source.write_text(svg(content, title), encoding="utf-8")
    subprocess.run(["convert", "-background", "none", str(source), str(target)], check=True)
    source.unlink()


def label(x: int, y: int, text: str, size: int = 28, color: str = PALE, weight: str = "400") -> str:
    return f'<text x="{x}" y="{y}" fill="{color}" font-family="DejaVu Sans" font-size="{size}px" font-weight="{weight}" letter-spacing="1">{esc(text)}</text>'


def lines(x: int, y: int, values: list[str], size: int = 24, color: str = PALE, gap: int = 34) -> str:
    return "".join(label(x, y + i * gap, value, size, color) for i, value in enumerate(values))


# A01: intentionally abstract; this is not an authenticated botanical reconstruction.
silhouette = '''<g transform="translate(1420 170)" fill="none" stroke="#a9bd95" stroke-width="14" stroke-linecap="round" opacity=".9">
  <path d="M160 700 C180 520 150 350 170 30"/><path d="M170 370 C40 290 -5 210 20 90"/><path d="M170 420 C300 320 340 210 320 90"/>
  <path d="M150 520 C40 490 -20 420 -10 330"/><path d="M180 560 C300 520 380 440 400 340"/>
  <circle cx="20" cy="90" r="36"/><circle cx="320" cy="90" r="36"/><circle cx="-10" cy="330" r="34"/><circle cx="400" cy="340" r="34"/>
  </g>'''
write_layer("a01-silphium-like-silhouette-1080.png", silhouette + label(1180, 930, "ARTISTIC RECONSTRUCTION · IDENTITY UNRESOLVED", 23, AMBER), "Silphium-like artistic reconstruction")

# A03: route graphic; the underlying country geometry source is A11 Natural Earth.
route = '''<g fill="none" stroke="#527d86" stroke-width="3" opacity=".45"><path d="M140 270 C380 230 470 340 650 290 S1000 220 1260 310 S1600 270 1800 340"/><path d="M100 520 C320 430 480 520 720 470 S1070 490 1300 430 S1630 480 1820 420"/><path d="M180 760 C420 670 600 770 830 690 S1240 690 1510 750 S1710 700 1840 760"/></g>
<path d="M360 565 C500 470 660 430 830 450 C1030 475 1170 400 1380 450 C1530 485 1660 470 1780 540" fill="none" stroke="#d3a861" stroke-width="8" stroke-dasharray="18 17"/>
<circle cx="360" cy="565" r="14" fill="#d3a861"/><circle cx="1780" cy="540" r="14" fill="#d3a861"/>
<path d="M770 460 l-22 -18 8 27z" fill="#d3a861"/><path d="M1280 437 l-22 -18 8 27z" fill="#d3a861"/>
<path d="M165 180 l80 0 35 50 -25 70 -115 30 -45 -65z M410 230 l90 -30 100 70 -35 135 -130 30 -70 -90z M1020 180 l120 25 65 100 -55 140 -150 -25 -60 -120z M1510 210 l140 60 45 130 -120 90 -150 -50 -25 -125z" fill="#153946" stroke="#527d86" stroke-width="4" opacity=".8"/>
<circle cx="360" cy="565" r="55" fill="none" stroke="#d3a861" stroke-width="2" opacity=".6"/>''' + label(150, 870, "APPROXIMATE TRADE ROUTE · ILLUSTRATIVE MAP", 22, AMBER) + label(1450, 595, "MEDITERRANEAN", 24, PALE) + label(278, 620, "CYRENE", 24, AMBER)
write_layer("a03-mediterranean-trade-route-1080.png", route, "Illustrative Mediterranean trade route")

# A05: restrained in-house visual motif; no medicinal efficacy claim.
uses = '''<g opacity=".95"><circle cx="480" cy="480" r="210" fill="#183e48" stroke="#c99755" stroke-width="4"/><path d="M480 300 l65 135 150 20 -110 95 35 145 -140 -75 -140 75 35 -145 -110 -95 150 -20z" fill="none" stroke="#a9bd95" stroke-width="8"/><path d="M1140 310 h330 M1140 410 h260 M1140 510 h300 M1140 610 h225" stroke="#c99755" stroke-width="4" opacity=".8"/></g>''' + label(330, 790, "REPORTED ANCIENT USES", 24, AMBER) + lines(1140, 760, ["food", "medicine", "resin", "attributed properties"], 25, PALE, 42) + label(1138, 965, "ANCIENT ATTRIBUTION · NOT MODERN EFFICACY", 19, MUTED)
write_layer("a05-reported-uses-graphic-1080.png", uses, "Reported ancient uses graphic")

# A06/A07: in-house illustrative reconstruction, visually distinct from authentic evidence.
habitat = '''<rect y="670" width="1920" height="410" fill="url(#sand)"/><path d="M0 700 C260 600 400 760 680 670 S1110 640 1360 700 S1660 620 1920 690 L1920 1080 L0 1080z" fill="#1c3433" opacity=".9"/><path d="M0 810 C270 730 490 850 730 780 S1200 760 1450 830 S1720 750 1920 800" fill="none" stroke="#c99755" stroke-width="4" opacity=".5"/>''' + label(1120, 950, "ILLUSTRATIVE HABITAT · NOT A SILPHIUM SPECIMEN", 21, AMBER)
write_layer("a06-arid-habitat-illustration-1080.png", habitat, "Illustrative arid habitat")

market = '''<g stroke="#b88d58" stroke-width="8" fill="none" opacity=".86"><path d="M300 770 L300 360 L960 360 L960 770 M300 420 L630 180 L960 420 M420 770 L420 540 L570 540 L570 770 M690 770 L690 540 L840 540 L840 770"/><path d="M220 820 H1040"/></g><g fill="#b88d58" opacity=".35"><rect x="1140" y="510" width="420" height="18"/><rect x="1170" y="560" width="360" height="18"/><rect x="1210" y="610" width="280" height="18"/></g>''' + label(1120, 760, "ILLUSTRATIVE RECONSTRUCTION", 23, AMBER) + label(1120, 810, "EMPTY MARKET · NO AUTHENTIC SCENE", 19, MUTED)
write_layer("a07-empty-market-reconstruction-1080.png", market, "Illustrative empty market reconstruction")

evidence = '''<rect x="220" y="180" width="1480" height="690" rx="12" fill="#d7c7a8" opacity=".12" stroke="#c99755" stroke-width="3"/><path d="M520 180 V870 M1010 180 V870 M1400 180 V870" stroke="#c99755" opacity=".35" stroke-width="2"/><g fill="#c99755" opacity=".7"><circle cx="370" cy="310" r="28"/><circle cx="670" cy="310" r="28"/><circle cx="1160" cy="310" r="28"/><circle cx="1540" cy="310" r="28"/></g>''' + label(300, 120, "EVIDENCE BOARD", 27, PALE, "700") + lines(300, 450, ["COIN", "DESCRIPTION", "CANDIDATE", "MISSING SPECIMEN"], 24, PALE, 84) + label(1180, 935, "ARCHIVE OF CLUES · NOT A COMPLETE ANSWER", 20, AMBER)
write_layer("a08-a09-evidence-board-1080.png", evidence, "Silphium evidence board")

title_card = '''<path d="M260 530 H1660" stroke="#c99755" stroke-width="2" opacity=".7"/><path d="M700 455 C750 410 810 380 870 370" fill="none" stroke="#7d9a7c" stroke-width="5"/><path d="M1050 370 C1110 380 1170 410 1220 455" fill="none" stroke="#7d9a7c" stroke-width="5"/>''' + label(300, 440, "SILPHIUM", 88, PALE, "700") + label(300, 625, "IDENTITY UNRESOLVED", 38, AMBER) + label(300, 730, "A coin · a description · no authenticated specimen", 24, MUTED)
write_layer("a10-silphium-identity-unresolved-1080.png", title_card, "Silphium identity unresolved")

locator = '''<path d="M160 250 C320 150 480 190 590 300 L650 470 580 650 420 730 250 650 140 470z" fill="#153946" stroke="#6f9a98" stroke-width="4"/><path d="M650 250 C860 150 1110 190 1260 310 L1360 520 1280 700 1040 760 820 650 720 470z" fill="#153946" stroke="#6f9a98" stroke-width="4"/><path d="M1290 190 C1460 170 1640 240 1780 380 L1730 580 1550 700 1370 620 1320 460z" fill="#153946" stroke="#6f9a98" stroke-width="4"/><path d="M400 590 C600 500 780 500 970 540 S1370 500 1630 570" fill="none" stroke="#d3a861" stroke-width="5" stroke-dasharray="12 16"/><circle cx="1050" cy="555" r="16" fill="#d3a861"/><circle cx="1050" cy="555" r="48" fill="none" stroke="#d3a861" stroke-width="2" opacity=".7"/>''' + label(170, 170, "CYRENAICA", 42, PALE, "700") + label(1060, 620, "CYRENE", 28, AMBER, "700") + label(1120, 900, "MODERN LOCATOR · ANCIENT CONTEXT APPROX.", 18, MUTED) + label(170, 935, "EASTERN LIBYA · MEDITERRANEAN", 24, PALE)
write_layer("a11-cyrenaica-locator-map-1080.png", locator, "Cyrenaica locator map")

materials = '''<g transform="translate(160 250)"><rect width="380" height="440" rx="12" fill="#343d43"/><circle cx="190" cy="210" r="110" fill="#9ba5a4" opacity=".7"/><path d="M100 320 L280 90 M75 270 L270 370" stroke="#d6c18e" stroke-width="12" opacity=".65"/></g><g transform="translate(770 250)"><rect width="380" height="440" rx="12" fill="#55412f"/><path d="M80 330 C160 160 250 170 320 320" fill="none" stroke="#c99755" stroke-width="25" opacity=".75"/><path d="M90 350 H310" stroke="#d8b473" stroke-width="5"/></g><g transform="translate(1380 250)"><rect width="380" height="440" rx="12" fill="#1a3840"/><path d="M190 350 V100 M190 150 L100 250 M190 190 L285 300 M190 250 L80 360 M190 280 L320 390" stroke="#9fb489" stroke-width="11" fill="none"/></g>''' + label(190, 800, "METAL", 24, PALE) + label(805, 800, "STONE", 24, PALE) + label(1410, 800, "WILD PLANT", 24, PALE) + label(520, 940, "ILLUSTRATIVE MATERIAL STUDY · NOT SILPHIUM", 22, AMBER)
write_layer("a14-a15-materials-and-wild-plant-study-1080.png", materials, "Illustrative materials and wild plant study")


# Seven shot plates. Source images are embedded in new derivatives; originals are not changed.
render("shot-S01-01-1080.png", f'''<rect x="180" y="110" width="1560" height="860" rx="20" fill="#091a23" stroke="#c99755" stroke-width="2"/><image href="{COIN_URI}" x="260" y="190" width="760" height="760" preserveAspectRatio="xMidYMid meet" opacity=".92"/><g transform="translate(1100 170)">{silhouette}</g>{label(1140, 850, "ARTISTIC RECONSTRUCTION", 24, AMBER)}{label(1140, 910, "the plant's identity remains unresolved", 22, MUTED)}''', "S01-01 — coin and artistic reconstruction")
render("shot-S01-02-1080-v2.png", f'''<rect x="100" y="120" width="820" height="840" rx="16" fill="#0d2d3a"/><image href="{COIN_URI}" x="150" y="190" width="720" height="720" preserveAspectRatio="xMidYMid meet" opacity=".82"/><rect x="980" y="120" width="840" height="840" rx="16" fill="#0d2d3a"/>{label(1040, 210, "MEDITERRANEAN TRADE", 32, AMBER, "700")}{route}<image href="{AMPHORA_URI}" x="1480" y="650" width="250" height="250" preserveAspectRatio="xMidYMid meet" opacity=".78"/>{label(1080, 925, "reported uses · ancient attribution", 22, MUTED)}''', "S01-02 — coin, trade and reported uses v2")
render("shot-S01-03-1080.png", f'''{habitat}{market}{label(110, 145, "WHEN THE SUPPLY DISAPPEARED", 40, PALE, "700")}{label(110, 200, "ILLUSTRATIVE RECONSTRUCTION", 21, AMBER)}''', "S01-03 — empty market and habitat reconstruction")
render("shot-S01-04-1080-v2.png", f'''{evidence}{label(300, 150, "SILPHIUM · IDENTITY UNRESOLVED", 38, AMBER, "700")}{label(1180, 935, "ARCHIVE OF CLUES · NOT A COMPLETE ANSWER", 20, AMBER)}''', "S01-04 — evidence board and unresolved identity v2")
render("shot-S02-01-1080-v2.png", f'''{locator}{label(150, 1030, "Map data: Natural Earth public domain", 18, MUTED)}''', "S02-01 — Cyrenaica locator v2")
render("shot-S02-02-1080.png", f'''<rect x="110" y="130" width="1700" height="820" rx="16" fill="#101e24"/><image href="{CYRENE_URI}" x="140" y="160" width="1640" height="760" preserveAspectRatio="xMidYMid slice"/><rect x="140" y="160" width="1640" height="760" fill="#081b22" opacity=".20"/>{label(190, 240, "CYRENE", 54, PALE, "700")}{label(190, 292, "archaeological site · Libya", 24, AMBER)}{label(190, 875, "Francesco Bandarin / UNESCO 2007 · CC BY-SA 3.0 IGO", 18, PALE)}{label(1440, 875, "verified site photograph", 18, AMBER)}''', "S02-02 — Cyrene archaeological site")
render("shot-S02-03-1080.png", f'''{materials}{label(130, 145, "A WILD RESOURCE", 40, PALE, "700")}{label(130, 200, "illustrative material study · not a confirmed silphium specimen", 20, AMBER)}''', "S02-03 — wild resource material study")
