import unittest
from datetime import date
from io import BytesIO

from openpyxl import Workbook
from app.services.data_archive import parse_archive_file


class DataArchiveTests(unittest.TestCase):
    def test_csv_headers_are_unique_and_blank_rows_are_skipped(self) -> None:
        headers, records = parse_archive_file(
            "students.csv",
            b"Name,Name,,Phone\nAsha,Patel,,123\n,,,\n",
        )

        self.assertEqual(headers, ["Name", "Name (2)", "Column 3", "Phone"])
        self.assertEqual(
            records,
            [{"Name": "Asha", "Name (2)": "Patel", "Column 3": "", "Phone": "123"}],
        )

    def test_csv_supports_excel_export_encoding(self) -> None:
        headers, records = parse_archive_file(
            "enquiries.csv",
            "\ufeffName,City\nMeera,Pune\n".encode("utf-8"),
        )

        self.assertEqual(headers, ["Name", "City"])
        self.assertEqual(records[0]["Name"], "Meera")

    def test_unsupported_file_type_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "CSV, XLS, or XLSX"):
            parse_archive_file("students.pdf", b"not a spreadsheet")

    def test_csv_without_data_rows_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "data rows"):
            parse_archive_file("students.csv", b"Name,Phone\n")

    def test_xlsx_values_and_dates_are_read_from_first_sheet(self) -> None:
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.append(["Name", "Start date"])
        worksheet.append(["Asha", date(2024, 1, 2)])
        content = BytesIO()
        workbook.save(content)

        headers, records = parse_archive_file("students.xlsx", content.getvalue())

        self.assertEqual(headers, ["Name", "Start date"])
        self.assertEqual(records[0]["Name"], "Asha")
        self.assertEqual(records[0]["Start date"], "2024-01-02T00:00:00")


if __name__ == "__main__":
    unittest.main()
