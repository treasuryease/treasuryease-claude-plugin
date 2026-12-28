#!/usr/bin/env python3
"""TreasuryEase: find bank fees in MT940 and camt.053 account statements.

Reads one or more statements, writes a workbook (or a CSV of fee lines). Never modifies the input.
Fees are positive, refunds of fees are negative. Only lines the bank coded as fees, or that the user
confirmed, enter the totals. Lines that merely look like fees go to the Review sheet.
"""
import argparse, calendar, csv, os, re, sys, unicodedata, datetime as dt
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation

# SWIFT field 61 transaction type: CHG = charges and other expenses, COM = commission
SWIFT_FEE = {"CHG", "COM"}
# German GVC codes that map to CHRG or COMM in the DK table
GVC_FEE = {"801", "802", "806", "807", "808", "809", "810", "811"}
GVC_MIXED = {"805"}      # account closing: can mix interest and fees
GVC_NOT_FEE = {"814"}    # interest
# ISO 20022 bank transaction sub family codes for fees, commissions and charges
ISO_FEE = {"CHRG", "COMM", "COME", "COMI", "COMT", "FEES"}

KEYWORDS = re.compile(
    r"\b(fees?|charges?|commissions?|comision\w*|comisioane\w*|speze|"
    r"taxa (?:administrare|lunara|procesare|swift)|\w*gebuehr\w*|\w*gebuhr\w*|\w*entgelt\w*|"
    r"provision(?:en)?|spesen|frais|commissioni?|commissione|spese|comisiones|prowizj\w*|oplat\w*|\w*kosten|tarifering|jutalek\w*)\b")

FEE_COLS = ["Bank", "Account", "Currency", "BookingDate", "Month", "Amount", "Description",
            "Code", "Basis", "Reference", "File"]


def fold(s):
    s = unicodedata.normalize("NFKD", str(s or "").replace("ł", "l").replace("Ł", "L"))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def group_key(desc):
    """Description without references and numbers, so the same fee groups across months."""
    words = [w for w in re.split(r"[^\w]+", fold(desc)) if w and not any(c.isdigit() for c in w)]
    return " ".join(words)[:60] or "(no description)"


def dec(s):
    s = s.strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return Decimal(s.rstrip(".") or "0")


def mask(acct):
    s = re.sub(r"\s", "", acct or "")
    return s[:4] + "..." + s[-4:] if len(s) > 8 else s


def read_text(path):
    raw = open(path, "rb").read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


# ---------- MT940 ----------

TAG = re.compile(r"^:(\d{2}[A-Z]?|NS):(.*)$")
L61 = re.compile(r"^(\d{6})(\d{4}|\s{4})?(R[CD]|[CD])([A-Z])?(\d[\d.]*(?:,\d*)?)([A-Z][A-Z0-9 ]{3})(.*)$")
BAL = re.compile(r"^([CD])(\d{6})([A-Z]{3})?(\d[\d.]*,\d*)")
GERMAN86 = re.compile(r"^(\d{3})([^\w\s/.,:\-])\d{2}")


def yymmdd(s):
    """German banks may book on 30 February (30/360 convention): use the last day of the month."""
    y, m, d = 2000 + int(s[:2]), int(s[2:4]), int(s[4:])
    if 1 <= d <= 31 and 1 <= m <= 12:
        d = min(d, calendar.monthrange(y, m)[1])
    return dt.date(y, m, d)


def booking_date(value, mmdd):
    """Entry date has no year: take the year that puts it closest to the value date."""
    if not mmdd or not mmdd.strip():
        return value
    best = None
    for y in (value.year - 1, value.year, value.year + 1):
        try:
            d = dt.date(y, int(mmdd[:2]), int(mmdd[2:]))
        except ValueError:
            continue
        if best is None or abs((d - value).days) < abs((best - value).days):
            best = d
    return best or value


def parse_86(lines):
    joined = "".join(lines)
    m = GERMAN86.match(joined)
    if m:
        sep = re.escape(m.group(2))
        parts = re.findall(sep + r"(\d{2})(.*?)(?=" + sep + r"\d{2}|$)", joined)
        text = ""
        for k, v in parts:
            if k == "00" or "20" <= k <= "29" or "60" <= k <= "63":
                # a full subfield (27 characters) continues in the next one, possibly inside a word
                text += v if k != "00" and len(v) >= 27 else v + " "
        return m.group(1), " ".join(text.split()), joined
    return None, " ".join(x.strip() for x in lines).strip(), joined


def parse_mt940(path, warnings):
    fields = []
    for line in read_text(path).splitlines():
        line = line.rstrip()
        if "{4:" in line:
            line = line.split("{4:", 1)[1]
        if not line or line.startswith("-}") or line == "-" or line.startswith("{"):
            continue
        m = TAG.match(line)
        if m:
            fields.append([m.group(1), [m.group(2)]])
        elif fields:
            fields[-1][1].append(line)
    stmts, st, last = [], None, None
    for tag, val in fields:
        first = val[0].strip()
        if tag == "20":
            st = {"bank": "", "account": "", "ccy": "", "id": "", "open": None, "close": None,
                  "from": None, "to": None, "entries": [], "bad": 0, "file": os.path.basename(path)}
            stmts.append(st)
            last = None
        if st is None:
            continue
        if tag == "25":
            left, _, right = first.partition("/")
            st["bank"], st["account"] = (left, right) if right else ("", left)
        elif tag in ("28C", "28"):
            st["id"] = first
        elif tag in ("60F", "60M", "62F", "62M"):
            b = BAL.match(first)
            if b:
                amt = dec(b.group(4)) * (1 if b.group(1) == "C" else -1)
                st["ccy"] = b.group(3) or st["ccy"]
                st["open" if tag[0:2] == "60" else "close"] = amt
                st["from" if tag[0:2] == "60" else "to"] = yymmdd(b.group(2))
            last = None
        elif tag == "61":
            m = L61.match(first)
            if not m:
                st["bad"] += 1
                last = None
                continue
            vd, ed, mark, _, amt, code, rest = m.groups()
            value = yymmdd(vd)
            # D and RC reduce the balance, C and RD increase it
            sign = 1 if mark in ("C", "RD") else -1
            last = {"date": booking_date(value, ed), "amount": dec(amt) * sign, "swift": code[1:],
                    "codes": [code], "gvc": None, "iso": None, "desc": " ".join(val[1:]).strip(),
                    "ref": rest.strip(), "count": 1, "embedded": []}
            st["entries"].append(last)
        elif tag == "NS" and last is not None:
            # national field of some banks: lines start with a two digit code, 01 to 14 are remittance text, 17 the type
            ns = [x[2:].strip() for x in val if re.match(r"(0[1-9]|1[0-4]|17)", x)]
            if ns and not last.get("has86"):
                last["desc"] = " ".join(ns)
        elif tag == "86" and last is not None:
            gvc, text, joined = parse_86(val)
            last["gvc"] = gvc
            if gvc:
                last["codes"].append(gvc)
            last["desc"] = text or last["desc"]
            last["has86"] = True
            for c, a in re.findall(r"/CHG[S2]/([A-Z]{3})\s?(\d[\d.]*(?:,\d*)?)", joined):
                last["embedded"].append((dec(a), c, "not stated"))
            last = None
    return stmts


# ---------- camt.053 ----------

def ln(t):
    return t.rsplit("}", 1)[-1]


def kids(el, path):
    cur = [el] if el is not None else []
    for p in path.split("/"):
        cur = [x for c in cur for x in c if ln(x.tag) == p]
    return cur


def txt(el, *paths):
    for p in paths:
        for x in kids(el, p):
            if (x.text or "").strip():
                return x.text.strip()
    return None


def camt_date(el, name):
    v = txt(el, name + "/Dt", name + "/DtTm")
    return dt.date.fromisoformat(v[:10]) if v else None


def camt_codes(el):
    """Return ISO sub family, SWIFT style type, GVC and printable codes."""
    iso = txt(el, "BkTxCd/Domn/Fmly/SubFmlyCd")
    full = "/".join(x for x in (txt(el, "BkTxCd/Domn/Cd"), txt(el, "BkTxCd/Domn/Fmly/Cd"), iso) if x)
    prop = txt(el, "BkTxCd/Prtry/Cd")
    issuer = (txt(el, "BkTxCd/Prtry/Issr") or "").upper()
    swift = gvc = None
    if prop:
        toks = re.split(r"\W+", prop.upper())
        for t in toks:
            if re.fullmatch(r"[NFS](CHG|COM)", t):
                swift = t[1:]
        if issuer in ("DK", "ZKA"):
            gvc = next((t for t in toks if re.fullmatch(r"\d{3}", t)), None)
    return iso, swift, gvc, [c for c in (full, prop) if c]


def camt_desc(entry, det):
    parts = []
    if det is not None:
        parts += [x.text.strip() for x in kids(det, "RmtInf/Ustrd") if (x.text or "").strip()]
        parts += [t for t in (txt(det, "AddtlTxInf"),) if t]
    parts += [t for t in (txt(entry, "AddtlNtryInf"),) if t]
    return " ".join(dict.fromkeys(parts))


def camt_charges(el):
    out = []
    for ch in kids(el, "Chrgs"):
        recs = kids(ch, "Rcrd") or ([ch] if kids(ch, "Amt") else [])
        for r in recs:
            a = kids(r, "Amt")
            if a and (a[0].text or "").strip():
                sign = -1 if txt(r, "CdtDbtInd") == "CRDT" else 1
                inc = {"true": "yes", "1": "yes", "false": "no", "0": "no"}.get(txt(r, "ChrgInclInd"), "not stated")
                out.append((Decimal(a[0].text.strip()) * sign, a[0].get("Ccy"), inc))
        if not recs:
            a = kids(ch, "TtlChrgsAndTaxAmt")
            if a and (a[0].text or "").strip():
                out.append((Decimal(a[0].text.strip()), a[0].get("Ccy"), "not stated"))
    return out


def parse_camt053(path, warnings):
    root = ET.parse(path).getroot()
    if "camt.053" not in root.tag:
        sys.exit(f"{path}: expected camt.053, found {root.tag}. camt.052 and camt.054 repeat entries that are "
                 "also in the statement, so they are not accepted. For camt.086 use parse_camt086.py.")
    stmts = []
    for s in [x for x in root.iter() if ln(x.tag) == "Stmt"]:
        st = {"bank": txt(s, "Acct/Svcr/FinInstnId/BICFI", "Acct/Svcr/FinInstnId/BIC", "Acct/Svcr/FinInstnId/Nm") or "",
              "account": txt(s, "Acct/Id/IBAN", "Acct/Id/Othr/Id") or "", "ccy": txt(s, "Acct/Ccy") or "",
              "id": "/".join(x for x in (txt(s, "Id"), txt(s, "ElctrncSeqNb"), txt(s, "StmtPgntn/PgNb")) if x),
              "open": None, "close": None, "from": None, "to": None, "entries": [], "bad": 0,
              "file": os.path.basename(path)}
        for b in kids(s, "Bal"):
            kind = txt(b, "Tp/CdOrPrtry/Cd")
            a = kids(b, "Amt")
            if not a:
                continue
            amt = Decimal(a[0].text.strip()) * (1 if txt(b, "CdtDbtInd") == "CRDT" else -1)
            st["ccy"] = st["ccy"] or a[0].get("Ccy") or ""
            if kind == "OPBD" or (kind == "PRCD" and st["open"] is None):
                st["open"], st["from"] = amt, camt_date(b, "Dt")
            elif kind == "CLBD":
                st["close"], st["to"] = amt, camt_date(b, "Dt")
        for n in kids(s, "Ntry"):
            status = txt(n, "Sts/Cd", "Sts")
            if status and status != "BOOK":
                continue
            a = kids(n, "Amt")
            date = camt_date(n, "BookgDt") or camt_date(n, "ValDt") or st["to"]
            if not a or not (a[0].text or "").strip() or date is None:
                st["bad"] += 1
                continue
            # CdtDbtInd is the real direction of the entry, also when RvslInd is true
            sign = 1 if txt(n, "CdtDbtInd") == "CRDT" else -1
            total = Decimal(a[0].text.strip()) * sign
            ccy = a[0].get("Ccy")
            st["ccy"] = st["ccy"] or ccy or ""
            dets = kids(n, "NtryDtls/TxDtls")
            nb = txt(n, "NtryDtls/Btch/NbOfTxs")
            iso, swift, gvc, codes = camt_codes(n)
            base = {"date": date, "ref": txt(n, "AcctSvcrRef", "NtryRef") or ""}
            embedded = camt_charges(n)
            for d in dets:
                embedded += camt_charges(d)
            # split an entry into its details only when the details add up to the entry
            split = []
            for d in dets:
                x = next(iter(kids(d, "Amt") or kids(d, "AmtDtls/TxAmt/Amt")), None)
                if x is None or x.get("Ccy") != ccy or not (x.text or "").strip():
                    split = []
                    break
                ds = {"CRDT": 1, "DBIT": -1}.get(txt(d, "CdtDbtInd"), sign)
                split.append((d, Decimal(x.text.strip()) * ds))
            if len(split) > 1 and sum(v for _, v in split) == total:
                for i, (d, v) in enumerate(split):
                    di, dsw, dg, dc = camt_codes(d)
                    if not dc:
                        di, dsw, dg, dc = iso, swift, gvc, codes
                    st["entries"].append(dict(base, amount=v, iso=di, swift=dsw, gvc=dg, codes=dc,
                                              desc=camt_desc(n, d), count=1, embedded=embedded if i == 0 else []))
            else:
                if len(dets) == 1 and not codes:
                    iso, swift, gvc, codes = camt_codes(dets[0])
                st["entries"].append(dict(base, amount=total, iso=iso, swift=swift, gvc=gvc, codes=codes,
                                          desc=camt_desc(n, dets[0] if dets else None),
                                          count=int(nb) if nb and nb.isdigit() else max(1, len(dets)),
                                          embedded=embedded))
        stmts.append(st)
    return stmts


# ---------- classification and analysis ----------

def classify(e, confirm, fee_codes, exclude):
    """Return (kind, basis) where kind is fee, review or None."""
    text = fold(e["desc"])
    if any(x in text for x in exclude):
        return None, ""
    if any(x in text for x in confirm):
        return "fee", "Confirmed by user"
    toks = {t for c in e["codes"] for t in [c.upper()] + re.split(r"\W+", c.upper())}
    if toks & fee_codes:
        return "fee", "Confirmed by user"
    if e["gvc"] in GVC_MIXED:
        return "review", "Account closing entry: may mix interest and fees"
    if e["gvc"] in GVC_NOT_FEE:
        return None, ""
    if e["swift"] in SWIFT_FEE or e["gvc"] in GVC_FEE or e["iso"] in ISO_FEE:
        return "fee", "Bank code"
    if KEYWORDS.search(text):
        return "review", "Text only"
    return None, ""


def find_issues(fees, months):
    out = []
    same = defaultdict(list)
    per = defaultdict(lambda: defaultdict(list))
    for f in fees:
        k = (f["Bank"], f["Account"], f["Currency"], group_key(f["Description"]))
        per[k][f["Month"]].append(f["Amount"])
        if f["Amount"] > 0:
            same[k + (f["BookingDate"], f["Amount"])].append(f)
    for k, v in same.items():
        if len(v) > 1:
            out.append(["Same fee repeated on one day", *k[:4], k[4][:7], "1 line", f"{len(v)} lines of {k[5]}",
                        k[5] * (len(v) - 1), "Is each line a separate service, or was the fee booked twice?"])
    for k, by_m in per.items():
        ms = months[k[:3]]
        seq = [m for m in ms if m in by_m]
        for a, b in zip(seq, seq[1:]):
            x, y = set(by_m[a]), set(by_m[b])
            if len(x) == 1 and len(y) == 1 and x != y:
                p, q = x.pop(), y.pop()
                out.append(["Fee amount changed", *k[:4], b, f"{p} ({a})", q, q - p,
                            "Did the price change, or does the fee depend on volume?"])
        if len(ms) > 1 and seq and seq[0] != ms[0] and any(x > 0 for m in seq for x in by_m[m]):  # refunds are not new fees
            out.append(["Fee not seen in earlier months", *k[:4], seq[0], "none", sum(by_m[seq[0]]),
                        sum(by_m[seq[0]]), "What is this fee, and since when is it agreed?"])
    tot = defaultdict(Decimal)
    for f in fees:
        tot[(f["Bank"], f["Account"], f["Currency"], f["Month"])] += f["Amount"]
    for acct, ms in months.items():
        for a, b in zip(ms, ms[1:]):
            p, q = tot[acct + (a,)], tot[acct + (b,)]
            if p > 0 and abs(q - p) / p > Decimal("0.2"):
                out.append(["Monthly total moved more than 20%", *acct, "all fees", b, f"{p} ({a})", q, q - p,
                            "What drives the change? Check first that both months are complete."])
    return out


def main():
    ap = argparse.ArgumentParser(description="Find bank fees in MT940 and camt.053 statements.")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default="statement_fees.xlsx", help=".xlsx for the full review, .csv for fee lines only")
    ap.add_argument("--confirm", action="append", default=[], metavar="TEXT",
                    help="Count lines containing this text as fees (repeatable)")
    ap.add_argument("--exclude", action="append", default=[], metavar="TEXT",
                    help="Never treat lines containing this text as fees (repeatable)")
    ap.add_argument("--fee-code", action="append", default=[], metavar="CODE",
                    help="Bank specific transaction code that means a fee (repeatable)")
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
    from te_output import report_path
    a.out = report_path(a.out)
    if os.path.abspath(a.out) in {os.path.abspath(f) for f in a.files}:
        sys.exit("--out must not be one of the input files.")

    warnings, stmts, seen = [], [], set()
    for path in a.files:
        try:
            head = read_text(path).lstrip()
            got = parse_camt053(path, warnings) if head.startswith("<") else parse_mt940(path, warnings)
        except ET.ParseError as e:
            sys.exit(f"{path}: not well formed XML: {e}")
        except (OSError, ValueError, InvalidOperation) as e:
            sys.exit(f"{path}: could not be read: {e}")
        if not got:
            sys.exit(f"{path}: no MT940 or camt.053 statement found.")
        for st in got:
            key = (st["account"], st["ccy"], st["id"], st["from"], st["to"], st["open"], st["close"],
                   tuple((e["date"], e["amount"], e["ref"]) for e in st["entries"]))
            if key in seen:
                warnings.append(f"{st['file']}: statement {st['id']} for {mask(st['account'])} was already read, skipped.")
                continue
            seen.add(key)
            stmts.append(st)

    confirm = [fold(x) for x in a.confirm if x.strip()]
    exclude = [fold(x) for x in a.exclude if x.strip()]
    codes = {x.strip().upper() for x in a.fee_code if x.strip()}
    fees, review, embedded, coverage = [], [], [], []
    items, months = Counter(), defaultdict(set)
    for st in stmts:
        acct = (st["bank"], st["account"], st["ccy"])
        for e in st["entries"]:
            month = e["date"].isoformat()[:7]
            months[acct].add(month)
            kind, basis = classify(e, confirm, codes, exclude)
            row = dict(zip(FEE_COLS, [*acct, e["date"].isoformat(), month, -e["amount"], e["desc"],
                                      " | ".join(e["codes"]), basis, e["ref"], st["file"]]))
            if kind == "fee":
                fees.append(row)
            elif kind == "review":
                review.append(row)
            elif e["amount"] < 0:
                items[acct + (month,)] += e["count"]
            for amt, ccy, inc in e["embedded"]:
                embedded.append([*acct, e["date"].isoformat(), amt, ccy or st["ccy"], inc, e["desc"], e["ref"], st["file"]])
        if st["open"] is None or st["close"] is None:
            check = "not possible, balance missing"
            warnings.append(f"{st['file']}: statement {st['id']} has no opening or closing balance. If it is an intraday "
                            "report (MT942), use the end of day MT940 instead, or fees may count twice.")
        else:
            diff = st["open"] + sum((e["amount"] for e in st["entries"]), Decimal(0)) - st["close"]
            check = "OK" if diff == 0 else f"DIFFERENCE {diff}"
            if diff:
                warnings.append(f"{st['file']}: statement {st['id']} does not reconcile, difference {diff}.")
        if st["bad"]:
            warnings.append(f"{st['file']}: {st['bad']} entries could not be read.")
        coverage.append([st["file"], *acct, st["id"], str(st["from"] or ""), str(st["to"] or ""),
                         len(st["entries"]), st["bad"], check])
    months = {k: sorted(v) for k, v in months.items()}

    monthly = []
    for acct, ms in months.items():
        for m in ms:
            fl = [f["Amount"] for f in fees if (f["Bank"], f["Account"], f["Currency"], f["Month"]) == acct + (m,)]
            rv = [f["Amount"] for f in review if (f["Bank"], f["Account"], f["Currency"], f["Month"]) == acct + (m,)]
            charged, refunds = sum((x for x in fl if x > 0), Decimal(0)), sum((x for x in fl if x < 0), Decimal(0))
            n = items[acct + (m,)]
            monthly.append([*acct, m, len(fl), charged, refunds, charged + refunds, sum(rv, Decimal(0)), n,
                            round((charged + refunds) / n, 4) if n else None])
    groups = defaultdict(list)
    for f in fees:
        groups[(f["Bank"], f["Account"], f["Currency"], group_key(f["Description"]))].append(f["Amount"])
    by_type = sorted(([*k, len(v), min(v), max(v), sum(v)] for k, v in groups.items()), key=lambda r: (r[2], -r[-1]))
    issues = find_issues(fees, months)

    if a.out.lower().endswith(".xlsx"):
        import openpyxl
        from openpyxl.styles import Font
        wb = openpyxl.Workbook()
        wb.remove(wb.active)

        def sheet(name, head, rows):
            ws = wb.create_sheet(name)
            ws.append(head)
            for c in ws[1]:
                c.font = Font(bold=True)
            for r in rows:
                ws.append([None if v == "" else v for v in r])
                for c in ws[ws.max_row]:
                    if c.data_type == "f":   # statement text starting with = must stay text
                        c.data_type = "s"
            ws.freeze_panes = "A2"
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(50, max(len(str(c.value or "")) for c in col) + 2)

        acc = ["Bank", "Account", "Currency"]
        sheet("Monthly", acc + ["Month", "Fee lines", "Charged", "Refunded", "Net fees", "To review (not in net)",
                                "Other debit items", "Net fees per debit item"], monthly)
        sheet("Findings", ["Check", *acc, "Fee", "Month", "Expected", "Actual", "Difference", "Question for the bank"], issues)
        sheet("By fee type", acc + ["Fee", "Lines", "Lowest", "Highest", "Total"], by_type)
        sheet("Fees", FEE_COLS, [[f[c] for c in FEE_COLS] for f in fees])
        sheet("Review", FEE_COLS, [[f[c] for c in FEE_COLS] for f in review])
        sheet("Charges inside payments", acc + ["BookingDate", "Charge", "Charge currency", "Included in entry amount",
                                                "Description", "Reference", "File"], embedded)
        sheet("Coverage", ["File", *acc, "Statement", "From", "To", "Entries", "Unread entries", "Balance check"], coverage)
        from te_style import style
        style(wb, money=("Amount", "Charged", "Refunded", "Net fees", "To review (not in net)", "Net fees per debit item",
                         "Lowest", "Highest", "Total", "Actual", "Difference", "Charge"))
        wb.save(a.out)
    else:
        with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=FEE_COLS)
            w.writeheader()
            w.writerows(fees)
        for i in issues:   # the CSV holds fee lines only, so show the findings here
            print("Finding: " + " | ".join(str(x) for x in [i[0], i[1], mask(i[2]), *i[3:]]))
        for r in review:
            print(f"Review: {r['BookingDate']} | {r['Amount']} {r['Currency']} | {r['Description']} | {r['Basis']}")

    print(f"Statements: {len(stmts)} | Fee lines: {len(fees)} | To review: {len(review)} | "
          f"Charges inside payments: {len(embedded)} | Findings: {len(issues)}")
    for r in monthly:
        print(f"{r[0]} {mask(r[1])} {r[3]}: net fees {r[7]} {r[2]}, to review {r[8]}, other debit items {r[9]}")
    for w in warnings:
        print("Warning: " + w)
    if review:
        print("Review lines are NOT in the fee totals. Confirm them with --confirm TEXT or --fee-code CODE.")
    if embedded:
        print("Charges inside payments are listed separately and NOT added: the bank may also book them as fee lines.")
    print(f"Written: {a.out}")


if __name__ == "__main__":
    main()
