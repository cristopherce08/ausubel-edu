import { Role } from '../core/session.service';

export const features: Record<Role, { path: string; label: string }[]> = {
  student: [{ path: 'estudio', label: 'Espacio de aprendizaje' }, { path: 'planificador', label: 'Planificador' }, { path: 'trayectoria', label: 'Mi trayectoria' }, { path: 'cuestionarios', label: 'Cuestionarios' }, { path: 'biblioteca', label: 'Biblioteca' }],
  teacher: [{ path: 'mis-grupos', label: 'Mis grupos' }, { path: 'seguimiento', label: 'Seguimiento académico' }, { path: 'biblioteca', label: 'Biblioteca' }],
  researcher: [{ path: 'investigacion', label: 'Centro de Investigación' }, { path: 'estadistica', label: 'Laboratorio estadístico' }, { path: 'laboratorio', label: 'Laboratorio RAG' }, { path: 'pedagogia', label: 'Laboratorio pedagógico' }, { path: 'programa', label: 'Programa de intervención' }, { path: 'biblioteca', label: 'Biblioteca' }],
  admin: [
    { path: 'investigacion', label: 'Centro de Investigación' },
    { path: 'academico', label: 'Gestión académica' }, { path: 'grupos', label: 'Grupos' }, { path: 'cuentas', label: 'Cuentas' },
    { path: 'biblioteca', label: 'Biblioteca' }, { path: 'laboratorio', label: 'Laboratorio RAG' },
    { path: 'pedagogia', label: 'Laboratorio pedagógico' }, { path: 'programa', label: 'Programa de intervención' },
  ],
};
