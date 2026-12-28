"""TreasuryEase look for Excel reports. Formatting only, it never changes a value."""
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

DARK, TEAL = "15181B", "0FCEAB"


def style(wb, facts=(), money=()):
    """facts: sheets that hold label and value pairs. money: column headers shown with two decimals."""
    wb.properties.creator = "TreasuryEase"
    for ws in wb:
        ws.sheet_view.showGridLines = False
        if ws.title in facts:
            ws.sheet_properties.tabColor = TEAL
            for row in ws.iter_rows(max_col=1):
                row[0].font = Font(bold=True)
        else:
            ws.sheet_properties.tabColor = DARK
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor=DARK)
                c.alignment = Alignment(vertical="center", wrap_text=True)
            ws.row_dimensions[1].height = 32
            ws.freeze_panes = "A2"
            if ws.max_row > 1:
                ws.auto_filter.ref = ws.dimensions
            for c in ws[1]:
                if c.value in money:
                    for r in range(2, ws.max_row + 1):
                        ws.cell(r, c.column).number_format = "#,##0.00"
        for i, col in enumerate(ws.iter_cols(), start=1):
            longest = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            ws.column_dimensions[get_column_letter(i)].width = min(60, max(10, longest + 3))
