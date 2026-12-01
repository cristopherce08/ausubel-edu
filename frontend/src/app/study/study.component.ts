import { DatePipe } from '@angular/common';
import { Component, computed, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Goal, LearningApi, Material, message } from '../learning/api';
import { Check, Intent, SessionDetail, SessionView, StudyEvent, Turn, duration, phases, stages, watchTurn } from './study-api';
import { StudyTurnComponent } from './turn.component';

@Component({
  selector: 'ae-study',
  imports: [FormsModule, DatePipe, RouterLink, StudyTurnComponent],
  templateUrl: './study.component.html',
  styleUrl: './study.component.scss',
  host: { '(window:online)': 'reload()', '(pointerdown)': 'interacted = true', '(keydown)': 'interacted = true' },
})
export class StudyComponent implements OnInit {
  private readonly api = inject(LearningApi);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly destroy = inject(DestroyRef);
  private controller: AbortController | null = null;
  private readAt = performance.now();
  private liveSample = signal(performance.now());
  private heartbeatActive = false;
  protected interacted = false;
  protected readonly lesson = signal<SessionDetail | null>(null);
  protected readonly history = signal<SessionView[]>([]);
  protected readonly goals = signal<Goal[]>([]);
  protected readonly turns = signal<Turn[]>([]);
  protected readonly materials = signal<Material[]>([]);
  protected readonly events = signal<StudyEvent[] | null>(null);
  protected readonly view = signal<'study' | 'tutor'>('study');
  protected readonly error = signal('');
  protected readonly stage = signal('');
  protected readonly turnId = signal<string | null>(null);
  protected readonly sending = signal(false);
  protected readonly saving = signal(false);
  protected readonly loading = signal(true);
  protected readonly labels = phases;
  protected readonly statusLabels = stages;
  protected readonly duration = duration;
  protected readonly phaseNames = ['planning', 'execution', 'reflection_pending'];
  protected readonly hintNames = ['Orientación', 'Pista conceptual', 'Paso siguiente', 'Verificación'];
  protected goalId = '';
  protected confirmed = false;
  protected pauseReason = '';
  protected question = '';
  protected hint = 0;
  protected readonly timeLeft = computed(() => {
    const lesson = this.lesson();
    if (!lesson) return 0;
    const active = !lesson.paused && ['planning', 'execution'].includes(lesson.phase);
    return Math.max(0, lesson.times.remaining_ms - (active ? this.liveSample() - this.readAt : 0));
  });
  protected readonly tutorReady = computed(() => this.lesson()?.phase === 'execution' && !this.lesson()?.paused && !!this.lesson()?.curriculum && this.timeLeft() > 0);

  ngOnInit(): void {
    const tick = setInterval(() => this.liveSample.set(performance.now()), 1000);
    const pulse = setInterval(() => void this.heartbeat(), 12000);
    this.destroy.onDestroy(() => {
      clearInterval(tick);
      clearInterval(pulse);
      this.controller?.abort();
    });
    void this.reload();
  }

  protected async reload(): Promise<void> {
    this.loading.set(true);
    this.error.set('');
    try {
      const [goals, history] = await Promise.all([
        this.api.get<Goal[]>('planning/goals', { order: 'recent', limit: '80' }),
        this.api.get<SessionView[]>('study/sessions'),
      ]);
      this.goals.set(goals.filter(item => !['completed', 'cancelled'].includes(item.status)));
      this.history.set(history);
      const key = this.route.snapshot.queryParamMap.get('sesion') ?? (
        history.find(item => ['execution', 'planning'].includes(item.phase))?.id
        ?? history.find(item => ['reflection_pending', 'reflection'].includes(item.phase))?.id
      );
      const goal = this.route.snapshot.queryParamMap.get('meta');
      if (goal && this.goals().some(item => item.id === goal)) this.goalId = goal;
      if (key) await this.open(key);
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async open(id: string): Promise<void> {
    this.controller?.abort();
    this.events.set(null);
    this.confirmed = false;
    this.error.set('');
    try {
      const value = await this.api.get<SessionDetail>(`study/sessions/${id}`);
      this.setLesson(value);
      this.turns.set(await this.api.get<Turn[]>(`study/sessions/${id}/turns`));
      this.materials.set([]);
      if (value.curriculum) {
        const params: Record<string, string> = { grade_subject_id: value.curriculum.id };
        if (value.curriculum.unit_id) params['unit_id'] = value.curriculum.unit_id;
        if (value.curriculum.topic_id) params['topic_id'] = value.curriculum.topic_id;
        this.materials.set(await this.api.get<Material[]>('library/materials', params));
      }
      await this.router.navigate([], { relativeTo: this.route, queryParams: { sesion: id }, replaceUrl: true });
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected consultSource(url: string): void {
    const version = url.split('/').at(-2);
    if (version) this.consult(version);
  }

  protected consult(version: string): void {
    const current = this.lesson();
    if (current && ['planning', 'execution', 'reflection_pending', 'reflection'].includes(current.phase)) {
      void this.api.post(`study/sessions/${current.id}/materials/${version}`).catch(error => this.error.set(message(error)));
    }
  }

  protected async schedule(): Promise<void> {
    if (!this.goalId || this.saving()) return;
    this.saving.set(true);
    this.error.set('');
    try {
      const lesson = await this.api.post<SessionDetail>('study/sessions', {
        goal_id: this.goalId, mode: 'demo', request_id: crypto.randomUUID(),
      });
      this.history.set([lesson, ...this.history()]);
      await this.open(lesson.id);
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.saving.set(false);
    }
  }

  protected async act(action: string, extras: Record<string, string | boolean> = {}): Promise<void> {
    const lesson = this.lesson();
    if (!lesson || this.saving()) return;
    this.saving.set(true);
    this.error.set('');
    try {
      const changed = await this.api.post<SessionDetail>(`study/sessions/${lesson.id}/actions`, {
        request_id: crypto.randomUUID(), action, ...extras,
      });
      this.setLesson(changed);
      this.history.update(history => history.map(item => item.id === lesson.id ? changed : item));
      if (changed.paused || changed.phase !== 'execution') this.controller?.abort();
      if (this.events()) await this.readEvents();
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.saving.set(false);
    }
  }

  private async heartbeat(): Promise<void> {
    const lesson = this.lesson();
    if (!lesson || this.heartbeatActive || this.saving() || lesson.paused
        || !['planning', 'execution'].includes(lesson.phase) || document.visibilityState !== 'visible') return;
    this.heartbeatActive = true;
    const interacted = this.interacted;
    this.interacted = false;
    try {
      const changed = await this.api.post<SessionDetail>(`study/sessions/${lesson.id}/actions`, {
        request_id: crypto.randomUUID(), action: 'heartbeat', interacted,
      });
      if (this.lesson() === lesson && !this.saving()) this.setLesson(changed);
    } catch (error) {
      this.interacted ||= interacted;
      this.error.set(message(error));
    } finally {
      this.heartbeatActive = false;
    }
  }

  protected async send(intent: Intent): Promise<void> {
    const lesson = this.lesson();
    if (!lesson || !this.tutorReady() || this.sending()) return;
    if (['ask', 'attempt'].includes(intent) && this.question.trim().length < 3) {
      this.error.set('Escribe tu consulta o un intento breve.');
      return;
    }
    this.error.set('');
    this.sending.set(true);
    this.stage.set('checking');
    this.turnId.set(null);
    const controller = new AbortController();
    this.controller = controller;
    const request = {
      request_id: crypto.randomUUID(), intent, question: this.question,
      level: intent === 'hint' && this.hint ? this.hint : undefined,
    };
    try {
      const turn = await watchTurn<Turn>(`study/sessions/${lesson.id}/turns`, request, controller.signal, value => {
        this.stage.set(value.stage);
        this.turnId.set(value.turn_id);
      });
      if (this.lesson()?.id === lesson.id) {
        this.stage.set(turn.status === 'ready' ? 'ready' : '');
        this.turns.update(items => [...items.filter(item => item.id !== turn.id), turn]);
        this.question = '';
        this.setLesson(await this.api.get<SessionDetail>(`study/sessions/${lesson.id}`));
      }
    } catch (error) {
      if (!controller.signal.aborted) this.error.set(error instanceof Error ? error.message : message(error));
    } finally {
      if (this.controller === controller) {
        this.sending.set(false);
        this.controller = null;
        this.turnId.set(null);
      }
    }
  }

  protected async stop(): Promise<void> {
    const lesson = this.lesson();
    const id = this.turnId();
    try {
      if (lesson && id) {
        const turn = await this.api.post<Turn>(`study/sessions/${lesson.id}/turns/${id}/cancel`);
        this.turns.update(items => [...items.filter(item => item.id !== turn.id), turn]);
      }
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.controller?.abort();
    }
  }

  protected async answer(turn: Turn, outcome: Check): Promise<void> {
    const lesson = this.lesson();
    if (!lesson) return;
    try {
      this.setLesson(await this.api.post<SessionDetail>(`study/sessions/${lesson.id}/checks/${turn.id}`, {
        request_id: crypto.randomUUID(), outcome,
      }));
      this.turns.update(items => items.map(item => item.id === turn.id ? { ...item, comprehension: outcome } : item));
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected async dismiss(id: string, disposition: string): Promise<void> {
    const lesson = this.lesson();
    if (!lesson) return;
    try {
      this.setLesson(await this.api.post<SessionDetail>(`study/sessions/${lesson.id}/alerts/${id}`, {
        request_id: crypto.randomUUID(), disposition,
      }));
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected async readEvents(): Promise<void> {
    const lesson = this.lesson();
    if (!lesson) return;
    try {
      this.events.set((await this.api.get<StudyEvent[]>(`study/sessions/${lesson.id}/events`)).filter(item => item.kind !== 'heartbeat'));
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected eventLabel(entry: StudyEvent): string {
    const labels: Record<string, string> = {
      scheduled: 'Sesión programada', start: 'Inicio de planificación', execute: 'Inicio de ejecución',
      pause: 'Pausa registrada', resume: 'Fase reanudada', finish: 'Ejecución cerrada',
      cancel: 'Sesión cancelada', subgoal_start: 'Paso iniciado', subgoal_done: 'Paso completado',
      alert: 'Recordatorio solicitado', alert_resolved: 'Recordatorio respondido',
      tutor_turn: 'Consulta al tutor', check_answered: 'Comprobación respondida',
    };
    return labels[entry.kind] || 'Actividad registrada';
  }

  private setLesson(value: SessionDetail): void {
    this.readAt = performance.now();
    this.liveSample.set(this.readAt);
    this.lesson.set(value);
  }
}
