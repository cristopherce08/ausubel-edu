"""Reactivos originales para ejercicios sintéticos exclusivamente."""
from random import Random

PAAR_ITEMS = [
    "Escribo qué quiero comprender antes de estudiar.",
    "Divido una meta amplia en pasos concretos.",
    "Elijo una manera de saber si alcancé mi meta.",
    "Ajusto mi meta a lo que puedo estudiar hoy.",
    "Decido cuánto tiempo necesito para cada paso.",
    "Elijo un momento de estudio para la actividad.",
    "Preparo los materiales antes de comenzar.",
    "Separo tiempo para revisar lo que hice.",
    "Me detengo para comprobar si entiendo la explicación.",
    "Identifico qué parte de una lectura me causa dudas.",
    "Explico con mis palabras lo que voy comprendiendo.",
    "Reviso si mis pasos siguen la meta de estudio.",
    "Pruebo otra estrategia cuando la primera se atasca.",
    "Retomo el paso que dejé pendiente después de una pausa.",
    "Busco un ejemplo para verificar un procedimiento.",
    "Decido cuándo necesito pedir una pista para avanzar.",
    "Comparo mi trabajo con lo que quería lograr.",
    "Identifico una acción que me ayudó a entender.",
    "Describo una dificultad con un ejemplo concreto.",
    "Reviso qué paso de mi estrategia produjo un error.",
    "Elijo qué parte de mi método quiero mantener.",
    "Anoto una mejora que probaré la próxima vez.",
    "Propongo una nueva meta a partir de una dificultad.",
    "Elijo qué necesito practicar antes de seguir con otro tema.",
]
SUS_ITEMS = [
    "Podría usar este espacio para organizar una actividad.",
    "Algunas opciones del espacio me resultan difíciles de encontrar.",
    "Puedo orientarme con los nombres de las secciones.",
    "Necesitaría acompañamiento para repetir los pasos básicos.",
    "Encuentro una relación clara entre las herramientas del espacio.",
    "Los controles cambian de forma inesperada entre secciones.",
    "Las instrucciones iniciales me permiten empezar a usarlo.",
    "Me cuesta aprender dónde se guardan mis cambios.",
    "Puedo volver a encontrar una actividad que dejé pendiente.",
    "Hay demasiados pasos para acceder a mis materiales.",
]
SEED = 20261130
VERSION_NOTE = "Instrumento de demostración no validado. Reactivos originales para comprobar el software."
INSTRUCTIONS = "Lee cada afirmación y elige una opción. Puedes guardar y continuar después."


def mock_answers(participant: int, which: str, size: int) -> list[int]:
    random = Random(SEED + participant + (1000 if which == "pilot" else 2000 if which == "sus" else 0))
    base = random.randint(2, 4)
    values = [max(1, min(5, base + random.choice((-2, -1, 0, 1, 2)))) for _ in range(size)]
    if which == "posttest":
        adjustment = (0, -1, 1, 0, 1, -1)[participant % 6]
        return [max(1, min(5, value + adjustment)) if index % 3 != 1 else value for index, value in enumerate(values)]
    return values
