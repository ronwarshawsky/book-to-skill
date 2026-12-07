"""Public-safe regression tests; all text and generated PDF content is synthetic."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def pdf(path, contaminated):
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [4 0 R 6 0 R 8 0 R] /Count 3 >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i in range(3):
        if contaminated:
            # Separate positioned text blocks make the PDF extractor produce
            # the wide spacing of a real page number and running header.
            text = f"BT /F1 12 Tf 72 750 Td ({20 + i * 20}) Tj 110 0 Td (SYNTHETIC GUIDE) Tj ET BT /F1 12 Tf 72 700 Td (Ordinary content for section {i + 1}.) Tj ET"
        else:
            text = f"BT /F1 12 Tf 72 750 Td (Chapter {i + 1}: Topic {i + 1}) Tj 0 -30 Td (Ordinary content.) Tj ET"
        stream = text.encode("ascii")
        content_id = 5 + i * 2
        objects.extend([f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode(), b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"])
    result = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    start = len(result)
    result.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    result.extend(b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:]))
    result.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    path.write_bytes(result)


class PublicRegression(unittest.TestCase):
    def test_synthetic_pdf_and_mixed_sources(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            bad, good = temp / "headers.pdf", temp / "chapters.pdf"
            pdf(bad, True)
            pdf(good, False)
            for paths, warned in [([bad], True), ([good], False), ([bad, good], True)]:
                work = temp / ("work-" + str(len(list(temp.glob('work-*')))))
                env = dict(os.environ, BOOK_SKILL_WORKDIR=str(work), PYTHONDONTWRITEBYTECODE="1")
                run = subprocess.run([sys.executable, str(ROOT / "scripts" / "extract.py"), *map(str, paths), "--mode", "text", "--install-missing", "no"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                metadata = json.loads((work / "metadata.json").read_text(encoding="utf-8"))
                self.assertEqual("chapter_structure_warning" in metadata, warned)
                self.assertEqual("chapter_ranges" not in metadata, warned)
                for src in metadata["sources"]:
                    bad_source = src["filename"] == bad.name
                    self.assertEqual("chapter_structure_warning" in src, bad_source)
                    self.assertEqual("chapter_ranges" not in src, bad_source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
