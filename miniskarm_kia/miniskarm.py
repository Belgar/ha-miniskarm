#!/usr/bin/env python3
"""Kia/HA-vy för Turing Smart Screen 3,5" (rev A, 320x480) på Raspberry Pi.

Hämtar läge från Home Assistant via REST, ritar en 320x480-bild med Pillow
och skickar den till skärmen med turing-smart-screen-python (LcdCommRevA).

Miljövariabler:
  HA_URL    t.ex. http://homeassistant.local:8123
  HA_TOKEN  långlivad åtkomsttoken (Profile -> Security -> Long-lived access tokens)

Kör:
  python3 miniskarm.py            # loop, uppdaterar varje minut
  python3 miniskarm.py --simu     # ritar bara exempel.png, ingen skärm behövs
  python3 miniskarm.py --once     # en uppdatering till skärmen, sedan avsluta
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

W, H = 320, 480
BG = (11, 18, 32)
CARD = (21, 32, 54)
TEXT = (241, 245, 249)
MUTED = (148, 163, 184)
GREEN = (34, 197, 94)
ORANGE = (251, 146, 60)
BLUE = (56, 189, 248)
RED = (248, 113, 113)

ENTITIES = [
    "sensor.niroev_ev_battery_level",
    "number.niroev_ac_charging_limit",
    "sensor.niroev_total_driving_range",
    "binary_sensor.ratan_17_connector_1_cable_connected",
    "sensor.ratan_17_connector_1_status",
    "sensor.spotpris_formaterat",
    "input_text.kia_laddplan",
    "input_boolean.kia_vanta_med_laddning",
    "input_boolean.billaddare_switch_6h",
    "input_boolean.billaddare_switch_12h",
    "sensor.kia_km_till_service",
    "sensor.temperatur_garage_temperature",
    "sensor.temperatur_kok_temperature",
    "sensor.utetemperatur_vid_groventre_temperature",
    "sensor.forrad_frys_ute_temperature",
    "sensor.pannrum_nibe_energy_log_el_current_power_consumption_32486",
    "sensor.nordpool_kwh_se2_sek_3_10_025",
]

FONT_PATHS = [
    # Alpine (HA add-on-basimagen): font-dejavu ligger direkt under dejavu/
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    # Debian/Raspberry Pi OS
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
FONT_PATHS_REG = [
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def font(size, bold=True):
    for p in (FONT_PATHS if bold else FONT_PATHS_REG):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    # Sista utväg: Pillows inbyggda font i rätt storlek, inte 10 px-standard.
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def fetch_states():
    # Som HA add-on: Supervisor-API med SUPERVISOR_TOKEN, ingen egen token behövs.
    if os.environ.get("SUPERVISOR_TOKEN"):
        base = "http://supervisor/core"
        token = os.environ["SUPERVISOR_TOKEN"]
    else:
        base = os.environ.get("HA_URL", "http://homeassistant.local:8123").rstrip("/")
        token = os.environ.get("HA_TOKEN", "")
    states = {}
    for entity in ENTITIES:
        req = urllib.request.Request(
            f"{base}/api/states/{entity}",
            headers={"Authorization": f"Bearer {token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                states[entity] = json.load(r)
        except Exception:
            states[entity] = None
    # Laddarens effektsensor innehåller serienumret i entity-id:t, så den
    # hårdkodas inte (koden kan ligga publikt) utan hittas på mönster.
    try:
        req = urllib.request.Request(
            f"{base}/api/states",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            for o in json.load(r):
                eid = o.get("entity_id", "")
                if eid.startswith("sensor.ratan_17_") and eid.endswith("_1_power"):
                    states["sensor.ratan_17_power"] = o
                    break
    except Exception:
        pass
    return states


def state(states, entity):
    o = states.get(entity)
    if isinstance(o, dict):
        return o.get("state")
    return o


def num(states, entity, fallback=None):
    try:
        return float(state(states, entity))
    except (TypeError, ValueError):
        return fallback


def wrap(draw, text, fnt, max_width):
    words, lines, line = text.split(), [], ""
    for word in words:
        test = f"{line} {word}".strip()
        if draw.textlength(test, font=fnt) <= max_width:
            line = test
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines



def price_slots(states):
    """Kommande kvartar (starttid, öre) från Nordpool raw_today/raw_tomorrow."""
    o = states.get("sensor.nordpool_kwh_se2_sek_3_10_025")
    attrs = o.get("attributes", {}) if isinstance(o, dict) else {}
    slots = []
    for key in ("raw_today", "raw_tomorrow"):
        for item in attrs.get(key) or []:
            try:
                start = datetime.fromisoformat(item["start"])
                slots.append((start, float(item["value"]) * 100))
            except Exception:
                pass
    if not slots:
        return []
    now = datetime.now(slots[0][0].tzinfo)
    # Behåll kvartaren som pågår just nu (start <= nu < start+15 min),
    # annars visar "SPOTPRIS NU" nästa kvart i stället för den aktuella.
    from datetime import timedelta
    return [sl for sl in slots if sl[0] + timedelta(minutes=15) > now]


def render(states):
    img = Image.new("RGB", (W, H), (6, 12, 18))
    d = ImageDraw.Draw(img)
    now = datetime.now()
    teal = (94, 234, 212)
    card_bg = (13, 27, 38)
    card_edge = (30, 58, 74)

    soc = num(states, "sensor.niroev_ev_battery_level")
    limit = num(states, "number.niroev_ac_charging_limit", 100)
    cable = state(states, "binary_sensor.ratan_17_connector_1_cable_connected") == "on"
    status = state(states, "sensor.ratan_17_connector_1_status") or ""
    power_w = num(states, "sensor.ratan_17_power", 0) or 0
    plan = state(states, "input_text.kia_laddplan") or ""
    waiting = state(states, "input_boolean.kia_vanta_med_laddning") == "on"
    manual = state(states, "input_boolean.billaddare_switch_6h") == "on" or \
        state(states, "input_boolean.billaddare_switch_12h") == "on"
    service_km = num(states, "sensor.kia_km_till_service")
    garage = num(states, "sensor.temperatur_garage_temperature")
    inne = num(states, "sensor.temperatur_kok_temperature")
    pump = num(states, "sensor.pannrum_nibe_energy_log_el_current_power_consumption_32486")
    slots = price_slots(states)
    spot_ore = slots[0][1] if slots else None
    cheapest = min(slots, key=lambda x: x[1]) if slots else None

    def card(x0, y0, x1, y1, fill=card_bg, edge=card_edge):
        d.rounded_rectangle([x0, y0, x1, y1], 16, fill=fill, outline=edge, width=1)

    def right_text(x1, y, text, fnt, fill):
        d.text((x1 - d.textlength(text, font=fnt), y), text, font=fnt, fill=fill)

    # Klocka + datum
    d.text((16, 8), now.strftime("%H:%M"), font=font(40), fill=TEXT)
    days = ["mån", "tis", "ons", "tor", "fre", "lör", "sön"]
    months = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
    right_text(W - 16, 20, f"{days[now.weekday()]} {now.day} {months[now.month - 1]}",
               font(16, False), MUTED)
    d.text((16, 56), "RATAN", font=font(15), fill=teal)

    # Spotpriskort
    card(12, 82, W - 12, 176)
    d.text((26, 92), "SPOTPRIS NU", font=font(14), fill=MUTED)
    if spot_ore is not None:
        d.text((26, 112), f"{spot_ore:.0f} öre", font=font(34 if spot_ore >= 100 else 38), fill=ORANGE)
    if cheapest:
        right_text(W - 26, 100, "billigast", font(15, False), MUTED)
        right_text(W - 26, 120, f"{cheapest[0].strftime('%H:%M')} · {cheapest[1]:.0f} öre",
                   font(16, False), TEXT)
    # Staplar: nästa 12 kvartar
    bars = slots[:12]
    if bars:
        peak = max(v for _, v in bars) or 1
        bw, gap, base = 18, 5, 168
        x = 26
        for start, val in bars:
            h = max(4, int(26 * val / peak))
            color = ORANGE if cheapest and start == cheapest[0] else (44, 84, 104)
            d.rounded_rectangle([x, base - h, x + bw, base], 4, fill=color)
            x += bw + gap

    # Kia-kort
    card(12, 186, W - 12, 336, fill=(8, 32, 26), edge=(22, 84, 60))
    d.text((26, 196), "KIA NIRO", font=font(15), fill=teal)
    right_text(W - 26, 196, "inkopplad" if cable else "ej inkopplad", font(15, False),
               TEXT if cable else ORANGE)
    soc_text = f"{soc:.0f} %" if soc is not None else "– %"
    d.text((26, 222), soc_text, font=font(44), fill=(110, 255, 170))
    if power_w > 100:
        right_text(W - 26, 240, f"laddar {power_w / 1000:.1f} kW".replace(".", ","),
                   font(17, False), TEXT)
    elif waiting:
        right_text(W - 26, 242, "väntar till imorgon", font(15, False), BLUE)
    elif manual:
        right_text(W - 26, 242, "manuell laddning", font(15, False), TEXT)
    elif cable and status == "SuspendedEVSE":
        right_text(W - 26, 242, "väntar på billig kvart", font(14, False), MUTED)
    # Stapelmätare
    d.rounded_rectangle([26, 284, W - 26, 300], 8, fill=(16, 48, 38))
    if soc is not None:
        d.rounded_rectangle([26, 284, 26 + (W - 52) * min(soc, 100) / 100, 300], 8, fill=GREEN)
    mode = "Vänta till imorgon" if waiting else ("Manuell" if manual else "Smart i natt")
    d.text((26, 302), f"{mode} · gräns {limit:.0f} %", font=font(15, False), fill=TEXT)
    if cheapest and cable and not waiting:
        d.text((26, 320), f"Billigaste kvart {cheapest[0].strftime('%H:%M')}",
               font=font(13, False), fill=MUTED)

    # Tre rutor: garage / inne / pump
    tiles = [("GARAGE", f"{garage:.1f}°".replace(".", ",") if garage is not None else "–"),
             ("INNE", f"{inne:.1f}°".replace(".", ",") if inne is not None else "–"),
             ("PUMP", f"{pump:.1f} kW".replace(".", ",") if pump is not None else "–")]
    tw = (W - 24 - 16) // 3
    for i, (label, value) in enumerate(tiles):
        x0 = 12 + i * (tw + 8)
        card(x0, 346, x0 + tw, 414)
        d.text((x0 + tw / 2 - d.textlength(label, font=font(12)) / 2, 354),
               label, font=font(12), fill=MUTED)
        d.text((x0 + tw / 2 - d.textlength(value, font=font(22)) / 2, 374),
               value, font=font(22), fill=TEXT)

    # Björklöven / service-rad
    if service_km is not None and service_km <= 2500:
        card(12, 424, W - 12, 468, fill=(60, 26, 10), edge=(160, 80, 30))
        d.text((26, 432), "KIA SERVICE", font=font(14), fill=ORANGE)
        d.text((26, 450), f"Service om {service_km:.0f} km – boka tid!",
               font=font(15, False), fill=TEXT)
    else:
        ute = num(states, "sensor.utetemperatur_vid_groventre_temperature")
        forrad = num(states, "sensor.forrad_frys_ute_temperature")
        card(12, 424, W - 12, 468)
        d.text((26, 432), "UTE GROVENTRÉ", font=font(13), fill=MUTED)
        d.text((26, 448), f"{ute:.1f}°".replace(".", ",") if ute is not None else "–",
               font=font(20), fill=TEXT)
        right_text(W - 26, 432, "FÖRRÅD", font(13), MUTED)
        right_text(W - 26, 448, f"{forrad:.1f}°".replace(".", ",") if forrad is not None else "–",
                   font(20), TEXT)
    return img


EXAMPLE = {
    "sensor.niroev_ev_battery_level": "81",
    "number.niroev_ac_charging_limit": "100",
    "sensor.niroev_total_driving_range": "287",
    "binary_sensor.ratan_17_connector_1_cable_connected": "on",
    "sensor.ratan_17_connector_1_status": "SuspendedEVSE",
    "sensor.ratan_17_power": "6600",
    "sensor.spotpris_formaterat": "1,49 kr/kWh",
    "input_text.kia_laddplan": "96→100%: 2,9 kWh, 3 kvartar. Billigast: mån 01:15–02:00 (snitt 0,42 kr/kWh).",
    "input_boolean.kia_vanta_med_laddning": "off",
    "input_boolean.billaddare_switch_6h": "off",
    "input_boolean.billaddare_switch_12h": "off",
    "sensor.kia_km_till_service": "7174",
    "sensor.temperatur_garage_temperature": "4.2",
    "sensor.temperatur_kok_temperature": "21.5",
    "sensor.utetemperatur_vid_groventre_temperature": "0.8",
    "sensor.forrad_frys_ute_temperature": "11.6",
    "sensor.pannrum_nibe_energy_log_el_current_power_consumption_32486": "1.9",
    "sensor.nordpool_kwh_se2_sek_3_10_025": {"state": "0.41", "attributes": {"raw_today": [
        {"start": (datetime.now().astimezone().replace(second=0, microsecond=0)
                   + __import__("datetime").timedelta(minutes=15 * i)).isoformat(), "value": v}
        for i, v in enumerate([0.41, 0.52, 0.38, 0.30, 0.26, 0.24, 0.28, 0.34, 0.44, 0.58, 0.66, 0.72])]}},
}


def main():
    if "--simu" in sys.argv:
        render(EXAMPLE).save("exempel.png")
        print("exempel.png skriven (320x480)")
        return

    # turing-smart-screen-python klonas bredvid detta skript av install.sh
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "turing-smart-screen-python"))
    from library.lcd.lcd_comm_rev_a import LcdCommRevA
    from library.lcd.lcd_comm import Orientation

    lcd = LcdCommRevA(com_port="AUTO", display_width=W, display_height=H)
    lcd.Reset()
    lcd.InitializeComm()
    lcd.SetBrightness(level=int(os.environ.get("BRIGHTNESS", "40")))  # rev A kan bli varm
    lcd.SetOrientation(orientation=Orientation.PORTRAIT)

    while True:
        try:
            lcd.DisplayPILImage(render(fetch_states()))
        except Exception as e:
            print(f"Fel vid uppdatering: {e}", flush=True)
        if "--once" in sys.argv:
            break
        time.sleep(int(os.environ.get("UPDATE_SECONDS", "60")))


if __name__ == "__main__":
    main()
