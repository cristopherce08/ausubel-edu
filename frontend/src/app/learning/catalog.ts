import { CatalogItem } from './api';

interface Field { key: string; label: string; type?: 'date' | 'number'; source?: string }
interface Definition { key: string; label: string; fields: Field[] }

const name = { key: 'name', label: 'Nombre' };
const grade = { key: 'grade_id', label: 'Grado', source: 'grades' };
const section = { key: 'section_id', label: 'Sección', source: 'sections' };
const curriculum = { key: 'grade_subject_id', label: 'Asignatura por grado', source: 'curricula' };

export const catalog: Definition[] = [
  { key: 'periods', label: 'Periodos', fields: [name, { key: 'starts_on', label: 'Fecha de inicio', type: 'date' }, { key: 'ends_on', label: 'Fecha de fin', type: 'date' }] },
  { key: 'levels', label: 'Niveles', fields: [name] },
  { key: 'grades', label: 'Grados', fields: [name, { key: 'level_id', label: 'Nivel', source: 'levels' }, { key: 'ordinal', label: 'Orden', type: 'number' }] },
  { key: 'sections', label: 'Secciones', fields: [name, grade, { key: 'period_id', label: 'Periodo', source: 'periods' }] },
  { key: 'subjects', label: 'Asignaturas', fields: [name] },
  { key: 'curricula', label: 'Asignaturas por grado', fields: [grade, { key: 'subject_id', label: 'Asignatura', source: 'subjects' }] },
  { key: 'offerings', label: 'Cursos por sección', fields: [section, curriculum] },
  { key: 'units', label: 'Unidades', fields: [name, curriculum] },
  { key: 'topics', label: 'Temas', fields: [name, { key: 'unit_id', label: 'Unidad', source: 'units' }] },
  { key: 'enrollments', label: 'Matrículas', fields: [{ key: 'student_id', label: 'Estudiante', source: 'student' }, section] },
  { key: 'teaching', label: 'Asignaciones docentes', fields: [
    { key: 'teacher_id', label: 'Docente', source: 'teacher' }, { key: 'offering_id', label: 'Curso por sección', source: 'offerings' },
  ] },
];

export function recordName(kind: string, item: CatalogItem, values: Record<string, CatalogItem[]>): string {
  const related = (source: string, key: string): string => {
    const match = values[source]?.find(row => row.id === item.values[key]);
    return match ? recordName(source, match, values) : '';
  };
  const label = String(item.values['name'] ?? '');
  if (kind === 'sections') return [label, related('grades', 'grade_id'), related('periods', 'period_id')].join(' · ');
  if (kind === 'curricula') return [related('subjects', 'subject_id'), related('grades', 'grade_id')].join(' · ');
  if (kind === 'offerings') return [related('curricula', 'grade_subject_id'), related('sections', 'section_id')].join(' / ');
  if (kind === 'units') return [label, related('curricula', 'grade_subject_id')].join(' · ');
  return label || item.id;
}
