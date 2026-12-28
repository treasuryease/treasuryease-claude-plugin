#!/usr/bin/env python3
"""TreasuryEase: anonymise MT940 and camt.053 bank statements on your own computer.

Run this BEFORE you share a statement with any AI tool:

    python3 anonymise_statement.py january.sta february.sta march.xml

It needs only Python 3.8 or later. It makes no network connection and never changes your files.

How it works: it does not search for things to hide. It writes a new file that contains only what is
on a short list of safe items. Anything it does not recognise is hidden.

Kept:    dates, currencies, transaction amounts, transaction codes, common bank fee words.
Changed: accounts, banks, references, unknown words (replaced by codes), balances (start at zero).
Dropped: names, addresses, payment details, everything else.

You get a folder to share, and a PRIVATE key file that links the codes to the real data. Keep the key.
Amounts and dates are real, so a person who knows your company may still recognise it.
"""
import argparse, csv, glob, os, re, sys, unicodedata
import xml.etree.ElementTree as ET
from decimal import Decimal

SWIFT_FEE = {"CHG", "COM"}
GVC_FEE = {"801", "802", "805", "806", "807", "808", "809", "810", "811"}
ISO_FEE = {"CHRG", "COMM", "COME", "COMI", "COMT", "FEES"}

# Words that say what a fee is for. None of them identifies a company or a person.
SAFE = set("""
a and at by for from in of on or per the to with de la din pe si cu pentru der die das fuer fur und von vom zum zur
du des et le les pour di del della e il per y el los las por na za i od do
fee fees charge charges commission commissions cost costs price tariff interest tax vat reversal refund correction
adjustment discount minimum maximum fixed variable total monthly quarterly annual yearly daily month quarter year period
account accounts maintenance administration management service services package subscription statement statements
balance reporting report advice confirmation copy certificate audit letter investigation inquiry tracer amendment
cancellation cancelled return returned rejected recall repair urgent express instant priority standard manual electronic
online paper branch cash deposit withdrawal cheque check card cards credit debit direct transfer transfers payment
payments incoming outgoing domestic foreign international crossborder internal bulk batch file files transaction
transactions item items booking entry entries sepa sct sdd swift target target2 rtgs ach wire mt940 mt942 mt101 mt103
mt202 camt camt052 camt053 camt054 camt086 pain001 pain002 ebics host api sftp bank banking correspondent our sha ben
fx exchange conversion currency margin guarantee guarantees documentary collection collections lc trade loan facility
commitment utilisation overdraft unused limit pooling sweep sweeping token user users licence license setup activation
closing opening custody securities invoice consulting legal
comision comisioane comisionul speze taxa taxe dobanda administrare lunar lunara lunare anual anuala trimestrial
procesare cont contului conturi extras extrase plata plati incasare incasari transfer ordin valutar schimb numerar
depunere retragere pachet abonament serviciu servicii garantie garantii credit angajament neutilizat stornare storno
urgenta intrabancar interbancar tva
gebuehr gebuehren gebuhr gebuhren entgelt entgelte provision provisionen spesen kosten zinsen kontofuehrung kontofuhrung
kontofuehrungsgebuehr kontofuehrungsgebuehren kontofuhrungsgebuhr kontofuhrungsgebuhren kontofuehrungsentgelt
buchungsgebuehr buchungsgebuehren buchungsentgelt buchungsposten ueberweisung uberweisung ueberweisungsgebuehr
auslandsgebuehr abschluss rechnungsabschluss grundpreis grundgebuehr monatlich quartal jahr auslandsueberweisung
lastschrift dauerauftrag kontoauszug porto bankgebuehren bankgebuhren bankspesen kontokosten transactiekosten bankkosten
frais commission commissions tenue compte virement virements prelevement mensuel mensuels trimestriel annuel cotisation
spese commissione commissioni canone bonifico bonifici conto tenuta mensile trimestrale imposta bollo
comisiones comision mantenimiento cuenta transferencia transferencias administracion mensual
prowizja prowizje oplata oplaty prowadzenie rachunku przelew przelewy miesieczna tarifering kontoudtog jutalek dij
""".split())

KEYWORDS = re.compile(
    r"\b(fees?|charges?|commissions?|comision\w*|comisioane\w*|speze|"
    r"taxa (?:administrare|lunara|procesare|swift)|\w*gebuehr\w*|\w*gebuhr\w*|\w*entgelt\w*|"
    r"provision(?:en)?|spesen|frais|commissioni?|commissione|spese|comisiones|prowizj\w*|oplat\w*|\w*kosten|"
    r"tarifering|jutalek\w*)\b")
STEMS = ("comisioane", "comision", "gebuehr", "gebuhr", "entgelt", "prowizj", "oplat", "jutalek", "kosten")

TOKEN = re.compile(r"/CHG[S2]/[A-Z]{3}\s?\d[\d.]*(?:,\d*)?|(?<![\w/.-])(?:0?[1-9]|1[0-2])[/.-]20\d\d(?![\w/.-])|\w+")
TAG = re.compile(r"^:(\d{2}[A-Z]?|NS):(.*)$")
L61 = re.compile(r"^(\d{6})(\d{4}|\s{4})?(R[CD]|[CD])([A-Z])?(\d[\d.]*(?:,\d*)?)([A-Z][A-Z0-9 ]{3})(.*)$")
BAL = re.compile(r"^([CD])(\d{6})([A-Z]{3})?(\d[\d.]*,\d*)")
GERMAN86 = re.compile(r"^(\d{3})([^\w\s/.,:\-])\d{2}")
OTHER = "OTHER TRANSACTION"


def fold(s):
    s = unicodedata.normalize("NFKD", str(s or "").replace("ł", "l").replace("Ł", "L").replace("ß", "ss"))
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def letters(n):
    """1 -> AA, 2 -> AB ... Codes have no digits, so the fee review can still group equal fees."""
    s = ""
    while n or len(s) < 2:
        n, r = divmod(n, 26)
        s = chr(65 + r) + s
    return s


class Masker:
    def __init__(self, keep):
        self.kept = {w for k in keep for w in re.findall(r"\w+", fold(k))}
        self.safe = SAFE | self.kept
        self.codes, self.rows, self.base = {}, [], {}

    def code(self, kind, real, pattern):
        real = (real or "").strip()
        if not real:
            return ""
        k = (kind, re.sub(r"\s", "", fold(real)))
        if k not in self.codes:
            n = sum(1 for x in self.codes if x[0] == kind)
            self.codes[k] = pattern(n)
            self.rows.append([kind, self.codes[k], real])
        return self.codes[k]

    def account(self, real):
        return self.code("Account", real, lambda n: f"ACCOUNT{n + 1:02d}") or "ACCOUNT00"

    def bank(self, real):
        return self.code("Bank", real, lambda n: f"BANK{n + 1:02d}")

    def statement(self, signature):
        """The same statement given twice gets the same code, so it can still be recognised as a copy."""
        k = ("Statement", signature)
        if k not in self.codes:
            self.codes[k] = f"S{sum(1 for x in self.codes if x[0] == 'Statement') + 1:03d}"
        return self.codes[k]

    def transaction(self, sid, i, *real):
        ref = f"{sid}T{i:04d}"
        row = ["Transaction", ref, " | ".join(x for x in real if x)]
        if ("T", ref) not in self.codes:
            self.codes[("T", ref)] = ref
            self.rows.append(row)
        return ref

    def balance(self, account, ccy, amount):
        """Shift all balances of an account so that the first one is zero. Differences stay correct."""
        return amount - self.base.setdefault((account, ccy), amount)

    def word(self, w):
        f = fold(w)
        if f in self.safe:
            return f.upper()
        stem = next((s for s in STEMS if s in f), None) if KEYWORDS.search(f) else None
        if any(c.isdigit() for c in f):
            return stem.upper() + "0" if stem and stem != "kosten" else "000"
        hidden = self.code("Word", w, lambda n: "HIDDEN" + letters(n))
        if stem:
            return hidden + stem.upper() if stem == "kosten" else stem.upper() + hidden
        return hidden

    def text(self, s):
        out = []
        for t in TOKEN.findall(s or ""):
            out.append(t if t.startswith("/CHG") or re.fullmatch(r"\d{1,2}[/.-]20\d\d", t) else self.word(t))
        return " ".join(out)

    def looks_like_fee(self, s):
        f = fold(s)
        return bool(KEYWORDS.search(f) or self.kept & set(re.findall(r"\w+", f)))


# ---------- MT940 ----------

def read_86(lines):
    joined = "".join(lines)
    m = GERMAN86.match(joined)
    if not m:
        return None, " ".join(x.strip() for x in lines).strip(), joined
    sep, text = re.escape(m.group(2)), ""
    for k, v in re.findall(sep + r"(\d{2})(.*?)(?=" + sep + r"\d{2}|$)", joined):
        if k == "00" or "20" <= k <= "29" or "60" <= k <= "63":
            text += v if k != "00" and len(v) >= 27 else v + " "
    return m.group(1), " ".join(text.split()), joined


def wrap(text, first, width=65):
    lines, cur = [], first
    for w in text.split(" "):
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    return lines + [cur]


def mt940(text, mk, notes):
    fields = []
    for line in text.splitlines():
        line = line.rstrip()
        if "{4:" in line:
            line = line.split("{4:", 1)[1]
        if not line or line.startswith("-}") or line == "-" or line.startswith("{"):
            continue
        m = TAG.match(line)
        if m:
            fields.append((m.group(1), [m.group(2)]))
        elif fields:
            fields[-1][1].append(line)
    stmts = []
    for tag, val in fields:
        if tag == "20":
            stmts.append([])
        if stmts:
            stmts[-1].append((tag, val))
    out = []
    for st in stmts:
        sid = mk.statement(repr([x for x in st if x[0] != "20"]))
        out.append(f":20:{sid}")
        acct, ccy, n, i = "", "", 0, 0
        while i < len(st):
            tag, val = st[i]
            first = val[0].strip()
            i += 1
            if tag == "25":
                if acct:      # a damaged file can hold a second account line: ignore it
                    continue
                left, _, right = first.partition("/")
                acct = mk.account(right or left)
                out.append(":25:" + (mk.bank(left) + "/" if right and left.strip() else "") + acct)
            elif tag in ("28C", "28"):
                out.append(f":{tag}:" + (first if re.fullmatch(r"\d{1,5}(/\d{1,5})?", first) else "0"))
            elif tag in ("60F", "60M", "62F", "62M"):
                b = BAL.match(first)
                if not b:
                    notes["balances that could not be read"] += 1
                    continue
                ccy = b.group(3) or ccy
                amt = Decimal(b.group(4).replace(".", "").replace(",", ".").rstrip(".")) * (1 if b.group(1) == "C" else -1)
                amt = mk.balance(acct, ccy, amt)
                shown = f"{abs(amt):.{max(2, -amt.as_tuple().exponent)}f}".replace(".", ",")
                out.append(f":{tag}:{'D' if amt < 0 else 'C'}{b.group(2)}{b.group(3) or ''}{shown}")
            elif tag == "61":
                m = L61.match(first)
                if not m:
                    notes["transactions that could not be read"] += 1
                    continue
                vd, ed, mark, funds, amt, code, ref = m.groups()
                desc, gvc, charges, has86 = " ".join(val[1:]).strip(), None, [], False
                while i < len(st) and st[i][0] in ("86", "NS"):
                    t2, v2 = st[i]
                    i += 1
                    if t2 == "NS" and not has86:
                        ns = [x[2:].strip() for x in v2 if re.match(r"(0[1-9]|1[0-4]|17)", x)]
                        desc = " ".join(ns) or desc
                    elif t2 == "86":
                        gvc, d86, joined = read_86(v2)
                        desc, has86 = d86 or desc, True
                        charges = re.findall(r"/CHG[S2]/[A-Z]{3}\s?\d[\d.]*(?:,\d*)?", joined)
                        break
                n += 1
                tx = mk.transaction(sid, n, vd, f"{mark}{amt}", ref.strip(), desc)
                out.append(f":61:{vd}{ed or ''}{mark}{funds or ''}{amt}{code}{tx}")
                if code[1:] in SWIFT_FEE or gvc in GVC_FEE or mk.looks_like_fee(desc):
                    shown = mk.text(desc)
                else:
                    shown = OTHER
                shown = " ".join([shown] + [c for c in charges if c not in shown]).strip()
                if gvc:
                    # lines of a structured field are joined without spaces, so each line keeps its space
                    parts = wrap(shown, "", 26)
                    out.append(f":86:{gvc}?00" + parts[0])
                    out += [f"?{20 + k if k < 10 else 50 + k}" + p for k, p in enumerate(parts[1:14])]
                    if len(parts) > 14:
                        notes["long texts that were shortened"] += 1
                elif shown:
                    body = wrap(shown, "", 61)
                    out.append(":86:" + body[0])
                    out += body[1:]
        out.append("-")
    return "\r\n".join(out) + "\r\n" if stmts else None


# ---------- camt.053 ----------

def ln(t):
    return t.rsplit("}", 1)[-1]


def kids(el, path):
    cur = [el]
    for p in path.split("/"):
        cur = [x for c in cur for x in c if ln(x.tag) == p]
    return cur


def txt(el, *paths):
    for p in paths:
        for x in kids(el, p):
            if (x.text or "").strip():
                return x.text.strip()
    return ""


def allow(value, pattern):
    return value if re.fullmatch(pattern, value or "") else ""


def add(parent, path, value, **attrs):
    if value in ("", None):
        return
    for p in path.split("/")[:-1]:
        found = kids(parent, p)
        parent = found[-1] if found else ET.SubElement(parent, p)
    ET.SubElement(parent, path.split("/")[-1], attrs).text = str(value)


def amount(parent, path, el):
    v, c = allow((el.text or "").strip(), r"-?\d+(\.\d*)?"), allow(el.get("Ccy"), "[A-Z]{3}")
    if v:
        add(parent, path, v, **({"Ccy": c} if c else {}))


def day(el, name):
    return allow(txt(el, name + "/Dt", name + "/DtTm")[:10], r"\d{4}-\d\d-\d\d")


def bank_code(src, dst, mk):
    """Copy the transaction code. Long parts of a bank's own code could hold a reference, so they are hidden."""
    for p in ("Domn/Cd", "Domn/Fmly/Cd", "Domn/Fmly/SubFmlyCd"):
        add(dst, "BkTxCd/" + p, allow(txt(src, "BkTxCd/" + p), "[A-Z]{4}"))
    prop = txt(src, "BkTxCd/Prtry/Cd")
    if prop:
        parts = [t if re.fullmatch(r"[A-Za-z0-9]{1,4}", t) else mk.word(t) for t in re.split(r"\W+", prop) if t]
        add(dst, "BkTxCd/Prtry/Cd", "+".join(parts))
        issuer = txt(src, "BkTxCd/Prtry/Issr").upper()
        add(dst, "BkTxCd/Prtry/Issr", issuer if issuer in ("DK", "ZKA", "SWIFT") else "BANK")


def is_fee_code(el):
    if txt(el, "BkTxCd/Domn/Fmly/SubFmlyCd") in ISO_FEE:
        return True
    toks = re.split(r"\W+", txt(el, "BkTxCd/Prtry/Cd").upper())
    german = txt(el, "BkTxCd/Prtry/Issr").upper() in ("DK", "ZKA")
    return any(re.fullmatch(r"[NFS](CHG|COM)", t) or (german and t in GVC_FEE) for t in toks)


def camt053(data, mk, notes):
    root = ET.fromstring(data)
    ns = re.match(r"\{(urn:iso:std:iso:20022:tech:xsd:camt\.053\.001\.\d\d)\}", root.tag)
    if not ns:
        raise ValueError("this XML file is not a camt.053 statement")
    doc = ET.Element("Document", {"xmlns": ns.group(1)})
    top = ET.SubElement(doc, "BkToCstmrStmt")
    add(top, "GrpHdr/MsgId", "ANONYMISED")
    for s in [x for x in root.iter() if ln(x.tag) == "Stmt"]:
        sid = mk.statement(ET.tostring(s, encoding="unicode"))
        o = ET.SubElement(top, "Stmt")
        add(o, "Id", sid)
        add(o, "StmtPgntn/PgNb", allow(txt(s, "StmtPgntn/PgNb"), r"\d{1,5}"))
        add(o, "ElctrncSeqNb", allow(txt(s, "ElctrncSeqNb"), r"\d{1,6}"))
        acct = mk.account(txt(s, "Acct/Id/IBAN", "Acct/Id/Othr/Id"))
        add(o, "Acct/Id/Othr/Id", acct)
        add(o, "Acct/Ccy", allow(txt(s, "Acct/Ccy"), "[A-Z]{3}"))
        svc = "Acct/Svcr/FinInstnId/"
        add(o, svc + "Nm", mk.bank(txt(s, svc + "BICFI", svc + "BIC", svc + "Nm")))
        for b in kids(s, "Bal"):
            kind, a = txt(b, "Tp/CdOrPrtry/Cd"), kids(b, "Amt")
            if kind not in ("OPBD", "PRCD", "CLBD") or not a or not allow((a[0].text or "").strip(), r"\d+(\.\d*)?"):
                continue
            c = allow(a[0].get("Ccy"), "[A-Z]{3}")
            v = mk.balance(acct, c, Decimal(a[0].text.strip()) * (1 if txt(b, "CdtDbtInd") == "CRDT" else -1))
            x = ET.SubElement(o, "Bal")
            add(x, "Tp/CdOrPrtry/Cd", kind)
            add(x, "Amt", f"{abs(v):f}", Ccy=c)
            add(x, "CdtDbtInd", "DBIT" if v < 0 else "CRDT")
            add(x, "Dt/Dt", day(b, "Dt"))
        n = 0
        for e in kids(s, "Ntry"):
            status = txt(e, "Sts/Cd", "Sts")
            if status and status != "BOOK":
                notes["entries not booked yet"] += 1
                continue
            a = kids(e, "Amt")
            if not a or not allow((a[0].text or "").strip(), r"\d+(\.\d*)?"):
                notes["transactions that could not be read"] += 1
                continue
            dets = kids(e, "NtryDtls/TxDtls")
            texts = [t.text for d in dets for t in kids(d, "RmtInf/Ustrd") + kids(d, "AddtlTxInf")]
            info = txt(e, "AddtlNtryInf")
            texts = list(dict.fromkeys(t.strip() for t in texts + [info] if (t or "").strip()))
            fee = any(is_fee_code(x) for x in [e] + dets) or mk.looks_like_fee(" ".join(texts))
            n += 1
            x = ET.SubElement(o, "Ntry")
            amount(x, "Amt", a[0])
            add(x, "CdtDbtInd", allow(txt(e, "CdtDbtInd"), "CRDT|DBIT"))
            add(x, "RvslInd", allow(txt(e, "RvslInd"), "true|false|0|1"))
            add(x, "Sts/Cd" if kids(e, "Sts/Cd") else "Sts", status)
            add(x, "BookgDt/Dt", day(e, "BookgDt"))
            add(x, "ValDt/Dt", day(e, "ValDt"))
            add(x, "AcctSvcrRef", mk.transaction(sid, n, day(e, "BookgDt"), a[0].text.strip(),
                                                 txt(e, "AcctSvcrRef", "NtryRef"), " / ".join(texts)[:2000]))
            bank_code(e if kids(e, "BkTxCd") or len(dets) != 1 else dets[0], x, mk)
            for src in [e] + dets:
                for ch in kids(src, "Chrgs"):
                    recs = kids(ch, "Rcrd") or ([ch] if kids(ch, "Amt") else [])
                    y = ET.SubElement(x, "Chrgs")
                    for r in recs:
                        z = ET.SubElement(y, "Rcrd")
                        for q in kids(r, "Amt")[:1]:
                            amount(z, "Amt", q)
                        add(z, "CdtDbtInd", allow(txt(r, "CdtDbtInd"), "CRDT|DBIT"))
                        add(z, "ChrgInclInd", allow(txt(r, "ChrgInclInd"), "true|false|0|1"))
                    for q in [] if recs else kids(ch, "TtlChrgsAndTaxAmt")[:1]:
                        amount(y, "TtlChrgsAndTaxAmt", q)
            nb = allow(txt(e, "NtryDtls/Btch/NbOfTxs"), r"\d{1,9}")
            if nb or len(dets) > 1:
                add(x, "NtryDtls/Btch/NbOfTxs", nb or len(dets))
            if not fee:      # the single payments inside a batch are not needed, so they are left out
                add(x, "AddtlNtryInf", OTHER)
                continue
            for d in dets:
                nd = kids(x, "NtryDtls")
                y = ET.SubElement(nd[0] if nd else ET.SubElement(x, "NtryDtls"), "TxDtls")
                for q in (kids(d, "Amt") or kids(d, "AmtDtls/TxAmt/Amt"))[:1]:
                    amount(y, "Amt", q)
                add(y, "CdtDbtInd", allow(txt(d, "CdtDbtInd"), "CRDT|DBIT"))
                bank_code(d, y, mk)
                for t in kids(d, "RmtInf/Ustrd"):
                    add(y, "RmtInf/Ustrd", mk.text(t.text))
                add(y, "AddtlTxInf", mk.text(txt(d, "AddtlTxInf")))
            add(x, "AddtlNtryInf", mk.text(info))
    if not kids(top, "Stmt"):
        return None
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(doc, encoding="unicode") + "\n"


# ---------- files ----------

def decode(raw):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass


def main():
    ap = argparse.ArgumentParser(description="Anonymise MT940 and camt.053 statements on your own computer.")
    ap.add_argument("files", nargs="+", help="Give all months and accounts together, so the codes match.")
    ap.add_argument("--keep", action="append", default=[], metavar="WORDS",
                    help='Extra words to leave readable, for example --keep "ABONAMENT" (repeatable)')
    a = ap.parse_args()
    paths = [p for f in a.files for p in (sorted(glob.glob(f)) if not os.path.exists(f) else [f])]
    if not paths:
        sys.exit("No files found.")
    mk, results = Masker(a.keep), []
    notes = dict.fromkeys(["transactions that could not be read", "balances that could not be read",
                           "entries not booked yet", "long texts that were shortened"], 0)
    for i, p in enumerate(paths, 1):
        # messages never show file content or file names: an AI tool may be reading this window
        try:
            raw = open(p, "rb").read()
            xml = raw.lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"<") or raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            got = camt053(raw.lstrip(), mk, notes) if xml else mt940(decode(raw), mk, notes)
        except (OSError, ET.ParseError, ValueError, ArithmeticError) as e:
            sys.exit(f"File {i} could not be anonymised ({type(e).__name__}). Nothing was written.")
        if not got:
            sys.exit(f"File {i} is not an MT940 or camt.053 statement. Nothing was written.")
        name = f"statement_{i:02d}.{'xml' if xml else 'sta'}"
        results.append((name, got))
        mk.rows.append(["File", name, p])

    k, folder = 1, "anonymised"
    while os.path.exists(folder) or os.path.exists(f"PRIVATE_key_{folder}.csv"):
        k += 1
        folder = f"anonymised_{k}"
    key = f"PRIVATE_key_{folder}.csv"
    os.mkdir(folder)
    for name, got in results:
        with open(os.path.join(folder, name), "x", encoding="utf-8", newline="") as f:
            f.write(got)
    with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Type", "Shown as", "Real value"])
        for r in sorted(mk.rows, key=lambda r: ["File", "Bank", "Account", "Word", "Transaction"].index(r[0])):
            w.writerow([("'" + v) if v[:1] in "=+-@" and v else v for v in r])

    print(f"Anonymised files: {len(results)} | Folder to share: {folder}")
    print(f"Your private key: {key} (never share it)")
    for what, count in notes.items():
        if count:
            print(f"Warning: {count} {what}" + (", left out" if "texts" not in what else ""))
    print("Before you share: open the files and read them. Amounts and dates are real.")
    print(f"If a bank fee is shown as {OTHER} or HIDDEN, find its real text in the key and run again with --keep.")


if __name__ == "__main__":
    main()
