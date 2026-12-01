import { Goal } from '../learning/api';

export interface SessionView {
  id: string; goal_id: string; title: string; phase: string; mode: string;
  scheduled_at: string; started_at: string | null; paused: boolean; active_subgoal_id: string | null;
  times: { planning_ms: number; execution_ms: number; active_ms: number; idle_ms: number; paused_ms: number; wall_ms: number; remaining_ms: number };
  budgets: { planning: number; execution: number; reflection: number };
}

export interface StudyAlert {
  id: string; rule: string; text: string; disposition: 'open' | 'accepted' | 'dismissed'; created_at: string;
}

export interface SessionDetail extends SessionView {
  plan: Goal;
  curriculum: { id: string; subject: string; grade: string; unit_id: string | null; unit: string | null; topic_id: string | null; topic: string | null } | null;
  alerts: StudyAlert[];
  counts: Record<string, number>;
}

export interface GroupSession extends SessionView {
  student_code: string; attendance: string; subgoals_done: number; subgoals_total: number; hints: number; technical_incidents: number;
  subgoals: { title: string; done: boolean }[];
}

export interface StudyEvent { kind: string; occurred_at: string; details: Record<string, string | number> }
export type Intent = 'ask' | 'attempt' | 'hint' | 'verify' | 'reflect';
export type Check = 'clear' | 'practice' | 'question';

export interface Source {
  number: number; title: string; version: number; reference: string; url: string;
}
export interface Turn {
  id: string; request_id: string; input: string | null; message: string | null; guiding_question: string | null;
  status: string; strategy: string; hint_level: number; knowledge: string; safety: string; verification: boolean;
  references: Source[]; comprehension: Check | null; created_at: string;
}
export interface LabTurn extends Turn {
  recovered: (Source & { score: number; excerpt: string | null; cited: boolean })[];
  metrics: Record<string, string | number | null> | null;
  evaluation: Evaluation | null;
}

export interface Evaluation { socratic: number; grounding: number; clarity: number; safety: number }
export interface TurnDraft { request_id: string; intent: Intent; level?: number; question: string }
export interface Stage { turn_id: string; stage: string }

export const phases: Record<string, string> = {
  scheduled: 'Programada', planning: 'Planificación', execution: 'Ejecución y monitoreo',
  reflection_pending: 'Autorreflexión pendiente', reflection: 'Autorreflexión', completed: 'Completada', cancelled: 'Cancelada',
};
export const strategies: Record<string, string> = {
  activation: 'Conocimientos previos', question: 'Pregunta orientadora', concept_hint: 'Pista conceptual',
  intermediate_hint: 'Pista intermedia', decomposition: 'Siguiente paso', feedback: 'Retroalimentación formativa',
  verification: 'Verificación de comprensión', metacognition: 'Revisión de estrategia',
  insufficient_knowledge: 'Evidencia insuficiente', safe_redirect: 'Orientación segura',
};
export const stages: Record<string, string> = {
  checking: 'Preparando orientación',
  queued: 'Esperando disponibilidad',
  retrieving: 'Consultando material curricular',
  drafting: 'Generando orientación',
  validating: 'Validando referencias',
  ready: 'Respuesta disponible',
};
export const checks: Record<Check, string> = { clear: 'Puedo explicarlo', practice: 'Necesito practicar', question: 'Tengo una duda' };

export function duration(ms: number): string {
  const seconds = Math.ceil(Math.max(0, ms) / 1000);
  return `${Math.floor(seconds / 60).toString().padStart(2, '0')}:${(seconds % 60).toString().padStart(2, '0')}`;
}

export async function watchTurn<T extends Turn>(
  path: string, body: TurnDraft, signal: AbortSignal, stage: (value: Stage) => void,
): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    method: 'POST', credentials: 'same-origin', signal,
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const failure: { detail?: string } = await response.json().catch(() => ({}));
    throw new Error(failure.detail ?? 'El tutor no está disponible en este momento.');
  }
  const reader = response.body?.pipeThrough(new TextDecoderStream()).getReader();
  if (!reader) throw new Error('El navegador no pudo abrir la consulta.');
  let buffer = '';
  try {
    while (true) {
      const part = await reader.read();
      if (part.done) break;
      buffer += part.value;
      let boundary = buffer.indexOf('\n\n');
      while (boundary >= 0) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const name = frame.split('\n').find(line => line.startsWith('event: '))?.slice(7);
        const data = frame.split('\n').find(line => line.startsWith('data: '))?.slice(6);
        if (data && name === 'progress') stage(JSON.parse(data) as Stage);
        if (data && name === 'result') return JSON.parse(data) as T;
        boundary = buffer.indexOf('\n\n');
      }
    }
  } finally {
    void reader.cancel().catch(() => {});
  }
  throw new Error('La conexión se interrumpió. Puedes recuperar la consulta desde la sesión.');
}
