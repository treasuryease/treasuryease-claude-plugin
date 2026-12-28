#!/usr/bin/env python3
"""TreasuryEase bank mandate checker. Reads CSV or XLSX, writes findings XLSX (or CSV)."""
import argparse, csv, io, re, sys, unicodedata, datetime as dt
from collections import defaultdict

COLS = ["entity", "bank", "account", "currency", "signatory", "role", "signingrule",
        "limit", "validfrom", "validto", "status"]
REQUIRED = ["entity", "bank", "account", "signatory", "signingrule", "status"]


ACTIVE = {"", "active", "activ", "activa", "aktiv", "actif", "activo", "attivo", "valid", "current", "live", "open"}
INACTIVE = {"revoked", "revocat", "inactive", "inactiv", "inaktiv", "inactif", "inactivo", "inattivo", "closed",
            "inchis", "cancelled", "canceled", "anulat", "expired", "expirat", "removed", "terminated", "deleted",
            "suspended", "suspendat", "former", "widerrufen"}
SPECIAL = str.maketrans({"ł": "l", "đ": "d", "ø": "o", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i"})


def fold(s):
    """Lower case without diacritics, so Ionuț equals Ionut."""
    s = unicodedata.normalize("NFKD", str(s or "").strip().lower().translate(SPECIAL))
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def norm(s):
    return "".join(ch for ch in fold(s) if ch.isalnum())


def person(s):
    """Name key that ignores word order, so 'Smith, Jane' equals 'Jane Smith'."""
    return tuple(sorted(w for w in re.split(r"[^a-z0-9]+", fold(s)) if w)) or (norm(s),)


def is_active(r):
    """Unknown wording counts as active, so a row is never skipped silently."""
    return norm(r.get("status")) not in INACTIVE


def read_csv(path):
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1250", errors="replace")
        print(f"Note: {path} is not UTF-8. Check accented names, or save it as CSV UTF-8.")
    first = text.split("\n", 1)[0]
    delim = max(",;\t|", key=first.count)
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=delim))


def read_leavers(path):
    if path.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        ws = openpyxl.load_workbook(path, data_only=True).active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
    else:
        rows = read_csv(path)
    return [str(r[0]).strip() for r in rows if r and str(r[0] or "").strip()]


def read_rows(path):
    if path.lower().endswith((".xlsx", ".xlsm")):
        try:
            import openpyxl
        except ImportError:
            sys.exit("Reading Excel needs openpyxl (pip install openpyxl). Or save the list as CSV UTF-8.")
        ws = openpyxl.load_workbook(path, data_only=True).active
        it = ws.iter_rows(values_only=True)
        head = [norm(h) for h in next(it)]
        rows = [dict(zip(head, r)) for r in it if any(v not in (None, "") for v in r)]
    else:
        data = [r for r in read_csv(path) if any(v.strip() for v in r)]
        head = [norm(h) for h in data[0]] if data else []
        rows = [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in data[1:]]
    return rows


def to_date(v):
    if v in (None, ""):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%Y/%m/%d",
                "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y", "%d-%b-%y", "%d.%m.%y", "%d/%m/%y",
                "%Y-%m-%d %H:%M:%S", "%Y%m%d"):
        try:
            return dt.datetime.strptime(str(v).strip(), fmt).date()
        except ValueError:
            pass
    return None


def to_num(v):
    """Read 1,000,000.50 and 1.000.000,50 alike. A lone separator before 3 digits means thousands."""
    if v is None or isinstance(v, (int, float)):
        return v
    s = re.sub(r"[^0-9.,\-]", "", str(v))
    if "," in s and "." in s:
        dec = max(",.", key=s.rfind)
        s = s.replace("," if dec == "." else ".", "").replace(dec, ".")
    elif re.fullmatch(r"-?\d{1,3}([.,]\d{3})+", s):
        s = re.sub(r"[.,]", "", s)
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mandates")
    ap.add_argument("--leavers", help="CSV, TXT or XLSX, one name or email per row (first column)")
    ap.add_argument("--out", default="mandate_findings.xlsx")
    ap.add_argument("--concentration", type=int, default=10)
    ap.add_argument("--today", help="YYYY-MM-DD, defaults to today")
    a = ap.parse_args()
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
    from te_output import report_path
    a.out = report_path(a.out)

    today = to_date(a.today) if a.today else dt.date.today()
    rows = read_rows(a.mandates)
    if not rows:
        sys.exit("No rows found.")
    missing_cols = [c for c in REQUIRED if c not in rows[0]]
    if missing_cols:
        sys.exit("Missing columns: " + ", ".join(missing_cols))

    leaver_names, leaver_emails = {}, {}
    if a.leavers:
        for v in read_leavers(a.leavers):
            if "@" in v:
                leaver_emails[v.lower()] = person(re.sub(r"\d+", "", v.split("@")[0]))
            else:
                leaver_names[person(v)] = v
        single = [v for k, v in leaver_names.items() if len(k) == 1 and norm(v) not in ("name", "nume", "leaver", "email")]
        if single:
            print(f"Note: {len(single)} leaver entries have one word only and match only an identical name. "
                  "Put the full name in the first column.")

    def leaver_match(r):
        """Return (certain, detail) or None."""
        who, mail = person(r.get("signatory")), str(r.get("email") or r.get("signatory") or "").strip().lower()
        if who in leaver_names:
            return True, "Name matches leavers list"
        if mail in leaver_emails:
            return True, "Email matches leavers list"
        for key, v in leaver_names.items():
            small, big = sorted((set(key), set(who)), key=len)
            if len(small) >= 2 and small <= big:
                return False, f"Similar to leaver '{v}', confirm it is the same person"
        for v, key in leaver_emails.items():
            if len(key) >= 2 and set(key) <= set(who):
                return False, f"Name fits leaver email '{v}', confirm it is the same person"
        return None

    findings = []

    def add(sev, check, row_no, r, detail):
        findings.append([sev, check, row_no, r.get("entity"), r.get("bank"), r.get("account"),
                         r.get("signatory"), detail])

    seen = {}
    active_by_acct = defaultdict(list)
    accts_by_person = defaultdict(set)
    for i, r in enumerate(rows, start=2):
        active = is_active(r)
        key = tuple(norm(r.get(c)) for c in COLS)
        if key in seen:
            add("Low", "Duplicate row", i, r, f"Same as row {seen[key]}")
        else:
            seen[key] = i
        for c in REQUIRED:
            if r.get(c) in (None, ""):
                add("Low", "Missing field", i, r, c)
        if not active:
            continue
        if norm(r.get("status")) not in ACTIVE:
            add("Medium", "Unrecognised status", i, r, f"'{r.get('status')}' treated as active, use Active or Revoked")
        acct = (norm(r.get("bank")), norm(r.get("account")))
        active_by_acct[acct].append((i, r))
        accts_by_person[person(r.get("signatory"))].add(acct)
        hit = leaver_match(r)
        if hit:
            add("High" if hit[0] else "Medium", "Leaver still signatory" if hit[0] else "Possible leaver", i, r, hit[1])
        for c in ("validfrom", "validto"):
            if str(r.get(c) or "").strip() and to_date(r.get(c)) is None:
                add("Medium", "Unreadable date", i, r, f"{c} '{r.get(c)}' not checked, use YYYY-MM-DD")
        vt = to_date(r.get("validto"))
        if vt and vt < today:
            add("High", "Expired but active", i, r, f"ValidTo {vt}")
        rule = norm(r.get("signingrule"))
        if "sole" in rule or "single" in rule or "individual" in rule:
            add("High", "Sole signing rule", i, r, str(r.get("signingrule")))
            lim = to_num(r.get("limit"))
            if not lim:
                add("Medium", "No limit on sole rule", i, r, "Limit empty or zero")

    for acct, lst in active_by_acct.items():
        people = {person(r.get("signatory")) for _, r in lst}
        valid = {person(r.get("signatory")) for _, r in lst
                 if not ((to_date(r.get("validto")) or today) < today or (leaver_match(r) or (False,))[0])}
        if not valid:
            i, r = lst[0]
            add("High", "No valid signatory left", i, r, "All active signatories are leavers or have expired mandates")
        elif len(valid) == 1 and len(people) > 1:
            i, r = next((i, r) for i, r in lst if person(r.get("signatory")) in valid)
            add("High", "Only one valid signatory left", i, r, "The other active signatories are leavers or have expired mandates")
        if len(people) == 1:
            i, r = lst[0]
            add("High", "Single active signatory on account", i, r, "No second signer available")

    name_of = {}
    for r in rows:
        name_of.setdefault(person(r.get("signatory")), r.get("signatory"))
    for p, accts in accts_by_person.items():
        if len(accts) > a.concentration:
            findings.append(["Low", "Concentration of authority", "", "", "", f"{len(accts)} accounts",
                             name_of.get(p), f"Above threshold {a.concentration}"])

    order = {"High": 0, "Medium": 1, "Low": 2}
    findings.sort(key=lambda f: (order[f[0]], f[1]))
    head = ["Severity", "Check", "Row", "Entity", "Bank", "Account", "Signatory", "Detail"]

    # matrix
    accts = sorted({(r.get("bank"), r.get("account")) for r in rows if is_active(r)},
                   key=lambda x: (str(x[0]), str(x[1])))
    people = sorted({r.get("signatory") for r in rows if is_active(r)}, key=str)
    cell = {}
    for r in rows:
        if is_active(r):
            cell[(r.get("signatory"), r.get("bank"), r.get("account"))] = r.get("signingrule") or "x"

    if a.out.lower().endswith(".xlsx"):
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Findings"
        ws.append(head)
        fills = {"High": "F8CBAD", "Medium": "FFE699", "Low": "DDEBF7"}
        for f in findings:
            ws.append(f)
            ws.cell(ws.max_row, 1).fill = PatternFill("solid", fgColor=fills[f[0]])
        for c in ws[1]:
            c.font = Font(bold=True)
        m = wb.create_sheet("Matrix")
        m.append(["Signatory"] + [f"{b} | {ac}" for b, ac in accts])
        for p in people:
            m.append([p] + [cell.get((p, b, ac), "") for b, ac in accts])
        for c in m[1]:
            c.font = Font(bold=True)
        from te_style import style
        style(wb)
        wb.save(a.out)
    else:
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(findings)

    counts = defaultdict(int)
    for f in findings:
        counts[f[0]] += 1
    print(f"Rows: {len(rows)} | Findings: High {counts['High']}, Medium {counts['Medium']}, Low {counts['Low']}")
    print(f"Written: {a.out}")


if __name__ == "__main__":
    main()
