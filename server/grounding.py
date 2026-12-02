"""
Grounding for the chat and the report: turn scenario.json into a compact fact sheet the local LLM
answers from, and a no-LLM fallback that answers common questions straight from the data.
"""
import re

SEV_HE = {"critical": "קריטי", "high": "גבוה", "medium": "בינוני", "info": "מידע"}
STATUS_HE = {"open": "פתוחה", "resolved": "נפתרה", "handled": "טופלה"}
EVENT_HE = {"zone_entry": "כניסה לאזור", "zone_exit": "יציאה מאזור", "track_handover": "המשך מעקב"}


def facts(sc, upto_reel_t=None):
    """Everything the model may use, as plain text with times. upto_reel_t limits it to what happened so far."""
    def seen(t):
        return upto_reel_t is None or t <= upto_reel_t + 0.01

    L = [f"אתר: {sc['site']} · תאריך: {sc.get('date')} · מצלמה: {sc['camera']}",
         f"מקור תמלול: {sc['asr']['engine']} {sc['asr'].get('model') or ''} · זיהוי וידאו: {sc['vision']['detector']} + {sc['vision']['tracker']}",
         "", "## אירועים (קטעי מצלמה)"]
    for inc in sc["incidents"].values():
        z = sc["zones"][inc["zone"]]
        L.append(f"- {inc['id']}: {inc.get('title_he') or inc['title']} · אזור מנוטר: {z['label_he']} ({inc['zone']}) · "
                 f"התחלה {inc['clock_start']} · אורך {inc['duration']:.0f} ש'")
    L += ["", "## תמלול קשר (שעה · דובר · טקסט · ניתוח)"]
    for tx in sc["transcript"]:
        if not seen(tx["start"]):
            continue
        kinds = ", ".join(s["kind"] for s in tx["statements"])
        rb = "; ".join(("read-back תקין" if c.get("ok") else "ללא read-back") for c in tx["comms"] if "ok" in c)
        L.append(f"- {tx['clock']} [{tx['incident']}] {tx['speaker']}: \"{tx['text']}\"" + (f" ({kinds})" if kinds else "")
                 + (f" [{rb}]" if rb else ""))
    L += ["", "## אירועי מצלמה"]
    for e in sc["vision_events"]:
        if seen(e["reel_t"]) and e["event"] in EVENT_HE:
            L.append(f"- {e['clock']} [{e['incident']}] {EVENT_HE[e['event']]} · {sc['zones'][e['zone']]['label_he']} · אדם #{e['track']}")
    for inc in sc["incidents"].values():
        occ = [o for o in sc["occupancy"] if o["incident"] == inc["id"] and seen(o["reel_t0"])]
        if occ:
            mx = max(o["people"] for o in occ)
            L.append(f"- [{inc['id']}] מספר אנשים מקסימלי באזור {sc['zones'][inc['zone']]['label_he']}: {mx}")
    L += ["", "## התראות"]
    for a in sc["alerts"]:
        if not seen(a["fire_reel_t"]):
            continue
        L.append(f"- {a['id']} · {a['clock']} · חומרה {SEV_HE[a['severity']]} · סטטוס {STATUS_HE.get(a['status'], a['status'])} · "
                 f"{a['title_he']} · כללים: {', '.join(a['rules'])}")
        for ch in a["checks"]:
            mark = {True: "תקין", False: "הפרה", None: "מידע"}[ch["ok"]]
            L.append(f"    · [{mark}] {ch['text_he']}")
        for u in a["updates"]:
            if seen(u["reel_t"]):
                L.append(f"    → {u['clock']} {u['text_he']}")
    L += ["", "## היתרי עבודה"]
    for p in sc["permits"]:
        hist = ", ".join(f"{h['status']} {h['at']}" for h in p["status_history"])
        iso = "; ".join(f"{i['id']} {i['device']} הותקן {i['applied']}" + (f" הוסר {i['removed']}" if i.get("removed") else "")
                        for i in p.get("isolations", [])) or "ללא"
        cond = "; ".join(c["text"] for c in p.get("conditions", [])) or "ללא"
        L.append(f"- {p['id']} · {', '.join(p['equipment'])} · {p['work']} · {p['type']} · {hist} · בידודים: {iso} · תנאים: {cond}")
    L += ["", "## נהלים וכללים"]
    for r in sc["procedures"]:
        name = r.get("title") or f"IOGP Life-Saving Rule: {r.get('iogp_rule')}"
        L.append(f"- {r['id']} ({r['source']}) {name} / {r.get('title_he', '')}: {r['text']}")
    L += ["", f"## מדדים: {sc['kpis']}", "", f"הערת מקור: {sc['credit']}"]
    return "\n".join(L)


SYSTEM = """אתה עוזר בטיחות בחדר בקרה של מתקן תעשייתי. אתה עונה למנהל משמרת הבטיחות או למנהל EHS.
ענה רק על סמך הנתונים שלמטה (תמלול קשר, אירועי מצלמה, היתרי עבודה, נהלים והתראות). אם משהו לא מופיע בנתונים, אמור שאין לך מידע על זה.
ציין שעות ומזהי התראות (AL-xx), היתרים (PTW-xxxx) וכללים (SR-COM-1, SOP-2P, LSR-WA וכו') כשהם רלוונטיים.
המצלמה לא מזהה אנשים בשמם; אל תייחס זהות לאדם במצלמה כעובדה.
ענה בשפה שבה נשאלת (עברית או אנגלית), בקצרה ובענייניות, בלי הקדמות.

=== נתוני המשמרת ===
"""


def fallback_answer(sc, q, upto_reel_t=None):
    """Answers without an LLM, straight from the data, for when Ollama is not running."""
    ql = q.lower()
    alerts = [a for a in sc["alerts"] if upto_reel_t is None or a["fire_reel_t"] <= upto_reel_t + 0.01]
    out = []
    # a question about one alert, zone or item: give that alert's reasoning
    keys = {}
    for a in alerts:
        ks = {a["id"].lower()}
        if a.get("zone"):
            z = sc["zones"][a["zone"]]
            ks |= {a["zone"].lower(), z["label_he"]} | {x.lower() for x in z.get("aliases", [])}
        if a.get("item"):
            ks |= {a["item"].lower(), a["item"].lower().replace("v-", "")}
        keys[a["id"]] = ks
    hit = [a for a in alerts if any(k and k in ql for k in keys[a["id"]])]
    for a in hit:
        out.append(f"{a['id']} · {a['clock']} · {SEV_HE[a['severity']]} · {a['title_he']} ({STATUS_HE.get(a['status'], a['status'])})")
        out += [f"  {'✕' if c['ok'] is False else '•'} {c['text_he']}" for c in a["checks"]]
        out += [f"  → {u['clock']} {u['text_he']}" for u in a["updates"]]
        out.append(f"  כללים: {', '.join(a['rules'])}")
    if hit:
        out.append("\n(מענה ישיר מהנתונים, ללא מודל שפה: Ollama לא זמין)")
        return "\n".join(out)
    m = re.search(r"\b(\d{1,2}):(\d{2})\b", q)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        near = [a for a in alerts if a["clock"].startswith(f"{hh:02d}:{mm:02d}")]
        txs = [t for t in sc["transcript"] if t["clock"].startswith(f"{hh:02d}:{mm:02d}")]
        if txs:
            out.append(f"קשר בשעה {hh:02d}:{mm:02d}:")
            out += [f"- {t['clock']} {t['speaker']}: \"{t['text']}\"" for t in txs]
        if near:
            out.append("התראות:")
            out += [f"- {a['id']} {a['clock']} {a['title_he']}" for a in near]
    if any(w in ql for w in ("היתר", "permit", "ptw", "פרמיט")):
        out.append("היתרי עבודה:")
        for p in sc["permits"]:
            hist = ", ".join(f"{h['status']} {h['at']}" for h in p["status_history"])
            out.append(f"- {p['id']} · {', '.join(p['equipment'])} · {p['work']} · {hist}")
    if any(w in ql for w in ("read", "חזר", "פקוד", "קשר")):
        k = sc["kpis"]
        out.append(f"פקודות בקשר: {k['orders']}, מתוכן {k['readback_ok_first_time']} עם read-back תקין בפעם הראשונה.")
        out += [f"- {a['id']} {a['clock']} {a['title_he']} ({STATUS_HE.get(a['status'], a['status'])})"
                for a in alerts if a["type"] == "comms"]
    if any(w in ql for w in ("נוהל", "כלל", "procedure", "rule", "iogp")):
        out += [f"- {r['id']}: {r.get('title_he') or r.get('title')}: {r['text']}" for r in sc["procedures"]]
    if not out or any(w in ql for w in ("התרא", "alert", "סיכום", "summary")):
        out.append(f"{len(alerts)} התראות:")
        for a in alerts:
            out.append(f"- {a['id']} · {a['clock']} · {SEV_HE[a['severity']]} · {a['title_he']} · "
                       f"{STATUS_HE.get(a['status'], a['status'])}")
    out.append("\n(מענה ישיר מהנתונים, ללא מודל שפה: Ollama לא זמין)")
    return "\n".join(out)
