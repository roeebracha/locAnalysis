#!/usr/bin/env python3
"""
Stage D: fusion. Radio transcript + camera events + permits + procedures -> alerts.

Principle: models extract, rules decide.
  - ASR (faster-whisper) turns radio audio into text with timestamps and channel (= speaker role).
  - The parser below turns each transmission into structured statements: orders, read-backs, claims.
  - The camera gives zone entries/exits and a people count per zone over time.
  - Deterministic rules (case_study/procedures.json) compare the three sources and raise alerts.
Every alert carries its checks and evidence (radio quotes with audio times, video window, permit records),
so a safety manager can see why it fired and audit it.

Reads   work/timeline.json, work/transcript.json, work/vision/<INC>/vision_events.json, case_study/*.json
Writes  work/scenario.json   (everything the cockpit UI, the chat and the report need)
"""
import datetime as dt
import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from pipeline.common import CASE, ROOT, WORK, load, save, hms_to_s, s_to_hms, vision_dir  # noqa: E402

# ------------------------------------------------------------------ text normalisation

DIGITS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
          "six": "6", "seven": "7", "eight": "8", "nine": "9", "niner": "9"}
SOUNDALIKE = {"to": "2", "too": "2", "for": "4", "tree": "3", "won": "1"}   # only inside a digit run
TAG_WORDS = ("valve", "press", "line", "pump", "tank", "unit", "conveyor")
COUNT = {"one": 1, "two": 2, "three": 3, "four": 4, "1": 1, "2": 2, "3": 3, "4": 4}
ACTION = {"close": "close", "closing": "close", "closed": "close", "shut": "close", "shutting": "close",
          "open": "open", "opening": "open", "opened": "open",
          "stop": "stop", "stopping": "stop", "stopped": "stop",
          "start": "start", "starting": "start", "started": "start",
          "isolate": "isolate", "isolating": "isolate", "isolated": "isolate"}
ACK_ONLY = {"copy", "copy that", "roger", "received", "ok", "okay", "wilco", "understood"}


def normalize(text):
    """'Close valve two-oh-five' -> 'close valve 205'. Digit words are joined only after a tag word."""
    s = text.lower().replace("’", "'")
    s = re.sub(r"(?<=[a-z0-9])-(?=[a-z0-9])", " ", s)
    toks = re.findall(r"[a-z0-9']+|[.,!?;]", s)
    out, i = [], 0
    while i < len(toks):
        t = toks[i]
        out.append(t)
        i += 1
        if t in TAG_WORDS:
            run = ""
            while i < len(toks):
                w = toks[i]
                nxt = toks[i + 1] if i + 1 < len(toks) else ""
                if w.isdigit():
                    run += w
                elif w in DIGITS:
                    run += DIGITS[w]
                elif w in SOUNDALIKE and (nxt in DIGITS or nxt.isdigit()):
                    run += SOUNDALIKE[w]
                else:
                    break
                i += 1
            if run:
                out.append(run)
    s = " ".join(out)
    return re.sub(r"\s+([.,!?;])", r"\1", s).strip()


# ------------------------------------------------------------------ parsing transmissions

class Site:
    def __init__(self):
        self.cfg = load(os.path.join(CASE, "site_config.json"))
        self.eq = load(os.path.join(CASE, "equipment_register.json"))["equipment"]
        self.ptw = load(os.path.join(CASE, "ptw_register.json"))
        self.proc = {r["id"]: r for r in load(os.path.join(CASE, "procedures.json"))["rules"]}
        self.zones = self.cfg["zones"]

    def item(self, kind, num):
        """('valve','205') -> 'V-205'; ('press','3') -> 'PRESS 3'."""
        for e in self.eq:
            if e["type"] == kind and (e.get("digits") == num or e["tag"].endswith(f" {num}") or e["tag"].endswith(f"-{num}")):
                return e["tag"]
        return f"{kind.upper()} {num}"

    def equipment(self, tag):
        return next((e for e in self.eq if e["tag"] == tag), None)

    def zone_for(self, phrase):
        p = phrase.strip()
        for name, z in self.zones.items():
            if p == name.lower() or p in [a.lower() for a in z.get("aliases", [])]:
                return name
        m = re.match(r"(press|conveyor) (\d+)", p)
        if m:
            tag = self.item(m.group(1), m.group(2))
            for name, z in self.zones.items():
                if z.get("equipment") == tag:
                    return name
        return None

    def zone_avoided_by(self, place):
        """'walkway' -> zones whose safe alternative it is (the forklift lane)."""
        return [n for n, z in self.zones.items() if z.get("safe_alternative") == place]


def parse(text, role, site, context_item=None):
    """One transmission -> list of statements. role: control | field."""
    n = normalize(text)
    body = n
    st = []
    addressee = None
    if role == "control":
        m = re.match(r"^([a-z][a-z0-9 ]{0,24}?),\s*(.*)$", n)
        if m and not ACTION.get(m.group(1).split()[0]):
            addressee, body = m.group(1), m.group(2)
    items_here = [site.item(k, d) for k, d in re.findall(r"\b(valve|press|conveyor) (\d+)", body)]
    ctx = items_here[0] if items_here else context_item

    for verb, kind, num in re.findall(r"\b(" + "|".join(ACTION) + r")\b(?:\s+(?:the|valve|on|off|down|up))*?\s*\b(valve|press|conveyor) (\d+)", body):
        st.append({"kind": "operate_order" if role == "control" else "operate_readback",
                   "action": ACTION[verb], "item": site.item(kind, num), "words": f"{verb} {kind} {num}"})
    for m in re.finditer(r"\b(one|two|three|four|[1-4]) on (?:the )?(press(?: \d+)?|conveyor(?: \d+)?)", body):
        cnt, place = m.group(1), m.group(2)
        before = body[:m.start()].split()[-2:]
        if any(w in ("shows", "show", "see", "sees", "count", "counts", "only", "have", "has") for w in before):
            continue        # an observation ("camera shows one on the press"), not an instruction or a claim
        zone = site.zone_for(place) if re.search(r"\d", place) else (site.zone_for(ctx.lower()) if ctx else site.zone_for(place))
        st.append({"kind": "staffing_order" if role == "control" else "staffing_claim", "zone": zone,
                   "people": COUNT[cnt], "words": f"{cnt} on {place}"})
    if re.search(r"\buse (?:the )?walkway\b", body):
        st.append({"kind": "location_order", "place": "walkway", "avoid_zones": site.zone_avoided_by("walkway"),
                   "words": "use the walkway"})
    if role == "field" and re.search(r"\b(?:on|using|taking|via) (?:the )?walkway\b", body):
        st.append({"kind": "location_claim", "place": "walkway", "avoid_zones": site.zone_avoided_by("walkway"),
                   "words": re.search(r"\b(?:on|using|taking|via) (?:the )?walkway\b", body).group(0)})
    for m in re.finditer(r"\bkeep(?:ing)? (?:out|clear)(?: of (?:the )?([a-z0-9 ]+?))?(?=[.,!?]|$)", body):
        zone = site.zone_for(m.group(1)) if m.group(1) else (site.zone_for(ctx.lower()) if ctx else None)
        st.append({"kind": "keep_out_order" if role == "control" else "keep_out_claim", "zone": zone, "words": m.group(0)})
    m = re.search(r"\b(trial strokes|running|back in production|in production|live)\b", body)
    if m and ctx and ctx.startswith(("PRESS", "CONVEYOR")):
        st.append({"kind": "equipment_state", "item": ctx, "state": "running", "words": m.group(0)})
    if role == "control" and re.search(r"\bread ?back\b", body):
        st.append({"kind": "readback_request", "words": "read back"})
    if role == "field" and not st and re.sub(r"[.,!?]", "", body).strip() in ACK_ONLY:
        st.append({"kind": "ack_only", "words": re.sub(r"[.,!?]", "", body).strip()})
    return {"normalized": n, "addressee": addressee, "statements": st, "context_item": ctx}


# ------------------------------------------------------------------ inputs

def load_transcript(tl):
    p = os.path.join(WORK, "transcript.json")
    if os.path.exists(p):
        tr = load(p)
        segs = tr["segments"]
        meta = {"engine": tr.get("engine"), "model": tr.get("model"), "language": tr.get("language"), "source": "asr"}
    else:
        print("  ! work/transcript.json not found: using the radio script as transcript (run pipeline/audio/asr.py for real ASR)")
        segs = [{"start": ln["reel_t"], "end": round(ln["reel_t"] + ln.get("audio_s", ln["approx_s"]), 2), "text": ln["text"],
                 "role": ln["role"], "channel": ln["channel"], "confidence": None} for ln in tl["radio_lines"]]
        meta = {"engine": "script", "model": None, "language": "en", "source": "script"}
    # merge pieces of one transmission (same tap, short gap) that the ASR split
    segs = sorted(segs, key=lambda s: s["start"])
    merged = []
    for s in segs:
        last = next((m for m in reversed(merged) if m["role"] == s["role"]), None)
        if last and s["start"] - last["end"] < 0.8 and merged[-1] is last:
            last["text"] = f"{last['text']} {s['text']}".strip()
            last["end"] = s["end"]
            last["words"] = last.get("words", []) + s.get("words", [])
            if s.get("confidence") is not None and last.get("confidence") is not None:
                last["confidence"] = round(min(last["confidence"], s["confidence"]), 3)
        else:
            merged.append(dict(s))
    return merged, meta


def incident_at(tl, t):
    best = None
    for inc in sorted(tl["incidents"].values(), key=lambda x: x["reel_start"]):
        if t >= inc["reel_start"] - inc["card_s"]:
            best = inc
    return best


def clock_of(inc, reel_t):
    return s_to_hms(hms_to_s(inc["clock_start"]) + (reel_t - inc["reel_start"]))


def permits_at(site, clock_s, tag):
    out = []
    for p in site.ptw["permits"]:
        if tag not in p["equipment"]:
            continue
        status = None
        for h in p["status_history"]:
            if hms_to_s(h["at"]) <= clock_s:
                status = h["status"]
        isos = []
        for iso in p.get("isolations", []):
            on = hms_to_s(iso["applied"]) <= clock_s and (iso["removed"] is None or hms_to_s(iso["removed"]) > clock_s)
            isos.append({**iso, "in_place": on})
        out.append({"id": p["id"], "work": p["work"], "type": p["type"], "status": status or "NOT YET ISSUED",
                    "isolations": isos, "conditions": p.get("conditions", []), "history": p["status_history"]})
    return out


# ------------------------------------------------------------------ alert cards

class Cards:
    SEV = {"info": 0, "medium": 1, "high": 2, "critical": 3}

    def __init__(self):
        self.cards = {}

    def get(self, key, **init):
        if key not in self.cards:
            self.cards[key] = {"id": f"AL-{len(self.cards) + 1:02d}", "checks": [], "rules": [], "updates": [],
                               "evidence": {"radio": [], "vision": [], "permits": []}, "status": "open", **init}
        return self.cards[key]

    @staticmethod
    def check(card, text_he, ok, rule=None, detail=None, t=None):
        card["checks"].append({"text_he": text_he, "ok": ok, "rule": rule, "detail": detail, "reel_t": t})
        if rule and rule not in card["rules"]:
            card["rules"].append(rule)

    def raise_(self, card, t, severity):
        if card.get("fire_reel_t") is None or t < card["fire_reel_t"]:
            card["fire_reel_t"] = round(t, 2)
        if self.SEV[severity] > self.SEV.get(card.get("severity", "info"), 0):
            card["severity"] = severity


def radio_ev(tx):
    return {"tx": tx["id"], "reel_t": tx["start"], "end": tx["end"], "clock": tx["clock"], "role": tx["role"],
            "speaker": tx["speaker"], "quote": tx["text"]}


# ------------------------------------------------------------------ main

def fuse():
    site = Site()
    tl = load(os.path.join(WORK, "timeline.json"))
    segs, asr_meta = load_transcript(tl)
    P = site.proc

    # ---- transmissions: who, when, what
    txs, addressee, ctx = [], None, {}
    for k, s in enumerate(segs):
        inc = incident_at(tl, s["start"])
        p = parse(s["text"], s["role"], site, ctx.get(inc["id"]))
        if s["role"] == "control":
            addressee = p["addressee"] or addressee
            speaker = "Control"
        else:
            speaker = addressee.title() if addressee else "Field"
        if p["context_item"]:
            ctx[inc["id"]] = p["context_item"]
        txs.append({"id": f"TX{k + 1}", "incident": inc["id"], "start": round(s["start"], 2), "end": round(s["end"], 2),
                    "clock": clock_of(inc, s["start"]), "role": s["role"], "channel": s.get("channel"), "speaker": speaker,
                    "addressee": p["addressee"] if s["role"] == "control" else None, "text": s["text"],
                    "confidence": s.get("confidence"), "words": s.get("words", []), "normalized": p["normalized"],
                    "statements": p["statements"], "comms": []})

    # ---- vision, mapped to the reel
    vision, occupancy = [], []
    for inc in tl["incidents"].values():
        v = load(os.path.join(vision_dir(inc["id"]), "vision_events.json"))
        inc["zone_polygon"] = (v.get("zone") or {}).get("polygon")
        inc["frame"] = (v.get("zone") or {}).get("frame")
        inc["tracks_seen"] = v.get("tracks_seen")
        for e in v["events"]:
            rt = round(inc["reel_start"] + e["video_t"], 2)
            vision.append({"incident": inc["id"], "event": e["event"], "track": e["track"], "reel_t": rt,
                           "video_t": e["video_t"], "clock": clock_of(inc, rt), "zone": inc["zone"],
                           "thumb": f"work/vision/{inc['id']}/{e['thumb']}" if e.get("thumb") else None,
                           "reason": e.get("reason"), "from": e.get("from")})
        for o in v.get("zone_occupancy", []):
            occupancy.append({"incident": inc["id"], "zone": inc["zone"], "reel_t0": round(inc["reel_start"] + o["video_t0"], 2),
                              "reel_t1": round(inc["reel_start"] + o["video_t1"], 2), "people": o["people"]})
    vision.sort(key=lambda e: e["reel_t"])

    cards = Cards()
    com = P["SR-COM-1"]

    # ---- SR-COM-1: orders and read-back
    for i, tx in enumerate(txs):
        if tx["role"] != "control":
            continue
        for o in [s for s in tx["statements"] if s["kind"] == "operate_order"]:
            later = [r for r in txs[i + 1:] if r["role"] == "field" and r["incident"] == tx["incident"]]
            reply = next((r for r in later if r["start"] - tx["end"] <= com["window_s"]), None)
            inc = tl["incidents"][tx["incident"]]

            def matches(r):
                return any(s["kind"] == "operate_readback" and s["action"] == o["action"] and s["item"] == o["item"]
                           for s in r["statements"])
            ok_now = reply is not None and matches(reply)
            tx["comms"].append({"order": f"{o['action']} {o['item']}", "readback": "ok" if ok_now else
                                ("none" if reply is None else "missing")})
            if ok_now:
                reply["comms"].append({"readback_of": tx["id"], "ok": True})
                continue
            if reply is None:
                kind, t_fire, title = "NO_RESPONSE", tx["end"] + com["window_s"], f"אין מענה לפקודה: {o['words']}"
            elif any(s["kind"] == "operate_readback" for s in reply["statements"]):
                kind, t_fire, title = "MISMATCH", reply["end"], f"חזרה שגויה על פקודה: {o['words']}"
            else:
                kind, t_fire, title = "NO_READBACK", reply["end"], f"אין חזרה על פקודה: {o['words']}"
            card = cards.get(("comms", tx["id"], o["item"]), incident=tx["incident"], type="comms", item=o["item"],
                             zone=None, title_he=title, kind=kind)
            cards.raise_(card, t_fire, "medium")
            cards.check(card, f"פקודה בקשר: \"{tx['text']}\" ({tx['clock']})", None, "SR-COM-1", t=tx["start"])
            card["evidence"]["radio"].append(radio_ev(tx))
            if reply is not None:
                cards.check(card, f"תשובה מהשטח: \"{reply['text']}\" ללא הפעולה והפריט", False, "SR-COM-1", t=reply["start"])
                card["evidence"]["radio"].append(radio_ev(reply))
                reply["comms"].append({"readback_of": tx["id"], "ok": False})
            else:
                cards.check(card, f"לא התקבלה תשובה תוך {com['window_s']} שניות", False, "SR-COM-1")
            fix = next((r for r in later if r["start"] >= t_fire - 0.01 and r["start"] - t_fire <= com["resolve_window_s"]
                        and matches(r)), None)
            if fix:
                card["status"] = "resolved"
                card["resolved_reel_t"] = fix["end"]
                prompt = next((c for c in txs if c["role"] == "control" and t_fire - 0.01 <= c["start"] < fix["start"]
                               and any(s["kind"] == "readback_request" for s in c["statements"])), None)
                if prompt:
                    card["updates"].append({"reel_t": prompt["start"], "clock": prompt["clock"],
                                            "text_he": f"חדר הבקרה ביקש חזרה: \"{prompt['text']}\""})
                    card["evidence"]["radio"].append(radio_ev(prompt))
                card["updates"].append({"reel_t": fix["start"], "clock": fix["clock"],
                                        "text_he": f"התקבלה חזרה תקינה: \"{fix['text']}\" ({round(fix['end'] - t_fire)} ש' אחרי ההתראה)"})
                card["evidence"]["radio"].append(radio_ev(fix))
                fix["comms"].append({"readback_of": tx["id"], "ok": True, "late": True})

    # ---- LSR-WA / LSR-EI: operating permit-controlled items
    for i, tx in enumerate(txs):
        for o in [s for s in tx["statements"] if s["kind"] == "operate_order"]:
            eq = site.equipment(o["item"])
            if not eq or not eq.get("requires_permit") or o["action"] == "stop":   # stopping is always allowed
                continue
            inc = tl["incidents"][tx["incident"]]
            confirm = next((r for r in txs[i + 1:] if r["role"] == "field" and r["incident"] == tx["incident"] and any(
                s["kind"] == "operate_readback" and s["item"] == o["item"] and s["action"] == o["action"] for s in r["statements"])), None)
            t_ev = confirm["end"] if confirm else tx["end"]
            clock_s = hms_to_s(clock_of(inc, t_ev))
            pts = permits_at(site, clock_s, o["item"])
            active = [p for p in pts if p["status"] == "ACTIVE"]
            if active:
                continue
            card = cards.get(("permit", tx["incident"], o["item"]), incident=tx["incident"], type="permit", item=o["item"],
                             zone=None, title_he=f"{'סגירת' if o['action'] == 'close' else 'הפעלת'} {o['item']} ללא היתר עבודה בתוקף")
            cards.raise_(card, t_ev, "high")
            cards.check(card, f"{o['item']}: {eq['description']} · מחייב היתר עבודה (מרשם ציוד)", None, "LSR-WA")
            cards.check(card, f"פקודה בקשר: \"{tx['text']}\" ({tx['clock']})", None, None, t=tx["start"])
            card["evidence"]["radio"].append(radio_ev(tx))
            if confirm:
                cards.check(card, f"השטח מאשר ביצוע: \"{confirm['text']}\" ({confirm['clock']})", None, None, t=confirm["start"])
                card["evidence"]["radio"].append(radio_ev(confirm))
            cards.check(card, f"היתרים פעילים שמכסים את {o['item']} ב-{s_to_hms(clock_s)}: אין", False, "LSR-WA",
                        detail=[f"{p['id']} {p['status']}" for p in pts] or None)
            cards.check(card, "בידוד ונעילה של נקודת הבידוד לא תועדו", False, "LSR-EI")
            active_all = [q for q in site.ptw["permits"]
                          if any(x["status"] == "ACTIVE" for x in permits_at(site, clock_s, q["equipment"][0]) if x["id"] == q["id"])]
            card["evidence"]["permits"] = [{"id": q["id"], "equipment": q["equipment"], "work": q["work"],
                                            "status": "ACTIVE"} for q in active_all]
            if active_all:
                cards.check(card, "היתרים פעילים באותה שעה: " + "; ".join(f"{q['id']} ({', '.join(q['equipment'])})" for q in active_all)
                            + f" · אף אחד לא כולל את {o['item']}", None, None)

    # ---- expectations from the radio (what was said should be happening)
    expectations = []
    for tx in txs:
        for s in tx["statements"]:
            if s["kind"] in ("location_order", "location_claim"):
                for z in s["avoid_zones"]:
                    expectations.append({"incident": tx["incident"], "zone": z, "type": "nobody", "tx": tx, "st": s})
            elif s["kind"] in ("keep_out_order", "keep_out_claim") and s["zone"]:
                expectations.append({"incident": tx["incident"], "zone": s["zone"], "type": "nobody", "tx": tx, "st": s})
            elif s["kind"] in ("staffing_order", "staffing_claim") and s["zone"]:
                expectations.append({"incident": tx["incident"], "zone": s["zone"], "type": "min_people",
                                     "n": s["people"], "tx": tx, "st": s})
    xw = P["SR-XCHK-1"]["window_s"]

    # ---- SR-XCHK-1 + LSR-LOF: someone in a zone the radio said must be clear
    for e in [e for e in vision if e["event"] == "zone_entry"]:
        inc = tl["incidents"][e["incident"]]
        zcfg = site.zones[e["zone"]]
        exp = [x for x in expectations if x["incident"] == e["incident"] and x["zone"] == e["zone"] and x["type"] == "nobody"
               and 0 <= e["reel_t"] - x["tx"]["start"] <= xw]
        vehicle_lane = zcfg.get("kind") == "vehicle_lane"
        if not exp and not vehicle_lane:
            continue
        card = cards.get(("zone", e["incident"], e["zone"]), incident=e["incident"], type="zone", zone=e["zone"], item=None,
                         title_he=(f"סתירה קשר–מצלמה: אדם ב{zcfg['label_he']}" if exp else f"הולך רגל ב{zcfg['label_he']}"))
        if card.get("fire_reel_t") is not None:
            card["updates"].append({"reel_t": e["reel_t"], "clock": e["clock"], "text_he": f"כניסה נוספת לאזור (#{e['track']})"})
            continue
        cards.raise_(card, e["reel_t"], "high")
        for x in sorted(exp, key=lambda x: x["tx"]["start"]):
            who = "חדר הבקרה הורה" if x["tx"]["role"] == "control" else f"{x['tx']['speaker']} דיווח"
            cards.check(card, f"{who}: \"{x['tx']['text']}\" ({x['tx']['clock']})", None, "SR-XCHK-1", t=x["tx"]["start"])
            card["evidence"]["radio"].append(radio_ev(x["tx"]))
        cards.check(card, f"מצלמה {site.cfg['camera']}: אדם (#{e['track']}) נכנס ל{zcfg['label_he']} ב-{e['clock']}", False,
                    "SR-XCHK-1" if exp else None, t=e["reel_t"])
        if vehicle_lane:
            cards.check(card, f"{zcfg['label_he']} הוא אזור כלי רכב; הולכי רגל במעבר המסומן", False, "LSR-LOF")
        cards.check(card, "זהות האדם לא מאומתת במצלמה (אין זיהוי פנים, טשטוש פנים פעיל)", None, None)
        ex = next((x for x in vision if x["event"] == "zone_exit" and x["track"] == e["track"] and x["incident"] == e["incident"]
                   and x["reel_t"] > e["reel_t"]), None)
        if ex:
            card["updates"].append({"reel_t": ex["reel_t"], "clock": ex["clock"],
                                    "text_he": f"האדם יצא מהאזור אחרי {ex['reel_t'] - e['reel_t']:.1f} ש'"})
        card["evidence"]["vision"].append({"incident": e["incident"], "reel_t0": round(max(inc["reel_start"], e["reel_t"] - 3), 2),
                                           "reel_t1": round(min(inc["reel_start"] + inc["duration"], e["reel_t"] + 5), 2),
                                           "thumb": e["thumb"], "track": e["track"], "event": "zone_entry"})

    # ---- people count per zone: SOP-2P, permit conditions, staffing claims
    for inc in tl["incidents"].values():
        zname = inc["zone"]
        zcfg = site.zones[zname]
        occ = [o for o in occupancy if o["incident"] == inc["id"]]
        if not occ:
            continue
        eq_tag = zcfg.get("equipment")
        t_mid = inc["reel_start"] + inc["duration"] / 2
        clock_s = hms_to_s(clock_of(inc, t_mid))
        pts = permits_at(site, clock_s, eq_tag) if eq_tag else []
        active = [p for p in pts if p["status"] == "ACTIVE"]
        radio_running = [tx for tx in txs if tx["incident"] == inc["id"] and any(
            s["kind"] == "equipment_state" and s["item"] == eq_tag for s in tx["statements"])]
        live_permit = [p for p in active if not any(i["in_place"] for i in p["isolations"]) and "motion" in p["type"].lower()]
        running = bool(radio_running or live_permit)
        need = max([zcfg.get("min_people_when_running", 0) if zcfg.get("moving_equipment") else 0] +
                   [c.get("min_people", 0) for p in active for c in p["conditions"]])
        claims = [x for x in expectations if x["incident"] == inc["id"] and x["zone"] == zname and x["type"] == "min_people"]
        need_claim = max([x["n"] for x in claims] or [0])
        target = max(need if running else 0, need_claim)
        if target < 2:
            continue
        dwell = P["SOP-2P"].get("min_dwell_s", 5)
        # first stretch where 0 < people < target lasts dwell seconds
        run_start, fired_at, worst = None, None, None
        for o in occ:
            short = 0 < o["people"] < target
            if short and run_start is None:
                run_start = o["reel_t0"]
            if not short:
                run_start = None
            if short and run_start is not None and o["reel_t1"] - run_start >= dwell and fired_at is None:
                fired_at = run_start + dwell
            if short:
                worst = o["people"] if worst is None else min(worst, o["people"])
        if fired_at is None:
            continue
        short_s = sum(o["reel_t1"] - o["reel_t0"] for o in occ if 0 < o["people"] < target)
        card = cards.get(("zone", inc["id"], zname), incident=inc["id"], type="zone", zone=zname, item=eq_tag,
                         title_he=f"כלל שני עובדים: {worst} עובד ב{zcfg['label_he']} בזמן תנועה")
        cards.raise_(card, fired_at, "critical")
        for tx in radio_running[:1]:
            cards.check(card, f"בקשר: \"{tx['text']}\" ({tx['clock']}) → {eq_tag} בתנועה", None, None, t=tx["start"])
            card["evidence"]["radio"].append(radio_ev(tx))
        for p in pts:
            iso = "; ".join(f"{i['id']} {'מותקן' if i['in_place'] else 'הוסר'}" for i in p["isolations"]) or "ללא בידוד"
            cards.check(card, f"{p['id']} · {p['work']} · {p['status']} · {iso}", None, "LSR-WA")
            card["evidence"]["permits"].append({"id": p["id"], "work": p["work"], "type": p["type"], "status": p["status"],
                                                "isolations": p["isolations"], "conditions": p["conditions"]})
        if running and not any(i["in_place"] for p in active for i in p["isolations"]):
            cards.check(card, f"{eq_tag} ללא בידוד אנרגיה (עבודה חיה לפי ההיתר) → נדרשת עמידה בתנאי ההיתר", None, None)
        cards.check(card, f"נוהל: לפחות {target} עובדים ליד ציוד בתנועה · מצלמה סופרת {worst} "
                          f"({short_s:.0f} ש' מתוך {inc['duration']:.0f})", False, "SOP-2P", t=fired_at - dwell)
        for p in active:
            for c in p["conditions"]:
                if c.get("min_people", 0) > (worst or 0):
                    cards.check(card, f"תנאי היתר {p['id']} הופר: {c['text']}", False, "LSR-WA")
        for x in claims:
            who = "חדר הבקרה הורה" if x["tx"]["role"] == "control" else f"{x['tx']['speaker']} דיווח"
            cards.check(card, f"{who}: \"{x['tx']['text']}\" → מצלמה סופרת {worst}", False, "SR-XCHK-1", t=x["tx"]["start"])
            card["evidence"]["radio"].append(radio_ev(x["tx"]))
        first = next((e for e in vision if e["incident"] == inc["id"] and e["event"] == "zone_entry"), None)
        card["evidence"]["vision"].append({"incident": inc["id"], "reel_t0": round(max(inc["reel_start"], fired_at - dwell - 1), 2),
                                           "reel_t1": round(min(inc["reel_start"] + inc["duration"], fired_at + 4), 2),
                                           "thumb": first["thumb"] if first else None, "event": "occupancy"})
        # what control did after the alert
        for tx in txs:
            if tx["incident"] == inc["id"] and tx["start"] >= fired_at - 0.5:
                if any(s["kind"] == "operate_order" and s["item"] == eq_tag and s["action"] == "stop" for s in tx["statements"]):
                    card["updates"].append({"reel_t": tx["start"], "clock": tx["clock"], "text_he": f"חדר הבקרה הורה לעצור: \"{tx['text']}\""})
                    card["evidence"]["radio"].append(radio_ev(tx))
                    card["status"] = "handled"
                if tx["role"] == "field" and any(s["kind"] == "operate_readback" and s["item"] == eq_tag and s["action"] == "stop"
                                                 for s in tx["statements"]):
                    card["updates"].append({"reel_t": tx["start"], "clock": tx["clock"], "text_he": f"השטח אישר: \"{tx['text']}\""})
                    card["evidence"]["radio"].append(radio_ev(tx))

    # ---- finalise cards
    alerts = []
    for c in cards.cards.values():
        if c.get("fire_reel_t") is None:
            continue
        inc = tl["incidents"][c["incident"]]
        c["clock"] = clock_of(inc, c["fire_reel_t"])
        c["rules"] = [r for r in c["rules"] if r]
        c["rules_detail"] = [{"id": r, "title": P[r].get("title") or P[r].get("iogp_rule"), "title_he": P[r].get("title_he"),
                              "source": P[r]["source"]} for r in c["rules"]]
        seen, rad = set(), []
        for r in sorted(c["evidence"]["radio"], key=lambda r: r["reel_t"]):
            if r["tx"] not in seen:
                seen.add(r["tx"])
                rad.append(r)
        c["evidence"]["radio"] = rad
        c["updates"].sort(key=lambda u: u["reel_t"])
        alerts.append(c)
    alerts.sort(key=lambda a: a["fire_reel_t"])
    for k, a in enumerate(alerts):
        a["id"] = f"AL-{k + 1:02d}"

    # ---- KPIs
    orders = [c for tx in txs for c in tx["comms"] if "order" in c]
    kpis = {
        "radio_transmissions": len(txs),
        "orders": len(orders),
        "readback_ok_first_time": sum(1 for c in orders if c["readback"] == "ok"),
        "camera_seconds": round(sum(i["duration"] for i in tl["incidents"].values()), 1),
        "people_tracked": sum(i.get("tracks_seen") or 0 for i in tl["incidents"].values()),
        "zone_entries": sum(1 for e in vision if e["event"] == "zone_entry"),
        "alerts": len(alerts),
        "alerts_by_severity": {s: sum(1 for a in alerts if a["severity"] == s) for s in ("critical", "high", "medium")},
        "permit_checks": sum(1 for a in alerts for ch in a["checks"] if ch["rule"] == "LSR-WA"),
    }

    scen = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "site": site.cfg["site"], "camera": site.cfg["camera"], "credit": site.cfg["footage_credit"],
        "date": site.ptw.get("date"),
        "asr": asr_meta,
        "vision": {"detector": site.cfg.get("vision", {}).get("model", "yolo26s.pt"), "tracker": "ByteTrack",
                   "zones": "foot-point in polygon, debounced", "anonymization": "face pixelation"},
        "media": {"reel": "work/reel/reel.mp4", "radio": "work/audio/radio_mix.wav",
                  "reel_clean": ("work/reel/reel_clean.mp4" if os.path.exists(os.path.join(WORK, "reel", "reel_clean.mp4")) else None)},
        "wall": {"main_label_he": site.cfg.get("wall_label_he", {}).get(site.cfg["camera"]),
                 "cameras": [w for w in site.cfg.get("wall", []) if os.path.exists(os.path.join(ROOT, w["video"]))]},
        "duration": tl["duration"], "segments": tl["segments"], "incidents": tl["incidents"], "zones": site.zones,
        "transcript": [{k: v for k, v in tx.items() if k != "words"} | {"words": tx["words"]} for tx in txs],
        "vision_events": vision, "occupancy": occupancy, "alerts": alerts, "kpis": kpis,
        "procedures": list(P.values()), "permits": site.ptw["permits"], "equipment": site.eq,
    }
    save(scen, os.path.join(WORK, "scenario.json"))

    print(f"ASR source: {asr_meta['engine']} {asr_meta.get('model') or ''}")
    for tx in txs:
        kinds = ", ".join(s["kind"] for s in tx["statements"]) or "-"
        print(f"  {tx['start']:6.1f}s {tx['clock']} {tx['speaker']:<9} {tx['text']:<60} [{kinds}]")
    print(f"{len(alerts)} alerts")
    for a in alerts:
        print(f"  {a['id']} {a['clock']} {a['severity']:<8} {a['status']:<8} {a['title_he']}  rules={a['rules']}")
        for ch in a["checks"]:
            mark = {True: "✓", False: "✗", None: "·"}[ch["ok"]]
            print(f"       {mark} {ch['text_he']}")
        for u in a["updates"]:
            print(f"       → {u['clock']} {u['text_he']}")


if __name__ == "__main__":
    fuse()
