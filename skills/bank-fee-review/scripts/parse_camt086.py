#!/usr/bin/env python3
"""TreasuryEase: flatten a camt.086 Bank Services Billing statement into a CSV of service lines.

camt.086 implementations vary between banks, so this parser is tolerant: it finds every
service line element (local name 'Svc') and collects the useful leaf values beneath it,
plus statement level context (period, account, currency) from its ancestors.
"""
import argparse, csv, sys
import xml.etree.ElementTree as ET

WANTED = {
    # output column: candidate leaf local names (first match wins), searched under the Svc element
    "ServiceId": ["BkSvcId", "Id", "SvcId"],
    "CommonCode": ["CmonCd", "AFPSvcCd", "Cd"],
    "Description": ["Desc", "BkSvcDesc"],
    "Volume": ["Vol", "Qty", "BllgVol"],
    "UnitPrice": ["UnitPric", "Pric"],
    "Amount": ["OrgnlChrgPric", "ChrgAmt", "TtlChrg", "Amt"],
    "TaxAmount": ["TaxAmt", "TtlTaxAmt"],
    "PaymentMethod": ["PmtMtd"],
}
CONTEXT = {
    "StatementId": ["StmtId"],
    "FromDate": ["FrDt", "FrDtTm"],
    "ToDate": ["ToDt", "ToDtTm"],
    "Account": ["IBAN", "AcctId"],
    "AccountCurrency": ["StmtCcy", "AcctCcy", "Ccy"],
    "Bank": ["BICFI", "BIC", "Nm"],
}


def ln(t):
    return t.rsplit("}", 1)[-1]


def first_leaf(el, names):
    for name in names:
        for x in el.iter():
            if ln(x.tag) == name:
                val = (x.text or "").strip()
                # amount style element with nested Amt
                if not val:
                    for y in x.iter():
                        if (y.text or "").strip() and len(list(y)) == 0:
                            return y.text.strip(), y.get("Ccy")
                    continue
                return val, x.get("Ccy")
    return None, None


def signed(el, names):
    """Amount and currency of the first matching element, negative when its Sgn is false (ISO: false = minus)."""
    val, ccy = first_leaf(el, names)
    box = next((x for n in names for x in el.iter() if ln(x.tag) == n), None)
    if val and box is not None:
        leaf = {ln(y.tag): (y.text or "").strip() for y in box}
        ccy = ccy or leaf.get("Ccy")
        if leaf.get("Sgn", "").lower() in ("false", "0") and not val.startswith("-"):
            val = "-" + val
    return val, ccy


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--out", default="fees.csv")
    a = ap.parse_args()
    try:
        tree = ET.parse(a.file)
    except ET.ParseError as e:
        sys.exit(f"Not well formed XML: {e}")
    root = tree.getroot()
    if "camt.086" not in root.tag:
        print(f"Warning: root namespace is not camt.086: {root.tag}")

    parent = {c: p for p in root.iter() for c in p}
    svcs = [e for e in root.iter() if ln(e.tag) == "Svc"]
    if not svcs:
        sys.exit("No service lines (Svc) found. Check the file or provide a CSV export instead.")

    rows = []
    for s in svcs:
        row = {}
        for col, names in WANTED.items():
            v, ccy = (signed if col in ("UnitPrice", "Amount", "TaxAmount") else first_leaf)(s, names)
            row[col] = v
            if col == "Amount":
                price = next((x for x in s if ln(x.tag) == "Pric"), None)
                row["Currency"] = ccy or next((x.text.strip() for x in (price if price is not None else [])
                                               if ln(x.tag) == "Ccy" and x.text), None)
        # context from nearest ancestor that contains it, excluding other Svc lines
        anc = parent.get(s)
        ctx = {}
        while anc is not None and len(ctx) < len(CONTEXT):
            for col, names in CONTEXT.items():
                if col in ctx:
                    continue
                for name in names:
                    for x in anc:
                        if ln(x.tag) == "Svc":
                            continue
                        hit = [y for y in x.iter() if ln(y.tag) == name and (y.text or "").strip()]
                        if ln(x.tag) == name and (x.text or "").strip():
                            hit = [x] + hit
                        if hit:
                            ctx[col] = hit[0].text.strip()
                            break
                    if col in ctx:
                        break
            anc = parent.get(anc)
        row.update({c: ctx.get(c) for c in CONTEXT})
        if not row.get("Currency"):
            row["Currency"] = row.get("AccountCurrency")
        rows.append(row)

    cols = list(CONTEXT) + list(WANTED) + ["Currency"]
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c) for c in cols})
    filled = {c: sum(1 for r in rows if r.get(c)) for c in cols}
    print(f"Service lines: {len(rows)} written to {a.out}")
    print("Columns filled (count of lines): " + ", ".join(f"{c}={n}" for c, n in filled.items()))
    settled = sum(1 for r in rows if r.get("PaymentMethod") in ("PVCH", "INVS", "WVED", "FREE"))
    if settled:
        print(f"{settled} lines are not due on this statement (PaymentMethod PVCH, INVS, WVED or FREE). Keep them out of the total due.")
    print("Check the mapping: camt.086 layouts vary by bank.")


if __name__ == "__main__":
    main()
