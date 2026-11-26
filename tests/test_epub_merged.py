import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from src.builders.epub_builder import EpubBuilder
from src.builders.txt_builder import TxtBuilder
from src.scraper.cleaner import clean_chapter_content, clean_text_paragraph, strip_leading_chapter_titles


class TestCleanerSeparators(unittest.TestCase):
    def test_removes_standalone_and_inline_separators(self):
        samples = [
            "=======",
            "--------",
            "*******",
            "=== === ===",
            "─ ─ ─ ─",
            "──────────",
            "* * * * *",
            "   \u200b\ufeff   ",
        ]
        for s in samples:
            self.assertEqual(clean_text_paragraph(s), "", f"Expected empty for {s!r}")

        self.assertEqual(
            clean_text_paragraph("Hắn bước vào phòng. ======= Sau đó ngồi xuống."),
            "Hắn bước vào phòng. Sau đó ngồi xuống.",
        )
        self.assertEqual(
            clean_text_paragraph("Hắn nói: -------- Không có gì ******* cả."),
            "Hắn nói: Không có gì cả.",
        )
        # Normal punctuation and short hyphens must remain intact
        self.assertEqual(
            clean_text_paragraph("Tên quán: Cay - Tứ Xuyên... rất ngon!"),
            "Tên quán: Cay - Tứ Xuyên... rất ngon!",
        )

    def test_strip_chapter_title_after_separator_cleanup(self):
        raw = ["=======", "Chương 12: Tiêu đề bị lặp", "Nội dung thật sự."]
        cleaned = clean_chapter_content(raw)
        stripped = strip_leading_chapter_titles(cleaned, title="Chương 12: Tiêu đề bị lặp", chapter_index=12)
        self.assertEqual(stripped, ["Nội dung thật sự."])


class TestMergedEpubBuilder(unittest.TestCase):
    def test_single_epub_with_50_chapter_parts_and_no_chapter_titles(self):
        chapters = []
        for idx in range(1, 121):
            chapters.append({
                "index": idx,
                "title": f"Chương {idx}: Tiêu đề chương {idx}",
                "paragraphs": [
                    "=======",
                    f"Chương {idx}: Tiêu đề chương {idx}",
                    f"Đoạn văn thứ nhất của chương {idx}.",
                    "--------",
                    f"Đoạn văn thứ hai của chương {idx}. *******",
                ],
            })

        novel_info = {"title": "Truyện Test", "author": "Tác Giả"}

        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir)
            epub_path = EpubBuilder.build(
                novel_info=novel_info,
                chapters=chapters,
                cover_bytes=None,
                output_dir=out_dir,
                chunk_size=50,
            )

            self.assertTrue(epub_path.exists())
            self.assertEqual(epub_path.name, "Truyện Test (chương 1-120).epub")
            self.assertEqual(len(list(out_dir.glob("*.epub"))), 1)

            with zipfile.ZipFile(epub_path, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("OEBPS/part_0001.xhtml", names)
                self.assertIn("OEBPS/part_0002.xhtml", names)
                self.assertIn("OEBPS/part_0003.xhtml", names)
                self.assertNotIn("OEBPS/part_0004.xhtml", names)
                self.assertFalse(any(n.startswith("OEBPS/chapter_") for n in names))

                part1 = zf.read("OEBPS/part_0001.xhtml").decode("utf-8")
                self.assertIn("<h2>Phần 1 (Chương 1-50)</h2>", part1)
                self.assertIn("Đoạn văn thứ nhất của chương 1.", part1)
                self.assertIn("Đoạn văn thứ hai của chương 50.", part1)
                self.assertNotIn("Tiêu đề chương 1", part1)
                self.assertNotIn("Tiêu đề chương 50", part1)
                self.assertNotIn("=======", part1)
                self.assertNotIn("--------", part1)
                self.assertNotIn("*******", part1)

                # Validate XML of opf, nav, ncx
                opf_root = ET.fromstring(zf.read("OEBPS/content.opf"))
                nav_root = ET.fromstring(zf.read("OEBPS/nav.xhtml"))
                ncx_root = ET.fromstring(zf.read("OEBPS/toc.ncx"))

                nav_text = "".join(nav_root.itertext())
                self.assertIn("Phần 1 (Chương 1-50)", nav_text)
                self.assertIn("Phần 2 (Chương 51-100)", nav_text)
                self.assertIn("Phần 3 (Chương 101-120)", nav_text)
                self.assertNotIn("Tiêu đề chương", nav_text)

                ncx_text = "".join(ncx_root.itertext())
                self.assertIn("Phần 1 (Chương 1-50)", ncx_text)
                self.assertIn("Phần 3 (Chương 101-120)", ncx_text)
                self.assertIsNotNone(opf_root)

    def test_cached_txt_reader_cleans_separators(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ch_file = Path(tmpdir) / "Chương 1.txt"
            ch_file.write_text(
                "Chương 1: Mở đầu\n\n=======\n\nNội dung chính.\n\n--------\n\nKết thúc. *******\n",
                encoding="utf-8",
            )
            ch = TxtBuilder.read_chapter_from_file(ch_file, 1)
            self.assertIsNotNone(ch)
            self.assertEqual(ch["paragraphs"], ["Nội dung chính.", "Kết thúc."])


if __name__ == "__main__":
    unittest.main()
