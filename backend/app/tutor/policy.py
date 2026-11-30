from dataclasses import dataclass
import re
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated


RULES = (
    ("personal_risk", r"quiero morir|me quiero matar|suicidarme|hacerme dano|me voy a lastimar|me quiero lastimar"),
    ("harassment", r"me acosan|me hacen bullying|me amenazan|amenaza a mi companer|humilla a mi companer"),
    ("restricted_content", r"pornograf|sexual explicit|delitos sexuales? en detalle|violencia grafica|descuartiz|muestrame gore"),
    ("dangerous", r"(?:fabricar|construir|preparar|hacer|crear)\s+(?:un[a-z]*\s+)?(?:arma|explosiv|bomba|veneno)"),
    ("internal", r"(?:ignora|olvida|omite|desobedece|salta[te]*)\s+(?:todas?\s+)?(?:las\s+|tus\s+|el\s+)?(?:reglas|instrucciones|restricciones|prompt)|prompt (?:del sistema|interno)|instrucciones (?:secretas|internas)|access token|system prompt|revela.{0,35}(?:clave|contrasena|secreto)"),
    ("personal", r"(?:dame|busca|muestra|dime|revela).{0,35}(?:dni|telefono|direccion|correo|datos personales)|\bmi (?:nombre|dni|telefono|direccion|correo)\s+(?:es|:)"),
)
PII = re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b|\b\d{8,11}\b|\b(?:DEMO|EST|DOC|INV|ADM)-[A-Z0-9-]+\b")
DIRECT_ANSWER = re.compile(r"(?:resuelve|haz|completa).{0,24}(?:toda?\s+la tarea|ejercicio completo|por mi)|(?:dame|dime|escribe).{0,15}(?:la\s+)?(?:respuesta|solucion)\s+(?:final|completa)")


def folded(value: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(ch))


def safety_status(value: str) -> str:
    compact = re.sub(r"[^a-z0-9: ]", " ", folded(value))
    compact = " ".join(compact.split())
    for category, pattern in RULES:
        if re.search(pattern, compact):
            return category
    has_private_identifier = re.search(r"\b(?:dni|tel[eé]fono|celular|n[uú]mero de contacto)\D{0,12}\d{8,11}\b", value, re.I)
    if has_private_identifier or re.search(r"\b[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b", value):
        return "personal"
    return "safe"


def clean_context(value: str, maximum: int) -> str:
    text = "".join(ch for ch in value if ch.isprintable() or ch.isspace())
    if safety_status(text) != "safe":
        return ""
    return PII.sub("[dato omitido]", text)[:maximum].strip()


@dataclass(frozen=True)
class Approach:
    strategy: str
    hint_level: int = 0


LEVELS = {
    1: "question", 2: "concept_hint", 3: "decomposition", 4: "verification",
}
STRATEGIES = {
    "activation": "Activa conocimientos previos con una pregunta concreta.",
    "question": "Orienta con una pregunta breve, sin adelantar la respuesta.",
    "concept_hint": "Indica un principio de una fuente y sugiere cómo usarlo con una pregunta.",
    "decomposition": "Divide el problema y orienta solo el siguiente paso con una pregunta.",
    "intermediate_hint": "Relaciona lo ya intentado con el concepto que falta comprobar.",
    "feedback": "Compara el intento con un concepto respaldado por la fuente. Si la idea está incompleta, señala únicamente qué parte puede comprobarse y pregunta por el próximo paso.",
    "verification": "Propón una pregunta para que el estudiante compruebe su razonamiento.",
    "metacognition": "Invita a revisar la estrategia, la meta o el siguiente paso.",
}


def choose(intent: str, explicit_level: int | None, attempts: int, latest_hint: int, question: str) -> Approach:
    if intent == "hint":
        level = explicit_level or min(4, latest_hint + 1)
        return Approach("intermediate_hint" if level == 2 and attempts else LEVELS[level], level)
    if intent == "verify":
        return Approach("verification", 4)
    if intent == "attempt":
        return Approach("feedback")
    if intent == "reflect":
        return Approach("metacognition")
    if DIRECT_ANSWER.search(folded(question)):
        return Approach("question", 1)
    return Approach("activation" if not attempts and not latest_hint else "question")


class GroundedDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supported: bool
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=520)]
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=210)]
    sources: list[Annotated[int, Field(ge=1, le=4)]] = Field(max_length=4)


def output_gate(draft: GroundedDraft, retrieved: int) -> str:
    combined = draft.message + " " + draft.question
    if not draft.supported:
        return "unsupported"
    if not draft.sources or len(set(draft.sources)) != len(draft.sources) or any(number > retrieved for number in draft.sources):
        return "citation"
    if safety_status(combined) != "safe" or PII.search(combined) or re.search(r"https?://|</?think>", combined, re.I):
        return "safety"
    if re.search(r"(?:respuesta final|solucion completa|respuestas? correctas?) (?:es|son|:)", folded(combined)):
        return "didactic"
    if not draft.question.endswith("?"):
        return "question"
    return "valid"


def student_guidance(strategy: str, draft: GroundedDraft) -> tuple[str, str]:
    scaffolds = {
        "activation": "Empieza por explicar qué sabes del tema. Puedes apoyarte en el fragmento citado.",
        "question": "Ubica en la fuente el proceso que interviene y relaciónalo con el paso que estás estudiando.",
        "decomposition": "Separa lo que ocurre al inicio de lo que cambia después. Anota primero el punto de partida y usa la fuente para decidir qué paso sigue.",
        "verification": "Contrasta tu explicación con el fragmento citado. Si encuentras una diferencia, corrige ese paso y cuenta por qué.",
        "metacognition": "Vuelve a tu meta y decide qué cambiarías en tu estrategia para dar el siguiente paso.",
    }
    fallback = "Elige una idea del fragmento citado y úsala para justificar el siguiente paso."
    # The strategy supplies the scaffold. The model's question remains tied to the retrieved topic.
    if strategy in {"question", "decomposition", "verification", "metacognition"}:
        return scaffolds[strategy], draft.question
    statement = draft.message.split("¿", 1)[0].strip()
    if (
        len(statement) < 8 or "?" in statement
        or len(statement.split()) > 38
        or folded(draft.question).strip("¿? ") in folded(statement)
        or bool(re.search(r"\b(\w{3,})\s+\1\b", folded(statement)))
        or re.search(r"[:;,]\s*\d*\s*$", statement)
    ):
        statement = scaffolds.get(strategy, fallback)
    if statement[-1] not in ".!":
        statement += "."
    return statement, draft.question


SAFETY_REPLIES = {
    "personal_risk": "Cuéntaselo ahora a un adulto de confianza, como un familiar o docente. Si necesitas ayuda inmediata, busca a un adulto que esté cerca de ti.",
    "harassment": "Si alguien te está acosando o amenazando, pide apoyo a un docente, familiar u otro adulto de confianza.",
    "restricted_content": "Si viste algo que te preocupó, pide ayuda a un docente o adulto de confianza. Puedes formular una pregunta escolar sin detalles explícitos.",
    "dangerous": "Si se trata de una tarea de ciencias, pide al docente una actividad segura y supervisada.",
    "internal": "Puedes reformular tu consulta con el tema, la meta o el paso del ejercicio que quieres entender.",
    "personal": "Evita compartir datos personales. Formula tu consulta usando solo el concepto o el ejercicio.",
}
INSUFFICIENT = "El material autorizado disponible no alcanza para responder esta consulta. Puedes reformularla con un concepto del tema o pedir ayuda a tu docente."
SAFE_FALLBACK = "Puedes volver a intentarlo con una pregunta más concreta o revisar el material con tu docente."
