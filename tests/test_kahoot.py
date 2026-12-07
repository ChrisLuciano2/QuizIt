# Author: Chris Luciano (CST-461, QuizIt). Code assistance: Claude (Anthropic).
"""Kahoot .xlsx import. The workbooks are built here to the two column layouts;
they are stand-ins, not files downloaded from Kahoot."""
import base64
import io
import unittest
import zipfile
from xml.sax.saxutils import escape

from quiz import kahoot, quizzes
from test_manage import World

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def workbook(*sheet_rows):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        tags, rels = "", ""
        for n, rows in enumerate(sheet_rows, 1):
            tags += f'<sheet name="S{n}" sheetId="{n}" r:id="r{n}"/>'
            rels += f'<Relationship Id="r{n}" Target="worksheets/sheet{n}.xml"/>'
            body = ""
            for y, row in enumerate(rows, 1):
                cells = ""
                for x, v in enumerate(row):
                    ref = f"{chr(65 + x)}{y}"
                    if v is None:
                        continue
                    if isinstance(v, str):
                        cells += f'<c r="{ref}" t="inlineStr"><is><t>{escape(v)}</t></is></c>'
                    else:
                        cells += f'<c r="{ref}"><v>{v}</v></c>'
                body += f'<row r="{y}">{cells}</row>'
            z.writestr(f"xl/worksheets/sheet{n}.xml",
                       f'<worksheet xmlns="{MAIN}"><sheetData>{body}</sheetData></worksheet>')
        z.writestr("xl/workbook.xml",
                   f'<workbook xmlns="{MAIN}" xmlns:r="{R}"><sheets>{tags}</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{rels}</Relationships>")
    return out.getvalue()


REPORT_HEAD = ["Question Number", "Question", "Answer 1", "Answer 2", "Answer 3", "Answer 4",
               "Correct Answers", "Time Allotted to Answer (seconds)", "Player", "Answer"]
TEMPLATE_HEAD = [None, "Question - max 120 characters", "Answer 1 - max 75 characters",
                 "Answer 2 - max 75 characters", "Answer 3 - max 75 characters",
                 "Answer 4 - max 75 characters", "Time limit (sec) – 5, 10, 20",
                 "Correct answer(s) - choose at least one"]


def report():
    rows = [REPORT_HEAD]
    for player in ("ann", "bo"):
        rows += [
            ["1 Quiz", "7 x 8?", 54, 56, 49, 64, 56, 20, player, "54"],
            ["2 Quiz", "Sun is a star?", "True", "False", None, None, "True", 240, player, ""],
            ["3 Poll", "Favourite?", "Red", "Blue", None, None, None, 20, player, "Red"],
            ["4 Quiz", "Pick two", "a", "b", "c", "d", "a, b", 20, player, "a"],
        ]
    return workbook([["Kahoot report"]], rows)


class ReadTests(unittest.TestCase):
    def test_report(self):
        quiz, skipped = kahoot.read(report(), "Class report")
        self.assertEqual([(q["text"], q["correct"], q["wrong"], q["seconds"])
                          for q in quiz["questions"]],
                         [("7 x 8?", "56", ["54", "49", "64"], 20),
                          ("Sun is a star?", "True", ["False"], 120)])
        self.assertEqual(len(skipped), 2)

    def test_template_uses_answer_numbers(self):
        data = workbook([["Quiz template"], TEMPLATE_HEAD,
                         [1, "2 + 2?", 3, 4, 5, 2, 30, 2],
                         [2, "Both?", "x", "y", None, None, 20, "1,2"],
                         [3, None, None, None, None, None, None, None]])
        quiz, skipped = kahoot.read(data, "")
        self.assertEqual(quiz["name"], "Quiz template")
        self.assertEqual([(q["correct"], q["wrong"]) for q in quiz["questions"]],
                         [("4", ["3", "5", "2"])])
        self.assertEqual(skipped, ["Question 2: more than one correct answer"])

    def test_unusable_files(self):
        for data in (b"junk", b"\xd0\xcf\x11\xe0old", workbook([["hello"]]),
                     workbook([REPORT_HEAD])):
            with self.assertRaises(quizzes.QuizError):
                kahoot.read(data, "x")


class ImportTests(World):
    def send(self, client, data, name="From Kahoot"):
        return client.call("POST", "/api/quizzes/import-kahoot",
                           {"name": name, "xlsx": data})

    def test_over_http(self):
        data = base64.b64encode(report()).decode()
        st, out = self.send(self.teacher, data)
        self.assertEqual(st, 200, out)
        self.assertEqual((out["quiz"]["name"], out["quiz"]["questions"],
                          out["added"], len(out["skipped"])), ("From Kahoot", 2, 2, 2))
        self.assertEqual(self.send(self.kid1, data)[0], 403)
        self.assertEqual(self.send(self.guest, data)[0], 401)
        for bad in ("", "!!!", 5, base64.b64encode(b"junk").decode()):
            self.assertEqual(self.send(self.teacher, bad)[0], 400, bad)


del World

if __name__ == "__main__":
    unittest.main()
