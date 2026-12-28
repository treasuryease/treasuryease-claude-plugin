#!/usr/bin/env python3
"""TreasuryEase: fetch ECB euro reference rates (units of currency per 1 EUR)."""
import argparse, csv, io, sys, time, urllib.request, urllib.error, datetime as dt

BASE = "https://data-api.ecb.europa.eu/service/data/EXR/D.{ccy}.EUR.SP00.A"


def fetch(ccys, start, end):
    url = BASE.format(ccy="+".join(ccys)) + f"?startPeriod={start}&endPeriod={end}&format=csvdata"
    req = urllib.request.Request(url, headers={"Accept": "text/csv", "User-Agent": "TreasuryEase-plugin/0.1"})
    for attempt in range(3):   # the ECB service sometimes times out, so try again before giving up
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                body = r.read().decode("utf-8")
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return url, []
            error, retry = f"HTTP {e.code}", e.code >= 500
        except Exception as e:
            error, retry = str(e), True
        if attempt == 2 or not retry:
            sys.exit(f"ECB request failed: {error} for {url}")
        time.sleep(2)
    rows = []
    for r in csv.DictReader(io.StringIO(body)):
        if r.get("OBS_VALUE"):
            rows.append((r["TIME_PERIOD"], r["CURRENCY"], float(r["OBS_VALUE"])))
    return url, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("currencies", help="Comma separated ISO codes, e.g. USD,GBP,RON")
    ap.add_argument("--date", help="Single date YYYY-MM-DD (looks back 10 days if not published)")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--out", default="ecb_rates.xlsx")
    ap.add_argument("--cross", action="append", default=[], metavar="USD/RON",
                    help="Add a cross rate derived from ECB rates (repeatable)")
    ap.add_argument("--inverse", action="store_true")
    ap.add_argument("--fill", action="store_true", help="Carry last rate to non publication days")
    a = ap.parse_args()
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "lib"))
    from te_output import report_path
    a.out = report_path(a.out)

    ccys = [c.strip().upper() for c in a.currencies.split(",") if c.strip()]
    pairs = [tuple(x.strip().upper().split("/")) for x in a.cross]
    if any(len(p) != 2 or "EUR" in p or p[0] == p[1] for p in pairs):
        sys.exit("--cross needs two different non EUR currencies, for example USD/RON.")
    ccys = list(dict.fromkeys(ccys + [c for p in pairs for c in p]))
    if a.date:
        d = dt.date.fromisoformat(a.date)
        start, end = (d - dt.timedelta(days=10)).isoformat(), d.isoformat()
    else:
        if not (a.start and a.end):
            sys.exit("Give --date or both --start and --end.")
        start, end = a.start, a.end

    # with --fill, look back so days before the first publication in the period can be filled
    query_start = start
    if a.fill and not a.date:
        query_start = (dt.date.fromisoformat(start) - dt.timedelta(days=10)).isoformat()
    url, rows = fetch(ccys, query_start, end)
    if not rows:
        sys.exit(f"No ECB data returned for {ccys} between {start} and {end}. Source: {url}")

    data = {}
    for d, c, v in rows:
        data.setdefault(c, {})[d] = v

    out = []  # date, ccy, rate, published_date, filled
    if a.date:
        for c in ccys:
            obs = data.get(c, {})
            if not obs:
                print(f"Warning: no data for {c}")
                continue
            pub = max(obs)
            out.append((a.date, c, obs[pub], pub, pub != a.date))
    else:
        days = []
        d = dt.date.fromisoformat(start)
        while d <= dt.date.fromisoformat(end):
            days.append(d.isoformat())
            d += dt.timedelta(days=1)
        for c in ccys:
            obs = data.get(c, {})
            if not obs:
                print(f"Warning: no data for {c}")
                continue
            last = max((x for x in obs if x < start), default=None)
            for day in days:
                if day in obs:
                    last = day
                    out.append((day, c, obs[day], day, False))
                elif a.fill and last and day <= dt.date.today().isoformat():
                    out.append((day, c, obs[last], last, True))

    head = ["Date", "Currency", "Units per 1 EUR", "ECB publication date", "Carried forward"]
    if a.inverse:
        head.append("EUR per 1 unit")
    head.append("Source")
    final = []
    for r in out:
        row = list(r)
        if a.inverse:
            row.append(round(1 / r[2], 8))
        row.append("ECB euro foreign exchange reference rates (EXR)")
        final.append(row)

    # cross rates: units of the second currency per 1 unit of the first, only from the same publication date
    at = {(r[0], r[1]): r for r in out}
    cross = []
    for base, quote in pairs:
        for day in sorted({r[0] for r in out}):
            x, y = at.get((day, base)), at.get((day, quote))
            if x and y and x[3] == y[3]:
                cross.append([day, f"{base}/{quote}", round(y[2] / x[2], 6), x[3], x[4],
                              f"Derived from ECB rates: {quote} per EUR / {base} per EUR"])
    cross_head = ["Date", "Pair", "Units of second per 1 of first", "ECB publication date", "Carried forward", "Source"]

    if a.out.lower().endswith(".xlsx"):
        import openpyxl
        from openpyxl.styles import Font
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "ECB rates"
        ws.append(head)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in final:
            ws.append(r)
        if cross:
            cs = wb.create_sheet("Derived cross rates")
            cs.append(cross_head)
            for r in cross:
                cs.append(r)
        info = wb.create_sheet("Source")
        info.append(["Query URL", url])
        info.append(["Retrieved (UTC)", dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M")])
        info.append(["Quotation", "Units of currency per 1 EUR. Reference rates are for information purposes."])
        from te_style import style
        style(wb, facts=("Source",))
        wb.save(a.out)
    else:
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(head)
            w.writerows(final)
            if cross:
                w.writerow([])
                w.writerow(cross_head)
                w.writerows(cross)
    for r in cross[-5:]:
        print(f"{r[1]} {r[0]}: {r[2]} (derived, published {r[3]})")
    print(f"{len(final)} rows written to {a.out}")
    print(f"Source: {url}")


if __name__ == "__main__":
    main()
