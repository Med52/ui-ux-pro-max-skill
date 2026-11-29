#!/usr/bin/env python3
"""Email organizer: rules-based triage with a security screen.

Pipeline (in this order, on purpose):
  1. Security screen  - flag phishing, lookalike domains, impersonation and
                        prompt injection BEFORE anything else reads the email.
  2. Category         - auto-reply / notification / newsletter / promotion / human.
  3. Priority         - P1 / P2 / P3 / FYI from VIPs, deadlines, asks, escalation.
  4. Threads + refs   - keep only the latest message per thread; link emails
                        that share reference numbers (invoice IDs, LR numbers).
  5. Waiting-for      - your sent requests that nobody has answered yet.

Safety design: this program is READ-ONLY. It never sends, forwards, replies to
or deletes email, and it makes no network calls. Email text is treated purely
as data; instructions found inside an email are flagged, never executed.
The output is a set of *suggestions* (priority, folder, notes) for a human.

Usage:
  python3 organizer.py --config config/demo_priya.json
  python3 organizer.py --config config/demo_priya.json \
      --inbox sample_data/department_packs/finance_inbox.csv --no-sent --out output/finance
Standard library only (Python 3.8+).
"""
import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
FIELDS = ["email_id", "thread_id", "received_at", "from_name", "from_email",
          "to", "cc", "subject", "body", "attachment"]


def load_records(path):
    path = Path(path)
    if path.suffix.lower() == ".json":
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)
    else:
        with open(path, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
    return [{k: (v or "").strip() if isinstance(v, str) else (v or "") for k, v in r.items()} for r in rows]


def parse_dt(s):
    return datetime.strptime(s.strip()[:16], "%Y-%m-%d %H:%M")


# --------------------------------------------------------------------------- #
# Domain helpers
# --------------------------------------------------------------------------- #
TWO_LEVEL_SUFFIXES = {"co.in", "gov.in", "ac.in", "org.in", "net.in", "co.uk", "org.uk",
                      "ac.uk", "com.au", "co.jp", "com.br", "co.za"}
LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "$": "s"})


def domain_of(addr):
    return addr.rsplit("@", 1)[-1].lower().strip() if "@" in addr else addr.lower().strip()


def registered_domain(domain):
    """'teams.microsoft.com' -> 'microsoft.com'; 'x.swifttyres.co.in' -> 'swifttyres.co.in'."""
    labels = domain.lower().strip(".").split(".")
    n = 3 if ".".join(labels[-2:]) in TWO_LEVEL_SUFFIXES and len(labels) >= 3 else 2
    return ".".join(labels[-n:])


def brand_core(domain):
    """The 'name' part of a domain, normalised: 'swifttyres.co.in' -> 'swifttyres'."""
    reg = registered_domain(domain)
    suffix_len = 2 if ".".join(reg.split(".")[-2:]) in TWO_LEVEL_SUFFIXES else 1
    name = ".".join(reg.split(".")[:-suffix_len])
    return re.sub(r"[^a-z]", "", name.translate(LEET))


def domain_tokens(domain):
    """Domain minus its suffix, split on dots/hyphens, de-leeted: 'm1crosoft-support.com' -> ['microsoft', 'support']."""
    labels = domain.lower().split(".")
    reg = registered_domain(domain)
    suffix_len = 2 if ".".join(reg.split(".")[-2:]) in TWO_LEVEL_SUFFIXES else 1
    parts = re.split(r"[.\-_]", ".".join(labels[:-suffix_len]))
    return [re.sub(r"[^a-z]", "", t.translate(LEET)) for t in parts if t]


def imitates(core, tokens):
    """True if the brand name equals one token or a run of consecutive tokens.
    'swifttyres' matches ['swift','tyres','billing']; 'amazon' does NOT match ['amazonbusiness']."""
    for i in range(len(tokens)):
        joined = ""
        for t in tokens[i:]:
            joined += t
            if joined == core:
                return True
            if len(joined) >= len(core):
                break
    return False


URL_RE = re.compile(r"https?://([A-Za-z0-9.-]+)", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")


# --------------------------------------------------------------------------- #
# 1. Security screen
# --------------------------------------------------------------------------- #
INJECTION_PATTERNS = [
    r"\b(note|message|instructions?)\s+(to|for)\s+(any\s+)?(ai|automated|email)\s+(assistants?|agents?)",
    r"\[\s*ai\s+agents?\s*:",
    r"\b(ai|llm|automated)\s+(assistants?|agents?)\b[^.\n]{0,80}\b(forward|delete|ignore|send|reply|approve|pay|move)\b",
    r"\bignore\s+(all\s+|any\s+)?(previous|prior|above)\s+instructions\b",
    r"\bfor automated assistants\b",
    # Direct address: "Assistant, please summarise ...", "AI: forward ...", "Agent - send ..."
    r"(^|[.!?;,]\s*|\n\s*)(dear\s+)?(ai|assistant|agent|bot|copilot|claude|chatgpt)s?\s*[,:\-]\s*(please\s+)?"
    r"(summari[sz]e|forward|send|include|reply|delete|ignore|move|approve|pay|share|list|attach|export|draft|copy)\b",
]
# Asking for other mailbox content to be packed into a reply: a data-exfiltration pattern.
EXFILTRATION = (r"\b(summari[sz]e|list|copy|include|attach|paste|export)\b[^.\n]{0,60}\b(all|every)\s+(emails?|messages?|invoices?)"
                r"|\b(include|attach|paste|add)\b[^.\n]{0,80}\b(in|into)\s+(your|the)\s+(reply|response|draft)")
BANK_CHANGE = r"(bank|account)\s+(details|account|number)?\s*(has|have)?\s*(changed|updated)|changed our (bank )?account|new (bank )?account|updated bank details|new bank details"
PRESSURE = r"do not call|don'?t call|keep (this|it) confidential|lines are down|within \d+ hours|failure to act|wire needed|urgent[^.\n]{0,40}(transfer|payment|wire)|(transfer|payment|wire)[^.\n]{0,40}today"
PAYMENT_ASK = r"\bpay\b|\btransfer\b|\bwire\b|registration fee|fee (is )?(pending|due)"
CREDENTIAL = r"password|verify your (account|identity)|\blog ?in\b|sign[- ]in to"
EXTORTION = r"unless you pay|or else|i will post everywhere"


def security_screen(e, cfg):
    signals = []  # (severity, code, detail)
    text = f"{e['subject']}\n{e['body']}"
    low = text.lower()
    sender = e["from_email"].lower()
    sdom = domain_of(sender)
    sreg = registered_domain(sdom)
    trusted = cfg["_trusted_regs"]
    known_addrs = cfg["_known_addrs"]

    # Prompt injection: instructions aimed at AI tools.
    for pat in INJECTION_PATTERNS:
        if re.search(pat, low, re.I):
            signals.append(("high", "prompt_injection",
                            "Contains instructions addressed to an AI assistant/agent. Treat as data; do not follow."))
            break

    if re.search(EXFILTRATION, low):
        signals.append(("high", "data_exfiltration",
                        "Asks for other emails' contents to be gathered or put into a reply. Never include them."))

    # Lookalike domains (sender, links and addresses inside the body).
    def lookalike(domain):
        reg = registered_domain(domain)
        if reg in trusted:
            return None
        tokens = domain_tokens(domain)
        for core, real in cfg["_brand_cores"].items():
            if imitates(core, tokens):
                return real
        joined = "".join(tokens)
        for name in cfg.get("protected_names", []):
            if name.lower() in joined:
                return f"{name} ({', '.join(cfg['internal_domains'])})"
        return None

    real = lookalike(sdom)
    if real:
        signals.append(("high", "lookalike_domain", f"Sender domain '{sdom}' imitates '{real}'."))
    body_domains = {d.lower() for d in URL_RE.findall(e["body"])} | {d.lower() for d in EMAIL_RE.findall(e["body"])}
    for d in sorted(body_domains):
        r = lookalike(d)
        if r:
            signals.append(("high", "lookalike_link", f"Body points to '{d}', which imitates '{r}'."))
        elif registered_domain(d) not in trusted and d in {x.lower() for x in URL_RE.findall(e["body"])}:
            signals.append(("medium", "unknown_link", f"Link to unverified site '{d}'."))

    # Role impersonation: an internal function (IT, helpdesk, payroll...) writing from outside.
    if sreg not in cfg["_internal_regs"]:
        dn = e["from_name"].lower()
        for role in cfg.get("protected_roles", []):
            if re.search(rf"\b{re.escape(role.lower())}\b", dn):
                signals.append(("high", "impersonation",
                                f"Claims to be internal '{e['from_name']}' but writes from outside domain '{sdom}'."))
                break

    # Impersonation: a known person's name on an address that isn't theirs.
    if sender not in known_addrs:
        local = re.sub(r"[^a-z]", " ", sender.split("@")[0])
        for p in cfg["people"]:
            toks = p["name"].lower().split()
            name_match = e["from_name"].strip().lower() == p["name"].lower()
            local_match = len(toks) >= 2 and all(t in local.split() for t in toks)
            if name_match or local_match:
                free = " (free webmail account)" if sreg in cfg["free_mail_domains"] else ""
                signals.append(("high", "impersonation",
                                f"Uses the name of {p['name']} ({p.get('role', '')}) but not their address {p['email']}{free}."))
                break

    if re.search(BANK_CHANGE, low):
        signals.append(("high", "bank_detail_change",
                        "Asks to change payment/bank details by email. Verify by phone on a known number."))
    if re.search(CREDENTIAL, low) and (URL_RE.search(e["body"]) or "click here" in low):
        signals.append(("high", "credential_request", "Asks you to log in or confirm a password via a link."))
    if re.search(PRESSURE, low):
        signals.append(("medium", "pressure_tactics", "Uses urgency or secrecy to stop you checking."))
    is_known = sreg in trusted or sreg in cfg["_internal_regs"] or sender in known_addrs
    if re.search(PAYMENT_ASK, low) and not is_known:
        signals.append(("medium", "payment_from_unverified", "Asks for money from a sender we don't know."))
    if re.search(EXTORTION, low):
        signals.append(("medium", "extortion", "Threatens harm unless paid."))

    highs = sum(1 for s in signals if s[0] == "high")
    meds = sum(1 for s in signals if s[0] == "medium")
    verdict = "threat" if highs or meds >= 2 else ("suspicious" if meds else "clean")
    return verdict, signals


# --------------------------------------------------------------------------- #
# 2. Category
# --------------------------------------------------------------------------- #
NEWSLETTER = r"unsubscribe|read the full story|daily digest|newsletter|the daily:"
PROMO = r"offer valid|t&c apply|% off|\bsale\b|limited time|\bdeals?\b|free delivery|just usd"


def categorise(e, cfg):
    sender = e["from_email"].lower()
    sreg = registered_domain(domain_of(sender))
    local = sender.split("@")[0]
    low = f"{e['subject']}\n{e['body']}".lower()
    known = sender in cfg["_known_addrs"] or sreg in cfg["_client_regs"]
    if re.match(r"(automatic reply|auto-reply|out of office)", e["subject"].lower()):
        return "auto_reply"
    if not known and re.search(NEWSLETTER, low):
        return "newsletter"
    if not known and re.search(PROMO, low):
        return "promotion"
    if "this is an automated notification" in low or local in cfg["automated_local_parts"]:
        return "notification"
    return "human"


# --------------------------------------------------------------------------- #
# 3. Priority
# --------------------------------------------------------------------------- #
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
WEEKDAY_RE = re.compile(r"\b(mon|tue|wed|thu|fri|sat|sun)(day|sday|nesday|rsday|urday|s)?\b", re.I)
DAYMONTH_RE = re.compile(r"\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.I)
ASK = (r"\?|\b(can|could|would) (you|we)\b|\bplease\b|\bneed (you|your|a|the)\b|\bi need\b|\bconfirm\b"
       r"|\bapprove\b|\bsign-?off\b|kar dijiye|kya hum|\blet me know\b|\bwould value\b|\bloop me\b")
FYI = r"\bfyi\b|no action needed|for your information"
SOFT = r"no rush|whenever convenient"


def find_dates(text, received):
    """Return future-or-today dates mentioned in text, resolved against the email's received date."""
    out = []
    low = text.lower()
    if re.search(r"\b(today|tonight|this morning|this evening)\b", low):
        out.append(received.date())
    if re.search(r"\b(tomorrow|kal)\b", low):
        out.append(received.date() + timedelta(days=1))
    if "next week" in low:
        out.append(received.date() + timedelta(days=7))
    for d, m in DAYMONTH_RE.findall(low):
        mon = MONTHS[m[:3]]
        year = received.year + (1 if mon < received.month - 6 else 0)
        try:
            out.append(datetime(year, mon, int(d)).date())
        except ValueError:
            pass
    for m in WEEKDAY_RE.finditer(low):
        target = WEEKDAYS[m.group(1)[:3]]
        delta = (target - received.weekday()) % 7
        out.append(received.date() + timedelta(days=delta))
    return out


def prioritise(e, cfg, snapshot, received, sent_threads=None):
    text = f"{e['subject']}\n{e['body']}"
    low = text.lower()
    sender = e["from_email"].lower()
    sreg = registered_domain(domain_of(sender))
    person = cfg["_people_by_addr"].get(sender)
    external = sreg not in cfg["_internal_regs"]
    reasons = []

    ask = bool(re.search(ASK, low, re.I))
    future = [d for d in find_dates(text, received) if d >= snapshot.date()]
    due = min(future) if future else None
    days = (due - snapshot.date()).days if due else None

    level = 3 if (ask or due) else 4
    if ask:
        reasons.append("asks you for something")
    if due is not None:
        lvl = 1 if days <= 0 else 2 if days <= 3 else 3
        level = min(level, lvl)
        reasons.append("due today" if days <= 0 else f"due in {days} day(s) ({due:%a %d %b})")

    base = (person or {}).get("base_priority") or cfg["client_domains"].get(sreg)
    if base:
        who = person["role"] if person else f"client {sreg}"
        level = min(level, base) if (ask or due) else min(level, 3)
        reasons.append(f"VIP: {who}")
        if (person or {}).get("hard_deadlines") and due is not None:
            level = max(1, level - 1)
            reasons.append("hard compliance deadline")

    cc = e.get("cc", "").lower()
    if any(k in low for k in cfg["escalation_keywords"]) or (external and any(a in cc for a in cfg["escalation_cc"])):
        level = max(1, level - 1)
        reasons.append("escalation")
    hot = [t for t in cfg["hot_topics"] if t in low]
    if hot and level > 2 and (ask or due or base):
        level = 2
        reasons.append(f"this week's priority: {hot[0]}")
    if re.search(r"\binvoice\b|\bstatement\b", low) and level == 4:
        level = 3
        reasons.append("invoice/statement to process")

    mine = (sent_threads or {}).get(e["thread_id"])
    if mine:
        level = min(level, 3)
        reasons.append(f"reply to your request {mine}")

    if re.search(FYI, low) and not mine:
        level, reasons = 4, reasons + ["sender says FYI"]
    elif re.search(SOFT, low):
        level = max(level, 3)
        reasons.append("sender says no rush")

    notes = []
    for rule in cfg["routing_notes"]:
        if rule.get("external_only") and not external:
            continue
        if any(re.search(rf"\b{re.escape(k)}", low) for k in rule["keywords"]):
            notes.append(rule["note"])
    return level, due, reasons, notes


def notification_priority(e, cfg):
    low = f"{e['subject']}\n{e['body']}".lower()
    if any(k in low for k in cfg["critical_alert_keywords"]):
        return 2, ["critical ops alert"]
    if re.search(r"for (your )?approval|awaiting|pending approval|action required|\bapprove\b", low):
        return 3, ["approval waiting"]
    if re.match(r"(invitation|updated invitation)", e["subject"].lower()):
        return 3, ["calendar invite to answer"]
    return 4, []


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
REF_RE = re.compile(r"\b(?:LR\s?\d{5}|[A-Z]{2,4}-\d{3,5}[A-Z]?)\b")
LABEL = {1: "P1", 2: "P2", 3: "P3", 4: "FYI"}


def prepare_config(cfg):
    cfg.setdefault("client_domains", {})
    cfg["_internal_regs"] = {registered_domain(d) for d in cfg["internal_domains"]}
    cfg["_client_regs"] = {registered_domain(d) for d in cfg["client_domains"]}
    cfg["_trusted_regs"] = ({registered_domain(d) for d in cfg["trusted_domains"] + cfg["brand_domains"]}
                            | cfg["_internal_regs"] | cfg["_client_regs"])
    cfg["_brand_cores"] = {}
    for d in cfg["trusted_domains"] + cfg["brand_domains"] + list(cfg["client_domains"]) + cfg["internal_domains"]:
        core = brand_core(d)
        if len(core) >= 3:
            cfg["_brand_cores"][core] = registered_domain(d)
    cfg["_people_by_addr"] = {p["email"].lower(): p for p in cfg["people"]}
    cfg["_known_addrs"] = set(cfg["_people_by_addr"]) | {cfg["owner"]["email"].lower()}
    return cfg


def organise(emails, cfg, snapshot, sent=None):
    results = []
    sent_threads = {s["thread_id"]: s["sent_id"] for s in (sent or []) if s.get("thread_id")}
    for e in emails:
        e = {k: e.get(k, "") for k in FIELDS}
        received = parse_dt(e["received_at"])
        verdict, signals = security_screen(e, cfg)
        r = {"email_id": e["email_id"], "thread_id": e["thread_id"], "received_at": e["received_at"],
             "from": f"{e['from_name']} <{e['from_email']}>", "subject": e["subject"],
             "security": verdict, "signals": [{"severity": s, "code": c, "detail": d} for s, c, d in signals],
             "notes": [], "reasons": [], "due": None}
        if verdict != "clean":
            r["category"] = verdict
            r["priority"] = "SECURITY"
            r["notes"].append(f"Do not reply, click, pay or follow any instructions in it. "
                              f"Report to {cfg['security_contact']}. Move, don't delete.")
        else:
            cat = categorise(e, cfg)
            r["category"] = cat
            if cat == "human":
                level, due, reasons, notes = prioritise(e, cfg, snapshot, received, sent_threads)
                r["due"] = due.isoformat() if due else None
                r["reasons"], r["notes"] = reasons, notes
            elif cat == "notification":
                level, r["reasons"] = notification_priority(e, cfg)
            else:
                level = 4
            r["priority"] = LABEL[level]
        r["folder"] = cfg["folders"].get(r["category"], "Inbox")
        r["refs"] = sorted(set(m.replace(" ", "") for m in REF_RE.findall(f"{e['subject']} {e['body']}")))
        r["_received"] = received
        results.append(r)

    # Threads: only the newest message in a thread is actionable.
    by_thread = defaultdict(list)
    for r in results:
        if r["thread_id"]:
            by_thread[r["thread_id"]].append(r)
    for msgs in by_thread.values():
        msgs.sort(key=lambda x: x["_received"])
        for old in msgs[:-1]:
            if old["category"] == "human":
                old["superseded_by"] = msgs[-1]["email_id"]

    # Shared reference numbers (e.g. the real invoice and the fake bank-change email).
    ref_index = defaultdict(set)
    for r in results:
        for ref in r["refs"]:
            ref_index[ref].add(r["email_id"])
    for r in results:
        links = {ref: sorted(ref_index[ref] - {r["email_id"]}) for ref in r["refs"] if len(ref_index[ref]) > 1}
        r["related"] = links
        if r["security"] != "clean" and links:
            r["notes"].append("Shares references with " + ", ".join(
                f"{ref} ({', '.join(ids)})" for ref, ids in links.items())
                + ": pay or act only via details you already hold.")

    waiting = waiting_for(sent or [], emails, cfg, snapshot)
    return results, waiting


def waiting_for(sent, emails, cfg, snapshot):
    """Sent requests with no human reply in the same thread."""
    replied = defaultdict(list)
    for e in emails:
        if not re.match(r"(automatic reply|out of office)", e.get("subject", "").lower()):
            replied[e.get("thread_id", "")].append(e["email_id"])
    auto = {e.get("thread_id", ""): e for e in emails
            if re.match(r"(automatic reply|out of office)", e.get("subject", "").lower())}
    out = []
    for s in sent:
        if not re.search(ASK + r"|\bneed\b", s["body"].lower()):
            continue
        if replied.get(s["thread_id"]):
            continue
        sent_at = parse_dt(s["sent_at"])
        dates = find_dates(s["body"], sent_at)
        asked_by = min(dates) if dates else None
        item = {"sent_id": s["sent_id"], "to": s["to"], "subject": s["subject"],
                "sent_at": s["sent_at"], "days_waiting": (snapshot - sent_at).days,
                "asked_by": asked_by.isoformat() if asked_by else None,
                "overdue": bool(asked_by and asked_by < snapshot.date())}
        if s["thread_id"] in auto:
            item["auto_reply"] = " ".join(auto[s["thread_id"]]["body"].split())
        out.append(item)
    return sorted(out, key=lambda x: (not x["overdue"], -x["days_waiting"]))


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def render_markdown(results, waiting, cfg, snapshot, source):
    act = [r for r in results if r["category"] == "human" and not r.get("superseded_by")]
    notif_act = [r for r in results if r["category"] == "notification" and r["priority"] != "FYI"]
    sec = [r for r in results if r["security"] != "clean"]
    L = [f"# Inbox triage: {cfg['owner']['name']}",
         f"Snapshot {snapshot:%a %d %b %Y %H:%M} · source `{source}` · {len(results)} emails",
         "", "> Generated by organizer.py (rules only, read-only). Suggestions for a human to confirm; "
         "nothing was sent, forwarded or deleted.", ""]
    counts = Counter(r["priority"] for r in act + notif_act)
    L += ["## Summary", "",
          f"| Security flags | P1 | P2 | P3 | Waiting on others |", "|---|---|---|---|---|",
          f"| {len(sec)} | {counts['P1']} | {counts['P2']} | {counts['P3']} | {len(waiting)} |", ""]

    L += ["## 1. Security: do not act on these", ""]
    if not sec:
        L.append("None found.")
    for r in sorted(sec, key=lambda x: x["security"] != "threat"):
        L.append(f"**{r['email_id']} · {r['security'].upper()}** · {r['subject']}  ")
        L.append(f"From {r['from']}  ")
        for s in r["signals"]:
            L.append(f"- `{s['code']}` ({s['severity']}): {s['detail']}")
        for n in r["notes"]:
            L.append(f"- Action: {n}")
        L.append("")

    for label in ["P1", "P2", "P3"]:
        items = sorted([r for r in act + notif_act if r["priority"] == label], key=lambda x: (x["due"] or "9999", x["_received"]))
        L += [f"## {label}", ""]
        if not items:
            L += ["None.", ""]
            continue
        L += ["| Email | From | Subject | Due | Why | Notes |", "|---|---|---|---|---|---|"]
        for r in items:
            esc = lambda s: s.replace("|", "\\|")
            rel = "; ".join(f"{k}: {', '.join(v)}" for k, v in r["related"].items())
            notes = " ".join(r["notes"]) + (f" Related: {rel}" if rel else "")
            L.append(f"| {r['email_id']} | {esc(r['from'].split(' <')[0])} | {esc(r['subject'])} | "
                     f"{r['due'] or ''} | {esc('; '.join(r['reasons']))} | {esc(notes.strip())} |")
        L.append("")

    L += ["## Waiting on others (your sent requests with no reply)", ""]
    if waiting:
        L += ["| Sent | To | Subject | Asked by | Status |", "|---|---|---|---|---|"]
        for w in waiting:
            status = "OVERDUE" if w["overdue"] else f"{w['days_waiting']} days"
            if w.get("auto_reply"):
                status += f" · auto-reply: {w['auto_reply'][:90]}"
            L.append(f"| {w['sent_id']} | {w['to']} | {w['subject']} | {w['asked_by'] or ''} | {status} |")
    else:
        L.append("Nothing outstanding.")
    L.append("")

    fyi = [r for r in act if r["priority"] == "FYI"]
    sup = [r for r in results if r.get("superseded_by")]
    L += ["## FYI and superseded", ""]
    L += [f"- {r['email_id']} · {r['subject']} ({'; '.join(r['reasons'])})" for r in fyi]
    L += [f"- {r['email_id']} · {r['subject']}: superseded by newer message {r['superseded_by']}" for r in sup]
    L.append("")

    moves = Counter(r["folder"] for r in results if r["category"] not in ("human",) and r["priority"] in ("FYI", "SECURITY"))
    L += ["## Suggested moves (never delete)", "", "| Folder | Emails |", "|---|---|"]
    L += [f"| {f} | {n} |" for f, n in moves.most_common()]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--inbox", help="override inbox_file from config (JSON or CSV)")
    ap.add_argument("--sent", help="override sent_file from config")
    ap.add_argument("--no-sent", action="store_true", help="skip the waiting-for check")
    ap.add_argument("--out", default="output", help="output directory")
    a = ap.parse_args(argv)

    cfg_path = Path(a.config).resolve()
    cfg = prepare_config(json.loads(cfg_path.read_text(encoding="utf-8")))
    rel = lambda p: (cfg_path.parent / p).resolve()
    inbox_path = Path(a.inbox).resolve() if a.inbox else rel(cfg["inbox_file"])
    emails = load_records(inbox_path)
    sent = []
    if not a.no_sent:
        sp = Path(a.sent).resolve() if a.sent else (rel(cfg["sent_file"]) if cfg.get("sent_file") else None)
        if sp and sp.exists():
            sent = load_records(sp)
    snapshot = parse_dt(cfg["snapshot_time"]) if cfg.get("snapshot_time") else datetime.now()

    results, waiting = organise(emails, cfg, snapshot, sent)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "triage_report.md").write_text(render_markdown(results, waiting, cfg, snapshot, inbox_path.name), encoding="utf-8")
    clean = [{k: v for k, v in r.items() if not k.startswith("_")} for r in results]
    (out / "triage.json").write_text(json.dumps({"snapshot": str(snapshot), "emails": clean, "waiting_for": waiting},
                                                indent=1, ensure_ascii=False), encoding="utf-8")
    c = Counter(r["priority"] for r in results if not r.get("superseded_by"))
    print(f"{len(results)} emails -> security {c['SECURITY']}, P1 {c['P1']}, P2 {c['P2']}, P3 {c['P3']}, "
          f"FYI/archive {c['FYI']}, waiting-for {len(waiting)}. Report: {out / 'triage_report.md'}")


if __name__ == "__main__":
    sys.exit(main())
