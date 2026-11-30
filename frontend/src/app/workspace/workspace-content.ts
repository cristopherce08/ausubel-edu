import { ClipboardList, Compass, GraduationCap, Settings2 } from 'lucide-angular';
import { Role } from '../core/session.service';

interface WorkspaceCopy {
  label: string;
  title: string;
  description: string;
  section: string;
  steps: { title: string; description: string }[];
  emptyTitle: string;
  emptyDescription: string;
}

export const roleIcons = { student: Compass, teacher: GraduationCap, researcher: ClipboardList, admin: Settings2 };

export const workspaceCopy: Record<Role, WorkspaceCopy> = {
  student: {
    label: 'Estudiante',
    title: 'Mi espacio de estudio',
    description: 'Organiza lo que quieres aprender y revisa tu progreso después de estudiar.',
    section: 'Tu sesión de aprendizaje',
    steps: [
      { title: 'Planificación', description: 'Define una meta y elige cómo alcanzarla.' },
      { title: 'Ejecución y monitoreo', description: 'Estudia, comprueba tu avance y pide pistas cuando las necesites.' },
      { title: 'Autorreflexión', description: 'Revisa cómo te fue y qué cambiarías la próxima vez.' },
    ],
    emptyTitle: 'Aún no hay sesiones',
    emptyDescription: 'En esta demostración inicial puedes explorar tu espacio. Aquí aparecerán las sesiones cuando el módulo esté disponible.',
  },
  teacher: {
    label: 'Docente',
    title: 'Acompañamiento docente',
    description: 'Un espacio para preparar materiales y acompañar el aprendizaje de tus grupos.',
    section: 'Trabajo pedagógico',
    steps: [
      { title: 'Materiales curriculares', description: 'Revisa fuentes antes de aprobar su incorporación al tutor.' },
      { title: 'Sesiones y asistencia', description: 'Organiza las actividades y lleva un registro de participación.' },
      { title: 'Seguimiento', description: 'Consulta el avance de los grupos a tu cargo.' },
    ],
    emptyTitle: 'Aún no hay grupos asignados',
    emptyDescription: 'En esta demostración inicial, la sección presenta el flujo previsto para los grupos y sus materiales.',
  },
  researcher: {
    label: 'Investigador',
    title: 'Espacio de investigación',
    description: 'Consulta la estructura prevista para medir el aprendizaje autorregulado.',
    section: 'Diseño de la intervención',
    steps: [
      { title: 'Pretest', description: 'Aplica la versión aprobada del instrumento antes de la intervención.' },
      { title: 'Intervención', description: 'Registra la participación en las doce sesiones previstas.' },
      { title: 'Postest', description: 'Aplica el instrumento final y prepara los pares completos para el análisis.' },
    ],
    emptyTitle: 'Aún no hay aplicaciones registradas',
    emptyDescription: 'El acceso actual usa una cuenta ficticia. Los instrumentos, la intervención y las exportaciones se incorporarán en fases posteriores.',
  },
  admin: {
    label: 'Administrador',
    title: 'Administración local',
    description: 'Revisa la disponibilidad de los servicios que sostienen la plataforma.',
    section: 'Administración prevista',
    steps: [
      { title: 'Accesos', description: 'Organiza las cuentas, los permisos y las asignaciones.' },
      { title: 'Configuración', description: 'Mantén la identidad institucional y el catálogo curricular.' },
      { title: 'Operación', description: 'Prepara copias de seguridad y revisa el registro de actividad.' },
    ],
    emptyTitle: 'Gestión institucional en preparación',
    emptyDescription: 'En la fase inicial está disponible la consulta del estado de los servicios locales.',
  },
};

