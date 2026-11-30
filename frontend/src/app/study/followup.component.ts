import { DatePipe } from '@angular/common';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Course, LearningApi, Material, message } from '../learning/api';
import { SessionService } from '../core/session.service';
import { Answers, reflections, scales } from './reflection.component';
import { SessionView, duration, phases } from './study-api';

export interface Slot {
  id: string; program_id: string; number: number; offering_id: string; unit_id: string; topic_id: string | null;
  teacher_id: string; version_id: string; scheduled_at: string; duration: number; status: string; title?: string;
}
interface Row extends SessionView {
  student_id: string; student_code: string; offering_id: string; done: number; hints: number;
  technical_incidents: number; reported_incidents: number; support: string | null; subgoals: { title: string; done: boolean }[];
}
interface Observation {
  id: string; kind: string; author: string; material_id: string | null;
  revisions: { revision: number; updated_at: string; text: string }[];
}
interface Followup extends Row {
  strategy: string; criterion: string; reflection: Answers | null;
  phases: { kind: string; at: string }[]; observations: Observation[];
  incidents: { id: string; kind: string; at: string; text: string }[];
}
interface Review { revision: number; status: string; session_id: string | null; text: string; at: string }
interface Learner {
  id: string; code: string; present: number; criterion_available: boolean; history: Review[];
  sessions: { id: string; phase: string; scheduled_at: string }[];
}
type Roster = { slot: Slot; coverage: number; students: Learner[]; weeks: { week: number; present: number; reviewed: number }[] };

export const slotStates: Record<string, string> = { scheduled: 'Programada', held: 'Realizada', cancelled: 'Cancelada' };

@Component({
  selector: 'ae-followup', imports: [DatePipe, FormsModule],
  templateUrl: './followup.component.html', styleUrl: './completion.scss',
})
export class FollowupComponent implements OnInit {
  private readonly api = inject(LearningApi);
  protected readonly actor = inject(SessionService).account;
  protected readonly courses = signal<Course[]>([]);
  protected readonly groups = computed(() => [...new Map(this.courses().map(course => [course.section_id, course])).values()]);
  protected readonly listing = signal<{ total: number; states: Partial<Record<string, number>>; sessions: Row[] } | null>(null);
  protected readonly individual = signal<{ student_code: string; total: number; sessions: Followup[] } | null>(null);
  protected readonly calendar = signal<Slot[]>([]);
  protected readonly roster = signal<Roster | null>(null);
  protected readonly materials = signal<Material[]>([]);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly loading = signal(false);
  protected readonly saving = signal(false);
  protected readonly pane = signal<'group' | 'student' | 'calendar'>('group');
  protected readonly phases = phases;
  protected readonly duration = duration;
  protected readonly slotStates = slotStates;
  protected readonly fields = reflections;
  protected readonly ratings = scales;
  protected readonly kinds: Record<string, string> = {
    observation: 'Observación', recommendation: 'Recomendación', material: 'Material sugerido',
    practice: 'Actividad de refuerzo', follow_up: 'Solicitud de seguimiento',
  };
  protected readonly phaseEvents: Record<string, string> = {
    start: 'Planificación iniciada', execute: 'Ejecución iniciada', finish: 'Ejecución cerrada',
    reflection_open: 'Autorreflexión iniciada', reflection_submit: 'Reflexión presentada',
    pause: 'Pausa', resume: 'Reanudación', cancel: 'Cancelación',
  };
  protected readonly attendance: Record<string, string> = {
    pending: 'Pendiente de revisión', present: 'Presente', absent: 'Ausente', interrupted: 'Interrumpida',
    incomplete: 'Incompleta', technical: 'Incidencia técnica',
  };
  protected readonly supportLabels: Record<string, string> = { pending: 'Pendiente', in_review: 'En revisión', addressed: 'Atendida' };
  protected section = '';
  protected offering = '';
  protected phase = '';
  protected search = '';
  protected page = 1;
  protected studentPage = 1;
  protected selectedStudent = '';
  protected noteSession = '';
  protected noteKind = 'observation';
  protected noteText = '';
  protected noteMaterial = '';
  protected editing: Observation | null = null;
  protected incidentKind = 'technical';
  protected incidentText = '';
  protected slot = '';
  protected learner: Learner | null = null;
  protected reviewState = 'pending';
  protected evidence = '';
  protected reviewText = '';

  ngOnInit(): void {
    void this.initialize();
  }

  private async initialize(): Promise<void> {
    try {
      this.courses.set(await this.api.get<Course[]>('study/teacher/overview'));
      this.section = this.groups()[0]?.section_id ?? '';
      if (this.section) await this.load();
    } catch (error) { this.error.set(message(error)); }
  }

  private async run(fn: () => Promise<void>, save = false): Promise<void> {
    const pending = save ? this.saving : this.loading;
    pending.set(true);
    this.error.set('');
    try { await fn(); } catch (error) { this.error.set(message(error)); }
    finally { pending.set(false); }
  }

  protected async load(page = 1): Promise<void> {
    if (!this.section) return;
    this.pane.set('group');
    const params: Record<string, string> = { page: String(page), phase: this.phase, search: this.search };
    if (this.offering) params['offering_id'] = this.offering;
    await this.run(async () => {
      this.listing.set(await this.api.get(`study/teacher/sections/${this.section}/overview`, params));
      this.page = page;
    });
  }

  protected switchSection(): void {
    this.offering = '';
    this.phase = '';
    this.roster.set(null);
    this.listing.set(null);
    void this.load();
  }

  protected async person(id: string, page = 1): Promise<void> {
    this.selectedStudent = id;
    this.pane.set('student');
    this.noteSession = '';
    await this.run(async () => {
      this.individual.set(await this.api.get(`study/teacher/sections/${this.section}/students/${id}/timeline`, { page: String(page) }));
      this.studentPage = page;
    });
  }

  protected async prepare(row: Followup, note?: Observation): Promise<void> {
    this.noteSession = row.id;
    this.editing = note ?? null;
    this.noteKind = note?.kind ?? 'observation';
    this.noteText = note?.revisions[0].text ?? '';
    this.noteMaterial = note?.material_id ?? '';
    this.incidentText = '';
    this.materials.set([]);
    const course = this.courses().find(item => item.offering_id === row.offering_id);
    if (!course) return;
    await this.run(async () => this.materials.set(await this.api.get('library/materials', { grade_subject_id: course.grade_subject_id })));
  }

  protected async observe(): Promise<void> {
    if (!this.noteSession || !this.noteText.trim()) return;
    const id = this.noteSession;
    const note = this.editing;
    await this.run(async () => {
      const base = `study/teacher/sessions/${id}/observations`;
      if (note) await this.api.put(base + '/' + note.id, { revision: note.revisions[0].revision, text: this.noteText });
      else await this.api.post(base, { request_id: crypto.randomUUID(), kind: this.noteKind,
        text: this.noteText, material_id: this.noteKind === 'material' ? this.noteMaterial : null });
      await this.person(this.selectedStudent, this.studentPage);
      this.notice.set('Observación pedagógica guardada.');
    }, true);
  }

  protected async incident(id: string): Promise<void> {
    if (!this.incidentText.trim()) return;
    await this.run(async () => {
      await this.api.post(`study/teacher/sessions/${id}/incidents`, {
        request_id: crypto.randomUUID(), kind: this.incidentKind, text: this.incidentText,
      });
      await this.person(this.selectedStudent, this.studentPage);
      this.notice.set('Incidencia registrada.');
    }, true);
  }

  protected async support(id: string, status: string): Promise<void> {
    await this.run(async () => {
      await this.api.put(`study/teacher/sessions/${id}/support`, { status });
      await this.person(this.selectedStudent, this.studentPage);
      this.notice.set('Solicitud actualizada.');
    }, true);
  }

  protected async schedule(): Promise<void> {
    this.pane.set('calendar');
    this.learner = null;
    this.roster.set(null);
    this.slot = '';
    await this.run(async () => this.calendar.set(await this.api.get(`study/teacher/sections/${this.section}/calendar`)));
  }

  protected async readRoster(slot: string): Promise<void> {
    this.slot = slot;
    this.learner = null;
    await this.run(async () => this.roster.set(await this.api.get(`study/teacher/slots/${slot}/attendance`)));
  }

  protected choose(student: Learner): void {
    const current = student.history[0];
    this.learner = student;
    this.reviewState = current?.status ?? 'pending';
    this.evidence = current?.session_id ?? '';
    this.reviewText = current?.text ?? '';
  }

  protected async review(): Promise<void> {
    const student = this.learner;
    if (!student) return;
    await this.run(async () => {
      await this.api.put(`study/teacher/slots/${this.slot}/attendance/${student.id}`, {
        revision: student.history[0]?.revision ?? 0, status: this.reviewState,
        session_id: this.evidence || null, text: this.reviewText,
      });
      await this.readRoster(this.slot);
      this.notice.set('Revisión de asistencia registrada.');
    }, true);
  }
}
