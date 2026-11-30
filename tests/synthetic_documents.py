from io import BytesIO

from docx import Document


WATER = (
    "El ciclo del agua transporta agua entre océanos, aire y suelo. "
    "La radiación solar provoca la evaporación del agua líquida. "
    "Cuando el vapor se enfría, se condensa en pequeñas gotas y forma nubes. "
    "La precipitación devuelve el agua a la superficie como lluvia. "
    "Parte del agua se infiltra en el suelo y otra parte regresa a los ríos por escorrentía."
)
SOIL = (
    "La infiltración sostiene el flujo de agua a través de los poros del suelo. "
    "La grava y la arena suelen facilitar la circulación del agua. "
    "Los suelos arenosos drenan más rápido que un suelo arcilloso compactado. "
    "Las raíces y la materia orgánica pueden favorecer la estructura del suelo."
)


def pdf(title: str, body: str, marker: str = "") -> bytes:
    commands = b"BT /F1 13 Tf 45 770 Td "
    for line in [title, *split_lines(body)]:
        text = line.replace(chr(92), chr(92) * 2).replace("(", chr(92) + "(").replace(")", chr(92) + ")")
        commands += f"({text}) Tj 0 -22 Td ".encode("cp1252")
    commands += b"ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(commands)} >>\nstream\n".encode() + commands + b"\nendstream",
    ]
    content = bytearray(f"%PDF-1.4\n% {marker}\n".encode("ascii"))
    offsets = []
    for number, item in enumerate(objects, 1):
        offsets.append(len(content))
        content.extend(f"{number} 0 obj\n".encode() + item + b"\nendobj\n")
    table = len(content)
    content.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        content.extend(f"{offset:010d} 00000 n \n".encode())
    content.extend(f"trailer\n<< /Root 1 0 R /Size {len(objects) + 1} >>\nstartxref\n{table}\n%%EOF\n".encode())
    return bytes(content)


def split_lines(body: str, width: int = 78) -> list[str]:
    from textwrap import wrap
    return wrap(body, width=width)


def docx(title: str, body: str) -> bytes:
    document = Document()
    document.add_heading(title, 1)
    document.add_paragraph(body)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
