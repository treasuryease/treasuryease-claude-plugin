"""Choose the report format: fall back to CSV when openpyxl is not installed, instead of failing."""
import importlib.util
import os


def report_path(path):
    if path.lower().endswith(".xlsx") and importlib.util.find_spec("openpyxl") is None:
        csv_path = os.path.splitext(path)[0] + ".csv"
        print(f"Note: openpyxl is not installed, so the report is written as {csv_path}. "
              "The full Excel report needs the Python package openpyxl.")
        return csv_path
    return path
