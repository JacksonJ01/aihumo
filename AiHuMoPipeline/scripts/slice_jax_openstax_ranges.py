"""Create exact OpenStax page-range PDFs for the JAX teaching syllabus."""
from pathlib import Path
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "curriculum_sources"
OUT = ROOT / "docs" / "jax_math_openstax_ranges"

# The Redwoods copies retain the printed textbook page labels with a +10 PDF offset.
PRE = SRC / "Prealgebra_full.pdf"
ELEM = SRC / "ElementaryAlgebra_full.pdf"

WEEKS = {
    "W01": [(PRE, 253, 358), (PRE, 367, 412)],
    "W02": [(PRE, 433, 443), (PRE, 467, 531)],
    "W03": [(PRE, 171, 243), (PRE, 539, 577)],
    "W04": [(PRE, 95, 138), (PRE, 556, 566), (PRE, 601, 646)],
    "W05": [(PRE, 865, 945), (ELEM, 468, 541)],
    "W06": [(ELEM, 577, 647), (ELEM, 700, 713), (ELEM, 776, 806)],
    "W07": [(PRE, 679, 754), (PRE, 788, 800), (PRE, 830, 844)],
}

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cache = {}
    for week, ranges in WEEKS.items():
        writer = PdfWriter()
        for source, printed_start, printed_end in ranges:
            reader = cache.setdefault(source, PdfReader(str(source)))
            # Printed page N is PDF page N+10; convert to zero-based indexes.
            start = printed_start + 10 - 1
            end = printed_end + 10
            if start < 0 or end > len(reader.pages):
                raise ValueError(f"Range {printed_start}-{printed_end} is outside {source.name}")
            first = len(writer.pages)
            for page in reader.pages[start:end]:
                writer.add_page(page)
            writer.add_outline_item(f"{source.stem}: printed pp. {printed_start}-{printed_end}", first)
        path = OUT / f"{week}_OpenStax_Ranges.pdf"
        with path.open("wb") as handle:
            writer.write(handle)
        print(f"{week}: {len(writer.pages)} pages -> {path}")

if __name__ == "__main__":
    main()
