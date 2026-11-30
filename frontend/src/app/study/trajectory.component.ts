import { DatePipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Context, Course, Goal, GoalDraft, LearningApi, message } from '../learning/api';
import { ReflectionView } from './reflection.component';
import { duration, phases } from './study-api';

type Trajectory = { total: number; sessions: ReflectionView[]; previous: ReflectionView | null;
  periods: { id: string; name: string }[] };
const local = (date: Date): string => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

@Component({
  selector: 'ae-trajectory', imports: [DatePipe, FormsModule, RouterLink], styleUrl: './completion.scss',
  templateUrl: './trajectory.component.html',
})
export class TrajectoryComponent implements OnInit {
  private readonly api = inject(LearningApi);
  protected readonly data = signal<Trajectory | null>(null);
  protected readonly courses = signal<Course[]>([]);
  protected readonly contexts = signal<Context[]>([]);
  protected readonly error = signal('');
  protected readonly busy = signal(false);
  protected readonly created = signal<Goal | null>(null);
  protected readonly phases = phases;
  protected readonly phaseKeys = Object.keys(phases);
  protected readonly duration = duration;
  protected offering = '';
  protected unit = '';
  protected period = '';
  protected phase = '';
  protected page = 1;
  protected date = '';
  protected draft: GoalDraft | null = null;
  protected confirmed = false;
  private previousId = '';
  private requestKey = '';

  ngOnInit(): void {
    void this.load();
    void Promise.all([this.api.get<Course[]>('academic/courses'), this.api.get<Context[]>('academic/contexts')])
      .then(([a, b]) => { this.courses.set(a); this.contexts.set(b); }).catch(error => this.error.set(message(error)));
  }

  protected units() {
    const id = this.courses().find(course => course.offering_id === this.offering)?.grade_subject_id;
    return this.contexts().find(context => context.id === id)?.units ?? [];
  }

  protected async load(page = 1): Promise<void> {
    this.busy.set(true);
    this.error.set('');
    const params: Record<string, string> = { page: String(page) };
    for (const [key, value] of Object.entries({ offering_id: this.offering, unit_id: this.unit, period_id: this.period, phase: this.phase })) {
      if (value) params[key] = value;
    }
    try {
      const value = await this.api.get<Trajectory>('study/trajectory', params);
      this.page = page;
      this.data.set(value);
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }

  protected start(previous: ReflectionView): void {
    const { offering_id, unit_id, topic_id, duration_minutes, resources, criterion, subgoals } = previous.observed.plan;
    const { next_goal, change, practice } = previous.answers;
    this.previousId = previous.session_id;
    this.requestKey = crypto.randomUUID();
    this.confirmed = false;
    this.date = local(new Date(Date.now() + 86400000));
    this.draft = {
      offering_id, unit_id, topic_id, duration_minutes, resources, criterion, scheduled_at: '',
      title: next_goal.slice(0, 120), description: practice, strategy: change, status: 'pending',
      subgoals: subgoals.filter(item => !item.done).map(item => ({ title: item.title, done: false })),
    };
    if (!this.draft.subgoals.length) this.draft.subgoals.push({ title: '', done: false });
    setTimeout(() => document.getElementById('next-goal-title')?.focus(), 0);
  }

  protected async submit(): Promise<void> {
    if (!this.draft || !this.confirmed || !this.date || this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    try {
      const value = await this.api.post<Goal>(`study/sessions/${this.previousId}/next-goal`,
        { request_id: this.requestKey, confirmed: true, goal: { ...this.draft, scheduled_at: new Date(this.date).toISOString() } });
      this.created.set(value);
      this.draft = null;
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }
}
