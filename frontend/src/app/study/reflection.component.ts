import { DatePipe } from '@angular/common';
import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { Goal, LearningApi, message } from '../learning/api';
import { SessionView, Turn, duration, phases, watchTurn } from './study-api';
import { StudyTurnComponent } from './turn.component';

export const reflections = [
  { key: 'learned', label: '¿Qué aprendiste en esta sesión?' },
  { key: 'difficulty', label: '¿Qué dificultad encontraste?' },
  { key: 'used_strategy', label: '¿Qué estrategia pusiste en práctica?' },
  { key: 'helpful', label: '¿Qué parte de tu estrategia te ayudó?' },
  { key: 'change', label: '¿Qué cambiarías en la próxima sesión?' },
  { key: 'practice', label: '¿Qué necesitas seguir practicando?' },
  { key: 'next_goal', label: '¿Cuál es tu próximo objetivo?' },
] as const;

export const scales = [
  { key: 'goal_attainment', label: 'Cumplimiento de mi meta' },
  { key: 'understanding', label: 'Comprensión del tema' },
  { key: 'strategy_usefulness', label: 'Utilidad de mi estrategia' },
] as const;

export type Answers = Record<typeof reflections[number]['key'], string> &
  Record<typeof scales[number]['key'], number | null> & { request_support: boolean; share_with_teacher: boolean };

export interface ReflectionView {
  session_id: string; phase: string; revision: number; answers: Answers;
  started_at: string | null; submitted_at: string | null; suggested_seconds: number;
  observed: {
    session: SessionView; plan: Goal; curriculum: { subject: string; unit: string | null; topic: string | null } | null;
    counts: Record<string, number>; materials: { id: string; title: string; version: number }[];
  };
  summary: { completed_at: string } | null;
}

@Component({
  selector: 'ae-reflection',
  imports: [FormsModule, RouterLink, DatePipe, StudyTurnComponent],
  templateUrl: './reflection.component.html',
  styleUrl: './completion.scss',
})
export class ReflectionComponent implements OnInit {
  private readonly api = inject(LearningApi);
  private readonly id = inject(ActivatedRoute).snapshot.queryParamMap.get('sesion');
  private readonly destroy = inject(DestroyRef);
  private controller: AbortController | null = null;

  protected readonly view = signal<ReflectionView | null>(null);
  protected readonly error = signal('');
  protected readonly status = signal('');
  protected readonly busy = signal(false);
  protected readonly mentor = signal('');
  protected readonly turn = signal<Turn | null>(null);
  protected readonly asking = signal(false);
  protected readonly fields = reflections;
  protected readonly scales = scales;
  protected readonly duration = duration;
  protected readonly phases = phases;
  protected answers: Answers | null = null;
  protected focus = 'strategy';
  protected query = '';

  ngOnInit(): void {
    this.destroy.onDestroy(() => this.controller?.abort());
    void this.reload();
  }

  protected async reload(): Promise<void> {
    if (!this.id || this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    try {
      const data = await this.api.get<ReflectionView>(`study/sessions/${this.id}/reflection`);
      const result = data.phase === 'reflection_pending'
        ? await this.api.post<ReflectionView>(`study/sessions/${this.id}/reflection/open`, { request_id: crypto.randomUUID() })
        : data;
      this.view.set(result);
      this.answers = { ...result.answers };
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }

  protected async save(submit: boolean): Promise<void> {
    const row = this.view();
    if (!row || !this.answers || this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.status.set('');
    const target = `study/sessions/${row.session_id}/reflection`;
    const values = { request_id: crypto.randomUUID(), revision: row.revision, answers: this.answers };
    try {
      const result = submit ? await this.api.post<ReflectionView>(target + '/submit', values)
        : await this.api.put<ReflectionView>(target, values);
      this.view.set(result);
      this.answers = { ...result.answers };
      this.status.set(submit ? 'Sesión completada. Tu resumen quedó guardado.' : 'Borrador guardado.');
      if (submit) document.getElementById('reflection-heading')?.focus();
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }

  protected async guidance(curricular: boolean): Promise<void> {
    if (!this.id || this.asking()) return;
    this.asking.set(true);
    this.error.set('');
    this.mentor.set('');
    this.turn.set(null);
    try {
      if (curricular) {
        this.controller = new AbortController();
        this.turn.set(await watchTurn<Turn>(`study/sessions/${this.id}/turns`,
          { request_id: crypto.randomUUID(), intent: 'ask', question: this.query },
          this.controller.signal, () => {}));
      } else {
        const result = await this.api.post<{ question: string }>(`study/sessions/${this.id}/reflection/guidance`, { focus: this.focus });
        this.mentor.set(result.question);
      }
    } catch (error) {
      if (!this.controller?.signal.aborted) this.error.set(error instanceof Error ? error.message : message(error));
    } finally {
      this.asking.set(false);
      this.controller = null;
    }
  }

  protected consultSource(url: string): void {
    const version = url.split('/').at(-2);
    if (this.id && version && this.view()?.phase === 'reflection') {
      void this.api.post(`study/sessions/${this.id}/materials/${version}`).then(() => {
        return this.refreshObserved();
      }).catch(error => this.error.set(message(error)));
    }
  }

  private async refreshObserved(): Promise<void> {
    const value = await this.api.get<ReflectionView>(`study/sessions/${this.id}/reflection`);
    this.view.update(row => row ? { ...row, observed: value.observed } : row);
  }

  protected stop(): void { this.controller?.abort(); }
}
