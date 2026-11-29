import os, zlib

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo")
os.makedirs(OUT, exist_ok=True)

TITLE = "Two-column layout demo: pore-engineered carbon electrodes"
LEFT = [
    "1 Introduction",
    "Capacitive deionization stores ions in the",
    "double layer of porous carbon electrodes.",
    "The salt adsorption capacity depends on the",
    "surface area and the mesopore fraction, which",
    "usually change together during activation.",
]
RIGHT = [
    "2 Results",
    "AC-700 reached 12.3 mg/g at 1.2 V, while",
    "AC-600 reached 8.1 mg/g under the same",
    "conditions [3]. The difference was not",
    "significant at 1.4 V [4]. Figure 1 shows",
    "the adsorption isotherms at 77 K.",
]
FOOT = "3  Page 1"

content = []
content.append("BT /F1 14 Tf 72 760 Td (%s) Tj ET" % TITLE)
y = 700
for ln in LEFT:
    content.append("BT /F1 10 Tf 72 %d Td (%s) Tj ET" % (y, ln))
    y -= 16
y = 700
for ln in RIGHT:
    content.append("BT /F1 10 Tf 320 %d Td (%s) Tj ET" % (y, ln))
    y -= 16
content.append("BT /F1 9 Tf 72 90 Td (%s) Tj ET" % FOOT)
stream = "\n".join(content).encode("latin-1")
comp = zlib.compress(stream)

objects = [
    b"<< /Type /Catalog /Pages 2 0 R >>",
    b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
    b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    b"<< /Length " + str(len(comp)).encode() + b" /Filter /FlateDecode >>\nstream\n" + comp + b"\nendstream",
]
pdf = bytearray(b"%PDF-1.4\n")
for i, o in enumerate(objects, 1):
    pdf += ("%d 0 obj\n" % i).encode() + o + b"\nendobj\n"
pdf += b"trailer\n<< /Root 1 0 R /Size 6 >>\n%%EOF\n"
path = os.path.join(OUT, "two_column_demo.pdf")
open(path, "wb").write(pdf)
print("wrote", path, len(pdf))
