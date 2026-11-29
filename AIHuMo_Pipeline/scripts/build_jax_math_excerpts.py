"""Build compact, original reading companions for the JAX Math syllabus.

These are not facsimile cuts from OpenStax. They reconstruct the assigned
learning path from the exact section and printed-page ranges in the Drive
reading guides, so they remain useful until the source PDFs are supplied.
"""
from __future__ import annotations

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "jax_math_reading_excerpts"


WEEKS = {
    "W01": {
        "title": "Fractions, Decimals, and Number Sense",
        "sources": [
            "OpenStax Prealgebra 2e, sections 4.1-4.7, printed pages 253-358: fraction models, operations, mixed numbers, and equations.",
            "OpenStax Prealgebra 2e, sections 5.1-5.3, printed pages 367-412: decimals, operations, and fraction-decimal connections.",
        ],
        "concepts": [
            "A fraction names a quantity relative to an equal-sized whole: numerator counts selected parts and denominator names the unit partition.",
            "Equivalent fractions name the same quantity. Multiplying or dividing numerator and denominator by the same nonzero number changes the representation, not the value.",
            "Addition and subtraction require like-sized units. A common denominator creates a shared unit before the numerators are combined.",
            "Multiplication can be interpreted as scaling; division by a fraction asks how many groups of that size fit in the starting quantity.",
            "Terminating and repeating decimals are alternate representations of rational numbers. Place value determines the size of each digit.",
        ],
        "worked": [
            "Worked-example scaffold: represent 3/4 with an area model, a number line, and a decimal. State what stays invariant across all three representations.",
            "Worked-example scaffold: solve 2/3 + 5/6 by naming the common unit first, then explain why adding denominators directly would be a unit error.",
            "Misconception check: a reciprocal is not a negative or an opposite. For a nonzero fraction a/b, the reciprocal is b/a because their product is 1.",
        ],
        "practice": [
            "Translate one fraction into a visual model, an equivalent fraction, a decimal, and a percent.",
            "Compare two fractions using a number line or common denominator and justify the comparison in words.",
            "Write a student-facing explanation of why 1/2 + 1/3 is not 2/5.",
        ],
        "teaching": "PowerPoint connection: use two visual models, one worked example, one misconception, and a short exit ticket.",
    },
    "W02": {
        "title": "Ratios, Rates, Proportions, and Percents",
        "sources": [
            "OpenStax Prealgebra 2e, section 5.6, printed pages 433-443: ratios, rates, and unit rates.",
            "OpenStax Prealgebra 2e, sections 6.1-6.5, printed pages 467-531: percent meaning, applications, change, interest, and proportions.",
        ],
        "concepts": [
            "A ratio compares quantities; a rate compares quantities with different units; a unit rate expresses the comparison per one unit.",
            "Equivalent ratios preserve the multiplicative relationship. Tables, double number lines, diagrams, and equations can represent the same proportional situation.",
            "A proportion is an equation stating that two ratios are equal. Cross multiplication is a consequence of multiplying both sides by the denominators, not a magic rule.",
            "Percent means per hundred. Percent increase and decrease compare the change with the original amount, not automatically with the final amount.",
            "A proportional relationship has a constant ratio and passes through the origin when represented as y = kx. A fixed starting fee creates a non-proportional relationship.",
        ],
        "worked": [
            "Worked-example scaffold: compare two travel plans by finding dollars per mile, then explain why the raw totals alone do not answer the fair-comparison question.",
            "Worked-example scaffold: solve a percent problem with both a proportion and a decimal multiplier. Check that both methods use the same base quantity.",
            "Misconception check: a 20% decrease followed by a 20% increase does not generally return to the starting value because the bases differ.",
        ],
        "practice": [
            "Build a ratio table and double number line for one real-world comparison.",
            "Identify whether a table is proportional and defend the decision using a constant of proportionality.",
            "Explain the difference between percent of a quantity and percentage-point change.",
        ],
        "teaching": "PowerPoint connection: show ratio table -> unit rate -> equation -> percent change, including one non-proportional example.",
    },
    "W03": {
        "title": "Integers, Rational Numbers, and Properties",
        "sources": [
            "OpenStax Prealgebra 2e, sections 3.1-3.5, printed pages 171-243: number lines, integer operations, and equations.",
            "OpenStax Prealgebra 2e, sections 7.1-7.4, printed pages 539-577: rational and irrational numbers and real-number properties.",
        ],
        "concepts": [
            "Integers extend the number line in both directions. Absolute value measures distance from zero, so it is never negative.",
            "Adding a negative moves left; subtracting a number is equivalent to adding its additive inverse.",
            "Multiplication and division signs can be reasoned from patterns and the distributive property rather than memorized as an isolated slogan.",
            "Rational numbers can be written as a ratio of integers; irrational numbers cannot. Both belong to the real-number system.",
            "Commutative, associative, distributive, identity, inverse, and zero properties describe legal ways to reorganize or simplify expressions.",
        ],
        "worked": [
            "Worked-example scaffold: model -3 + 5 on a number line and with integer chips, then connect both models to the symbolic algorithm.",
            "Worked-example scaffold: justify (-2)(-4) = 8 by extending a multiplication pattern or applying 0 = (-2)(0) and distribution.",
            "Misconception check: the commutative property changes order, not grouping. The associative property changes grouping, not order.",
        ],
        "practice": [
            "Create a number-line explanation for an integer subtraction problem.",
            "Name the property used in each simplification step and explain what it permits.",
            "Classify examples as rational, irrational, or both real and justify the classification.",
        ],
        "teaching": "PowerPoint connection: center the lesson on a number-line model, a pattern model, and three misconception responses.",
    },
    "W04": {
        "title": "Expressions, Equations, and Inequalities",
        "sources": [
            "OpenStax Prealgebra 2e, sections 2.1-2.3, printed pages 95-138: algebra language, expressions, and one-step equations.",
            "OpenStax Prealgebra 2e, section 7.3, printed pages 556-566: the distributive property.",
            "OpenStax Prealgebra 2e, sections 8.1-8.4, printed pages 601-646: linear equations through fraction and decimal coefficients.",
        ],
        "concepts": [
            "An expression represents a quantity; an equation asserts that two expressions have equal value. The equal sign is a balance relationship, not an instruction to compute.",
            "Variables stand for numbers whose values may be unknown or changing. Coefficients multiply variables; constants do not contain the variable.",
            "Simplifying combines like terms and uses properties without changing the expression's value.",
            "Solving an equation means finding values that make the statement true. Every operation applied to one side must also be applied to the other.",
            "Inequality solutions describe a set of values. Multiplying or dividing by a negative reverses the comparison symbol.",
        ],
        "worked": [
            "Worked-example scaffold: translate a verbal statement into an expression, identify the variable, coefficient, operation, and unit.",
            "Worked-example scaffold: solve a two-step equation by undoing operations in reverse order, then substitute the result back to check.",
            "Misconception check: numbers do not literally move across the equals sign and change signs; an inverse operation is performed on both sides.",
        ],
        "practice": [
            "Write one context in three forms: words, an expression, and an equation.",
            "Annotate every legal step in a multi-step equation and explain why it preserves equality.",
            "Graph an inequality on a number line and connect the graph to its solution notation.",
        ],
        "teaching": "PowerPoint connection: build from balance to multi-step equations, then include one student error and a guided-practice slide.",
    },
    "W05": {
        "title": "Coordinate Plane, Graphs, Slope, and Linear Relationships",
        "sources": [
            "OpenStax Prealgebra 2e, sections 11.1-11.4, printed pages 865-945: coordinates, linear graphs, intercepts, and slope.",
            "OpenStax Elementary Algebra 2e, sections 4.4-4.6, printed pages 468-541: slope, slope-intercept form, and equations of lines.",
        ],
        "concepts": [
            "An ordered pair identifies a location by horizontal coordinate first and vertical coordinate second. The axes divide the plane into four quadrants.",
            "A table, graph, equation, and verbal context are different representations of a relationship; translating between them is a core algebra skill.",
            "Slope measures constant rate of change: m = change in y / change in x. Rise and run must use the same pair of points and consistent direction.",
            "In y = mx + b, m controls steepness and direction while b is the y-intercept, the value when x = 0.",
            "Horizontal lines have zero slope; vertical lines have undefined slope because their run is zero.",
        ],
        "worked": [
            "Worked-example scaffold: describe a real-world rate first, then represent it as a table, a graph, and a slope value.",
            "Worked-example scaffold: find the equation of a line from a point and a rate, then verify it with a second point.",
            "Misconception check: a larger-looking line segment does not automatically mean a larger slope; slope depends on vertical change relative to horizontal change.",
        ],
        "practice": [
            "Plot a relationship in all four quadrants and interpret the meaning of one point.",
            "Calculate slope from two points, a table, and a graph; compare the methods.",
            "Explain why a horizontal line has slope zero but a vertical line does not have slope zero.",
        ],
        "teaching": "PowerPoint connection: use the sequence table -> graph -> equation -> context and include horizontal/vertical edge cases.",
    },
    "W06": {
        "title": "Systems of Equations, Exponents, and Scientific Notation",
        "sources": [
            "OpenStax Elementary Algebra 2e, sections 5.1-5.4, printed pages 577-647: systems by graphing, substitution, elimination, and applications.",
            "OpenStax Elementary Algebra 2e, section 6.2, printed pages 700-713: multiplication properties of exponents.",
            "OpenStax Elementary Algebra 2e, section 6.7, printed pages 776-806: integer exponents and scientific notation.",
        ],
        "concepts": [
            "A solution to a system satisfies both equations simultaneously. Graphically, it is an intersection point when one exists.",
            "Substitution replaces one variable with an equivalent expression; elimination combines equations to cancel a variable.",
            "A system can have one solution, no solution, or infinitely many solutions. The graphs clarify the algebraic cases.",
            "When multiplying powers with the same base, exponents add because repeated factors are being combined.",
            "Scientific notation separates scale from significant digits: a number is written as a coefficient from 1 up to 10 times a power of ten.",
        ],
        "worked": [
            "Worked-example scaffold: solve one system by graphing, then use substitution or elimination to verify the intersection algebraically.",
            "Worked-example scaffold: choose the most efficient system method based on the form of the equations and explain that choice.",
            "Misconception check: multiplying powers does not multiply exponents when the bases match; the exponent rule comes from counting repeated factors.",
        ],
        "practice": [
            "Interpret a system solution in the context of two competing quantities or rates.",
            "Solve the same system two ways and compare the error risks of each method.",
            "Convert a measurement to scientific notation and explain how the exponent encodes scale.",
        ],
        "teaching": "PowerPoint connection: show the graphical meaning first, then substitution, elimination, solution cases, and a short notation segment.",
    },
    "W07": {
        "title": "Geometry, Pythagorean Theorem, and Cumulative Synthesis",
        "sources": [
            "OpenStax Prealgebra 2e, sections 9.3-9.6, printed pages 679-754: angles, triangles, rectangles, circles, volume, surface area, and the Pythagorean theorem.",
            "OpenStax Prealgebra 2e, sections 10.2 and 10.5, printed pages 788-800 and 830-844: exponent review and scientific notation.",
        ],
        "concepts": [
            "Geometric formulas are relationships among measurable quantities. Units and diagrams help determine which relationship applies.",
            "Angle and triangle facts support reasoning about missing measures; a diagram is a model, not merely decoration.",
            "For a right triangle, a^2 + b^2 = c^2, where c is the side opposite the right angle. The theorem can solve for a missing length and test whether a triangle is right.",
            "Area measures two-dimensional coverage; surface area measures exposed faces; volume measures three-dimensional space. Their units differ.",
            "A strong teaching explanation names the objective, activates prerequisite knowledge, models a method, guides practice, addresses misconceptions, and checks understanding.",
        ],
        "worked": [
            "Worked-example scaffold: label a geometry diagram with knowns, unknowns, units, and the formula before substituting values.",
            "Worked-example scaffold: use the Pythagorean theorem to find a missing side, then decide whether the numerical result is reasonable from the diagram.",
            "Misconception check: the longest side is the hypotenuse only in a right triangle, and it is always opposite the right angle.",
        ],
        "practice": [
            "Choose a formula from a diagram and justify the choice rather than listing formulas from memory.",
            "Solve one problem algebraically and explain how the units provide a self-check.",
            "Design a short interview-quality lesson with objective, model, guided practice, misconception response, and exit ticket.",
        ],
        "teaching": "PowerPoint connection: make the final deck a complete mini-lesson that demonstrates both mathematical fluency and instructional clarity.",
    },
}


def clean(text: str) -> str:
    replacements = {
        "–": "-", "—": "-", "’": "'", "“": '"', "”": '"', "→": "->",
        "×": "x", "÷": "/", "≤": "<=", "≥": ">=", "∑": "sum", "Δ": "Delta",
        "²": "^2", "³": "^3", "π": "pi", "√": "sqrt", "·": "*",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.encode("ascii", "replace").decode("ascii")


def wrap(text: str, width: int = 96) -> list[str]:
    words = clean(text).split()
    lines: list[str] = []
    line = ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if len(candidate) > width and line:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines or [""]


def pdf_escape(text: str) -> str:
    return clean(text).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_pdf(path: Path, title: str, source_lines: list[str], data: dict) -> None:
    lines: list[str] = [
        "JAX Math Teaching Refresher",
        title,
        "Reconstructed reading excerpt / study companion",
        "",
        "Use this as a structured companion to the assigned OpenStax sections. It is an original summary, not a facsimile page cut.",
        "",
        "Assigned source ranges:",
    ]
    for source in source_lines:
        lines.append(f"- {source}")
    lines += [
        "",
        "Core ideas",
    ]
    lines.extend(f"- {item}" for item in data["concepts"])
    lines += ["", "Worked-example and misconception scaffolds"]
    lines.extend(f"- {item}" for item in data["worked"])
    lines += ["", "Selected questions"]
    lines.extend(f"- {item}" for item in data["practice"])
    lines += ["", data["teaching"], "", "Attribution and access", "OpenStax content referenced: OpenStax Prealgebra 2e and/or Elementary Algebra 2e.", "Access for free at openstax.org.", "Prealgebra: https://openstax.org/details/books/prealgebra-2e", "Elementary Algebra: https://openstax.org/details/books/elementary-algebra-2e"]

    paragraphs: list[list[str]] = []
    for line in lines:
        if not line:
            paragraphs.append([""])
        else:
            paragraphs.append(wrap(line))
    pages: list[list[str]] = []
    current: list[str] = []
    for paragraph in paragraphs:
        if len(current) + len(paragraph) > 47 and current:
            pages.append(current)
            current = []
        current.extend(paragraph)
    if current:
        pages.append(current)

    objects: list[bytes] = []
    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_ids: list[int] = []
    for page_lines in pages:
        commands = ["BT", "/F1 10 Tf", "54 738 Td", "14 TL"]
        for index, line in enumerate(page_lines):
            if index:
                commands.append("T*")
            commands.append(f"({pdf_escape(line)}) Tj")
        commands.append("ET")
        stream = "\n".join(commands).encode("ascii", "replace")
        content_id = add(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
        page_id = add(f"<< /Type /Page /Parent PAGES /MediaBox [0 0 612 792] /Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode())
        page_ids.append(page_id)
    pages_id = add(b"")
    catalog_id = add(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode())
    page_kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{page_kids}] /Count {len(page_ids)} >>".encode()
    for index, obj in enumerate(objects, start=1):
        objects[index - 1] = obj.replace(b"/Parent PAGES", f"/Parent {pages_id} 0 R".encode())

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{index} 0 obj\n".encode())
        output.extend(obj)
        output.extend(b"\nendobj\n")
    xref = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(output)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for code, data in WEEKS.items():
        write_pdf(OUT / f"{code}_Reading_Excerpt_With_Questions.pdf", data["title"], data["sources"], data)
    print(f"Built {len(WEEKS)} reading companions in {OUT}")


if __name__ == "__main__":
    main()
