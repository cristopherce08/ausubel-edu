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
PHOTOSYNTHESIS = (
    "La fotosíntesis es el proceso mediante el cual las plantas transforman energía luminosa en energía química. "
    "En los cloroplastos, la clorofila absorbe luz solar y utiliza agua absorbida por las raíces junto con dióxido de carbono del aire. "
    "Como resultado se producen carbohidratos como la glucosa y se libera oxígeno hacia la atmósfera. "
    "La temperatura, la disponibilidad de agua y la intensidad lumínica condicionan la tasa fotosintética."
)
PROPORTIONALITY = (
    "Dos magnitudes son directamente proporcionales cuando al multiplicar una por un factor positivo la otra cambia en el mismo factor. "
    "Su cociente permanece constante y recibe el nombre de constante de proporcionalidad. "
    "Si tres cuadernos cuestan doce soles, el valor unitario es cuatro soles por unidad. "
    "En el plano cartesiano, una proporcionalidad directa se representa mediante puntos alineados sobre una recta que pasa por el origen."
)
LINEAR_EQUATIONS = (
    "Una ecuación lineal de primer grado establece una igualdad entre dos expresiones algebraicas con una incógnita de exponente uno. "
    "Para despejar la incógnita se aplican operaciones equivalentes a ambos miembros de la igualdad y se conserva el equilibrio. "
    "Por ejemplo, en dos equis más cinco igual trece, primero se resta cinco en ambos lados y luego se divide entre dos. "
    "Toda solución hallada debe comprobarse sustituyendo el valor obtenido en la ecuación original."
)
ARGUMENTATION = (
    "En un texto argumentativo, la tesis formula la postura central que el autor defiende frente a un tema discutible. "
    "Los argumentos reúnen razones lógicas sustentadas en evidencias verificables como datos, hechos observables o citas confiables. "
    "Repetir una opinión con distintas palabras no constituye evidencia suficiente. "
    "Para evaluar un argumento, conviene distinguir la afirmación principal, el respaldo presentado y su pertinencia."
)
COHESION = (
    "La cohesión textual permite conectar las oraciones de un párrafo para mantener unidad de sentido y progresión temática. "
    "Los conectores lógicos de causa, contraste y secuencia explicitan la relación entre las ideas. "
    "Por ejemplo, conectores como sin embargo indican oposición, mientras que por lo tanto introduce una consecuencia. "
    "El uso adecuado de pronombres y sinónimos evita repeticiones innecesarias y mejora la claridad del texto."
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
