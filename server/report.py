"""
Shift safety report for the safety shift manager / EHS manager.
The structure and every fact come from scenario.json (deterministic). The LLM, if available,
only writes the short narrative summary on top, from the same facts.
"""
import datetime as dt

from grounding import SEV_HE, STATUS_HE

ACTIONS = {
    "SR-COM-1": "תדריך קצר למשמרת על חזרה מלאה על פקודות (פעולה + פריט); 'קופי' אינו read-back.",
    "LSR-WA": "בירור מול בעל ההיתר והמפעיל: מי אישר את הפעולה, ומה ההיתר שהיה צריך לכסות אותה.",
    "LSR-EI": "אימות מצב בידוד ונעילה לפני חידוש עבודה; עדכון רישום הבידודים.",
    "SR-XCHK-1": "תחקיר נקודתי: למה הדיווח בקשר לא תאם את מה שקרה בשטח.",
    "LSR-LOF": "תזכורת להולכי רגל להישאר במעבר המסומן; לבחון מעבר חצייה מסומן באזור.",
    "SOP-2P": "לא לחדש עבודה ליד ציוד בתנועה בלי עובד שני ליד עצירת החירום; לבדוק את תנאי ההיתר עם בעל ההיתר.",
}


def build(sc):
    alerts = sc["alerts"]
    k = sc["kpis"]
    incs = list(sc["incidents"].values())
    first = min(i["clock_start"] for i in incs)
    last_inc = max(incs, key=lambda i: i["clock_start"])
    rules_hit = sorted({r for a in alerts for r in a["rules"]})
    proc = {r["id"]: r for r in sc["procedures"]}
    sections = []
    for a in alerts:
        inc = sc["incidents"][a["incident"]]
        sections.append({
            "id": a["id"], "clock": a["clock"], "severity": a["severity"], "severity_he": SEV_HE[a["severity"]],
            "status": a["status"], "status_he": STATUS_HE.get(a["status"], a["status"]), "title_he": a["title_he"],
            "incident": inc.get("title_he") or inc["title"],
            "findings": [{"ok": c["ok"], "text_he": c["text_he"], "rule": c["rule"]} for c in a["checks"]],
            "actions_taken": [f"{u['clock']} · {u['text_he']}" for u in a["updates"]],
            "radio": [f"{r['clock']} · {r['speaker']}: \"{r['quote']}\"" for r in a["evidence"]["radio"]],
            "video": [{"reel_t0": v["reel_t0"], "reel_t1": v["reel_t1"], "thumb": v.get("thumb")} for v in a["evidence"]["vision"]],
            "rules": [{"id": r, "name": proc[r].get("title_he") or proc[r].get("title") or proc[r].get("iogp_rule"),
                       "source": proc[r]["source"]} for r in a["rules"]],
        })
    open_items = [{"alert": a["id"], "text_he": a["title_he"]} for a in alerts if a["status"] == "open"]
    recs = [{"rule": r, "text_he": ACTIONS[r]} for r in rules_hit if r in ACTIONS]
    summary_points = [
        f"{len(alerts)} התראות: " + ", ".join(f"{v} {SEV_HE[s]}" for s, v in k["alerts_by_severity"].items() if v),
        f"פקודות בקשר: {k['orders']}; read-back תקין בפעם הראשונה: {k['readback_ok_first_time']} מתוך {k['orders']}",
        f"ניטור וידאו: {k['camera_seconds']:.0f} ש' ממצלמה {sc['camera']}, {k['people_tracked']} מסלולי אנשים, "
        f"{k['zone_entries']} כניסות לאזורים מנוטרים",
        f"התראות פתוחות בסוף התקופה: {len(open_items)}",
    ]
    return {
        "title_he": "דוח בטיחות משמרת",
        "audience_he": "למנהל משמרת הבטיחות / מנהל EHS",
        "site": sc["site"], "date": sc.get("date"), "camera": sc["camera"],
        "period": f"{first[:5]} – {last_inc['clock_start'][:5]}",
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "sources_he": [f"ערוץ קשר (תמלול: {sc['asr']['engine']} {sc['asr'].get('model') or ''})".strip(),
                       f"מצלמה {sc['camera']} ({sc['vision']['detector']}, {sc['vision']['tracker']})",
                       "רישום היתרי עבודה ובידודים", "נהלים: IOGP Life-Saving Rules + כללי אתר להמחשה"],
        "summary_points": summary_points, "narrative": None, "kpis": k, "alerts": sections,
        "open_items": open_items, "recommendations": recs,
        "limitations_he": ["המצלמה לא מזהה אנשים בשמם; שיוך אדם בווידאו לדובר בקשר אינו ודאי.",
                           "הקשר, ההיתרים והבידודים בהדגמה זו שוחזרו להמחשה; הווידאו אמיתי.",
                           "הנהלים כאן הם IOGP וכללי אתר לדוגמה; בפיילוט יוחלפו בנהלי האתר."],
        "credit": sc["credit"],
    }


NARRATIVE_PROMPT = """כתוב סיכום מנהלים קצר (4–6 משפטים, עברית, ענייני, בלי הקדמה) למנהל משמרת הבטיחות,
על סמך הממצאים בלבד. פתח בממצא החמור ביותר, ציין שעות ומזהי התראות, וסיים במה שדורש טיפול.
אל תמציא פרטים שלא מופיעים.
חשוב: ציטוט מהקשר הוא מה שנאמר, לא מה שקרה. מה שקרה הוא מה שהמצלמה ספרה או מה שמופיע במרשם ההיתרים.
כשהקשר והמצלמה סותרים, כתוב זאת כסתירה ("בקשר נאמר X, המצלמה הראתה Y") ואל תציג את דברי הקשר כעובדה.

ממצאים:
"""


def narrative_input(rep):
    lines = list(rep["summary_points"])
    for a in rep["alerts"]:
        lines.append(f"{a['id']} {a['clock']} ({a['severity_he']}, {a['status_he']}): {a['title_he']}")
        lines += [f"  - {'הפרה' if f['ok'] is False else 'מידע'}: {f['text_he']}" for f in a["findings"]]
        lines += [f"  - פעולה: {t}" for t in a["actions_taken"]]
    return "\n".join(lines)


def fallback_narrative(rep):
    worst = sorted(rep["alerts"], key=lambda a: ["medium", "high", "critical"].index(a["severity"]), reverse=True)
    parts = []
    if worst:
        w = worst[0]
        parts.append(f"הממצא החמור ביותר: {w['title_he']} ({w['id']}, {w['clock']}, חומרה {w['severity_he']}).")
    for a in rep["alerts"]:
        if worst and a["id"] == worst[0]["id"]:
            continue
        parts.append(f"{a['clock']}: {a['title_he']} ({a['id']}, {a['status_he']}).")
    if rep["open_items"]:
        parts.append(f"נותרו {len(rep['open_items'])} התראות פתוחות שדורשות בירור.")
    return " ".join(parts)
