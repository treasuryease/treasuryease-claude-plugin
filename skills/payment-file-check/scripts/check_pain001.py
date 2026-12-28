#!/usr/bin/env python3
"""TreasuryEase pain.001 checker. Validates a credit transfer file; never modifies it."""
import argparse, re, sys, datetime as dt
import xml.etree.ElementTree as ET
from collections import defaultdict, Counter
from decimal import Decimal, InvalidOperation

IBAN_LEN = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BR": 29,
    "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "DO": 28, "EE": 20, "EG": 29,
    "ES": 24, "FI": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28,
    "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20,
    "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MD": 24, "ME": 22, "MK": 19,
    "MR": 27, "MT": 31, "MU": 30, "NL": 18, "NO": 15, "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29,
    "RO": 24, "RS": 22, "SA": 24, "SC": 31, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "ST": 25, "SV": 28,
    "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20,
}
BIC_RE = re.compile(r"^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")
THREE_DECIMALS = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}
SEPA_CHARS = re.compile(r"[^A-Za-z0-9/\-?:().,'+ ]")


def ln(tag):
    return tag.rsplit("}", 1)[-1]


def find(el, path):
    """Find by local names, path like 'A/B/C'."""
    cur = [el]
    for p in path.split("/"):
        nxt = []
        for c in cur:
            nxt += [x for x in c if ln(x.tag) == p]
        cur = nxt
        if not cur:
            return None
    return cur[0]


def txt(el, path):
    x = find(el, path)
    return x.text.strip() if x is not None and x.text else None


def is_sepa(el):
    """True if any service level code under this block or transaction is SEPA."""
    tp = find(el, "PmtTpInf")
    return tp is not None and any(ln(s.tag) == "SvcLvl" and txt(s, "Cd") == "SEPA" for s in tp)


def iban_ok(iban):
    s = re.sub(r"\s", "", iban or "").upper()
    if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{8,30}", s):
        return False, "invalid format"
    exp = IBAN_LEN.get(s[:2])
    if exp and len(s) != exp:
        return False, f"length {len(s)}, expected {exp} for {s[:2]}"
    num = "".join(str(int(ch, 36)) for ch in s[4:] + s[:4])
    if int(num) % 97 != 1:
        return False, "check digits fail (mod 97)"
    return True, "" if exp else "country not in length table"


def mask(iban):
    s = re.sub(r"\s", "", iban or "")
    return s[:4] + "..." + s[-4:] if len(s) > 8 else s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--out", default="pain001_check.xlsx")
    ap.add_argument("--today")
    a = ap.parse_args()
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
    from te_output import report_path
    a.out = report_path(a.out)
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()

    issues = []

    def add(level, rule, where, detail):
        issues.append([level, rule, where, detail])

    try:
        root = ET.parse(a.file).getroot()
    except ET.ParseError as e:
        print(f"ERROR: file is not well formed XML: {e}")
        sys.exit(1)

    ns = root.tag[1:].split("}")[0] if root.tag.startswith("{") else ""
    if "pain.001" not in ns:
        add("Error", "Namespace", "Document", f"Not a pain.001 namespace: {ns or 'none'}")
    cti = next((c for c in root if ln(c.tag).startswith("CstmrCdtTrfInitn")), None)
    if cti is None:
        print("ERROR: CstmrCdtTrfInitn not found")
        sys.exit(1)

    gh = find(cti, "GrpHdr")
    msgid = txt(gh, "MsgId") if gh is not None else None
    if not msgid:
        add("Error", "MsgId", "GrpHdr", "Missing")
    elif len(msgid) > 35:
        add("Error", "MsgId", "GrpHdr", "Longer than 35 characters")

    all_tx, totals, pmtids, e2e = [], defaultdict(Decimal), Counter(), Counter()
    dup_keys = Counter()
    debtors = set()
    for pi_no, pmt in enumerate([x for x in cti if ln(x.tag) == "PmtInf"], start=1):
        pid = txt(pmt, "PmtInfId") or f"#{pi_no}"
        pmtids[pid] += 1
        where = f"PmtInf {pid}"
        dt_s = txt(pmt, "ReqdExctnDt/Dt") or txt(pmt, "ReqdExctnDt")
        if dt_s:
            try:
                d = dt.date.fromisoformat(dt_s[:10])
                if d < today:
                    add("Error", "Execution date in past", where, dt_s)
                elif d.weekday() >= 5:
                    add("Warning", "Execution date on weekend", where, dt_s)
            except ValueError:
                add("Error", "Execution date format", where, dt_s)
        else:
            add("Error", "Execution date missing", where, "")
        pmt_sepa = is_sepa(pmt)
        dbtr_iban = txt(pmt, "DbtrAcct/Id/IBAN")
        if dbtr_iban:
            debtors.add(mask(dbtr_iban))
            ok, msg = iban_ok(dbtr_iban)
            if not ok:
                add("Error", "Debtor IBAN", where, f"{mask(dbtr_iban)}: {msg}")
        for bic_path in ("DbtrAgt/FinInstnId/BIC", "DbtrAgt/FinInstnId/BICFI"):
            b = txt(pmt, bic_path)
            if b and not BIC_RE.match(b):
                add("Error", "Debtor BIC", where, b)

        txs = [x for x in pmt if ln(x.tag) == "CdtTrfTxInf"]
        pm_sum = Decimal(0)
        for t_no, tx in enumerate(txs, start=1):
            e = txt(tx, "PmtId/EndToEndId")
            tw = f"{where} tx {t_no}" + (f" ({e})" if e else "")
            if not e:
                add("Warning", "EndToEndId missing", tw, "")
            elif e.upper() != "NOTPROVIDED":
                e2e[e] += 1
            amt_el = find(tx, "Amt/InstdAmt")
            ccy, amt = None, None
            if amt_el is None or not (amt_el.text or "").strip():
                add("Error", "Amount missing", tw, "")
            else:
                ccy = amt_el.get("Ccy")
                try:
                    amt = Decimal(amt_el.text.strip())
                    if amt <= 0:
                        add("Error", "Amount not positive", tw, str(amt))
                    places = -amt.as_tuple().exponent
                    if places > 2:
                        three = ccy in THREE_DECIMALS and places == 3
                        add("Warning" if three else "Error", "Three decimals" if three else "Too many decimals", tw,
                            f"{amt} {ccy}" + (", valid for this currency, check that your bank accepts it" if three else ""))
                    pm_sum += amt
                    totals[ccy] += amt
                except InvalidOperation:
                    add("Error", "Amount not numeric", tw, amt_el.text)
                if (pmt_sepa or is_sepa(tx)) and ccy != "EUR":
                    add("Error", "SEPA in non EUR", tw, ccy or "no currency")
            name = txt(tx, "Cdtr/Nm")
            if not name:
                add("Error", "Creditor name missing", tw, "")
            else:
                if len(name) > 70:
                    add("Error", "Creditor name too long", tw, f"{len(name)} chars")
                if SEPA_CHARS.search(name):
                    add("Warning", "Characters outside SEPA set", tw, "creditor name")
            ciban = txt(tx, "CdtrAcct/Id/IBAN")
            if ciban:
                ok, msg = iban_ok(ciban)
                if not ok:
                    add("Error", "Creditor IBAN", tw, f"{mask(ciban)}: {msg}")
            for bic_path in ("CdtrAgt/FinInstnId/BIC", "CdtrAgt/FinInstnId/BICFI"):
                b = txt(tx, bic_path)
                if b and not BIC_RE.match(b):
                    add("Error", "Creditor BIC", tw, b)
            ustrd = " ".join(x.text or "" for x in tx.iter() if ln(x.tag) == "Ustrd").strip()
            if len(ustrd) > 140:
                add("Warning", "Remittance info over 140 chars", tw, f"{len(ustrd)} chars")
            if ustrd and SEPA_CHARS.search(ustrd):
                add("Warning", "Characters outside SEPA set", tw, "remittance info")
            other = txt(tx, "CdtrAcct/Id/Othr/Id")
            # without an IBAN, compare account number, bank and name, so different beneficiaries stay apart
            agent = txt(tx, "CdtrAgt/FinInstnId/BICFI") or txt(tx, "CdtrAgt/FinInstnId/BIC") or ""
            who = re.sub(r"\s", "", ciban).upper() if ciban else (other or "no account", agent, (name or "").upper())
            dup_keys[(who, amt, ccy, ustrd)] += 1
            all_tx.append(tx)

        n = txt(pmt, "NbOfTxs")
        if n is not None and n != str(len(txs)):
            add("Error", "PmtInf NbOfTxs mismatch", where, f"header {n}, actual {len(txs)}")
        cs = txt(pmt, "CtrlSum")
        if cs is not None:
            try:
                if Decimal(cs) != pm_sum:
                    add("Error", "PmtInf CtrlSum mismatch", where, f"header {cs}, actual {pm_sum}")
            except InvalidOperation:
                add("Error", "PmtInf CtrlSum not numeric", where, cs)

    if gh is not None:
        n = txt(gh, "NbOfTxs")
        if n != str(len(all_tx)):
            add("Error", "GrpHdr NbOfTxs mismatch", "GrpHdr", f"header {n}, actual {len(all_tx)}")
        cs = txt(gh, "CtrlSum")
        if cs is not None:
            total = sum(totals.values(), Decimal(0))
            try:
                if Decimal(cs) != total:
                    add("Error", "GrpHdr CtrlSum mismatch", "GrpHdr", f"header {cs}, actual {total}")
            except InvalidOperation:
                add("Error", "GrpHdr CtrlSum not numeric", "GrpHdr", cs)
    for k, v in pmtids.items():
        if v > 1:
            add("Error", "Duplicate PmtInfId", k, f"{v} times")
    for k, v in e2e.items():
        if v > 1:
            add("Warning", "Duplicate EndToEndId", k, f"{v} times")
    for (ib, amt, ccy, ref), v in dup_keys.items():
        if v > 1:
            add("Warning", "Possible duplicate payment",
                mask(ib) if isinstance(ib, str) else f"{ib[0] if ib[0] == 'no account' else mask(ib[0])} {ib[2]}", f"{v}x {amt} {ccy} ref '{ref[:40]}'")

    errs = sum(1 for i in issues if i[0] == "Error")
    warns = sum(1 for i in issues if i[0] == "Warning")
    summary = [["File", a.file], ["Namespace", ns], ["MsgId", msgid], ["Transactions", len(all_tx)],
               ["Debtor accounts", ", ".join(sorted(debtors))], ["Errors", errs], ["Warnings", warns]]
    summary += [[f"Total {c}", str(v)] for c, v in sorted(totals.items(), key=lambda x: str(x[0]))]
    summary += [["Note", "Generic checks only. Your bank's implementation guidelines take precedence."]]

    issues.sort(key=lambda i: 0 if i[0] == "Error" else 1)
    if a.out.lower().endswith(".xlsx"):
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        wb = openpyxl.Workbook()
        s = wb.active
        s.title = "Summary"
        for r in summary:
            s.append(r)
        w = wb.create_sheet("Issues")
        w.append(["Level", "Rule", "Where", "Detail"])
        for c in w[1]:
            c.font = Font(bold=True)
        for r in issues:
            w.append(r)
            w.cell(w.max_row, 1).fill = PatternFill("solid", fgColor="F8CBAD" if r[0] == "Error" else "FFE699")
        from te_style import style
        style(wb, facts=("Summary",))
        wb.save(a.out)
    else:
        import csv
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            cw = csv.writer(f)
            cw.writerow(["Level", "Rule", "Where", "Detail"])
            cw.writerows(issues)
    for r in summary:
        print(f"{r[0]}: {r[1]}")
    for r in issues:
        print(" | ".join(str(x) for x in r))
    print(f"Written: {a.out}")


if __name__ == "__main__":
    main()
