import { DatePipe } from '@angular/common';
import { Component, computed, inject, input, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { SessionService } from '../core/session.service';
import { Context, Course, Goal, GoalDraft, GoalStatus, LearningApi, Revision, goalLabels, message } from './api';

const dayMs = 86_400_000;
const offsetMs = 5 * 3_600_000;
const limaValue = (date: Date): string => new Date(date.getTime() - offsetMs).toISOString().slice(0, 16);
const limaISO = (value: string): string => new Date(`${value}-05:00`).toISOString();
const dateKey = (date: Date): string => limaValue(date).slice(0, 10);

function monday(date: Date): Date {
  const midnight = new Date(`${dateKey(date)}T00:00-05:00`);
  const day = new Date(midnight.getTime() - offsetMs).getUTCDay();
  return new Date(midnight.getTime() - ((day + 6) % 7) * dayMs);
}

function emptyGoal(date: Date, offering = ''): GoalDraft {
  return {
    title: '', description: '', offering_id: offering, unit_id: null, topic_id: null,
    scheduled_at: limaValue(date), duration_minutes: 25, strategy: '', resources: '', criterion: '',
    status: 'pending', subgoals: [{ title: '', done: false }],
  };
}

@Component({
  selector: 'ae-planner',
  imports: [FormsModule, DatePipe, RouterLink],
  templateUrl: './planner.component.html',
  styleUrl: './planner.component.scss',
})
export class PlannerComponent implements OnInit {
  private readonly api = inject(LearningApi);
  private readonly session = inject(SessionService);
  protected readonly code = computed(() => this.session.account()?.code ?? '');
  readonly overview = input(false);
  protected readonly items = signal<Goal[]>([]);
  protected readonly upcoming = signal<Goal[]>([]);
  protected readonly activity = signal<Goal[]>([]);
  protected readonly courses = signal<Course[]>([]);
  protected readonly contexts = signal<Context[]>([]);
  protected readonly week = signal(monday(new Date()));
  protected readonly days = computed(() => Array.from({ length: 7 }, (_, index) => {
    const day = new Date(this.week().getTime() + index * dayMs);
    return {
      date: day, key: dateKey(day),
      goals: this.items().filter(item => dateKey(new Date(item.scheduled_at)) === dateKey(day)),
    };
  }));
  protected readonly formatter = new Intl.DateTimeFormat('es-PE', { timeZone: 'America/Lima', day: 'numeric', month: 'long' });
  protected readonly weekday = new Intl.DateTimeFormat('es-PE', { timeZone: 'America/Lima', weekday: 'short' });
  protected readonly labels = goalLabels;
  protected readonly statuses = Object.keys(goalLabels) as GoalStatus[];
  protected readonly history = signal<Revision[] | null>(null);
  protected readonly busy = signal(false);
  protected readonly saving = signal(false);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly editor = signal(false);
  protected selected: Goal | null = null;
  protected draft = emptyGoal(new Date());
  protected filterStatus = '';
  protected filterCourse = '';
  private requestNumber = 0;

  async ngOnInit(): Promise<void> {
    this.busy.set(true);
    try {
      const [courses, contexts] = await Promise.all([
        this.api.get<Course[]>('academic/courses'), this.api.get<Context[]>('academic/contexts'),
      ]);
      this.courses.set(courses);
      this.contexts.set(contexts);
      if (this.overview()) {
        const now = new Date().toISOString();
        const [upcoming, activity] = await Promise.all([
          this.api.get<Goal[]>('planning/goals', { start: now }),
          this.api.get<Goal[]>('planning/goals', { order: 'recent', limit: '6' }),
        ]);
        this.upcoming.set(upcoming.filter(goal => !['completed', 'cancelled'].includes(goal.status)));
        this.activity.set(activity);
      } else {
        await this.loadWeek();
      }
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }

  protected context(): Context | undefined {
    const course = this.courses().find(item => item.offering_id === this.draft.offering_id);
    return this.contexts().find(item => item.id === course?.grade_subject_id);
  }

  protected selectedTopics() {
    return this.context()?.units.find(item => item.id === this.draft.unit_id)?.topics ?? [];
  }

  protected async loadWeek(): Promise<void> {
    const sequence = ++this.requestNumber;
    this.busy.set(true);
    this.error.set('');
    this.items.set([]);
    try {
      const params: Record<string, string> = {
        start: this.week().toISOString(), end: new Date(this.week().getTime() + 7 * dayMs).toISOString(),
      };
      if (this.filterStatus) params['status'] = this.filterStatus;
      if (this.filterCourse) params['offering_id'] = this.filterCourse;
      const goals = await this.api.get<Goal[]>('planning/goals', params);
      if (sequence === this.requestNumber) this.items.set(goals);
    } catch (error) {
      if (sequence === this.requestNumber) this.error.set(message(error));
    } finally {
      if (sequence === this.requestNumber) this.busy.set(false);
    }
  }

  protected changeWeek(direction: number): void {
    this.week.set(direction ? new Date(this.week().getTime() + direction * 7 * dayMs) : monday(new Date()));
    void this.loadWeek();
  }

  protected open(goal?: Goal, day?: Date): void {
    this.error.set('');
    this.notice.set('');
    this.history.set(null);
    this.selected = goal ?? null;
    if (goal) {
      const { id: _id, subject: _subject, revision: _revision, updated_at: _updated, ...draft } = goal;
      this.draft = { ...draft, scheduled_at: limaValue(new Date(goal.scheduled_at)), subgoals: goal.subgoals.map(item => ({ ...item })) };
    } else {
      this.draft = emptyGoal(day ? new Date(day.getTime() + 9 * 3_600_000) : new Date(), this.courses()[0]?.offering_id);
    }
    this.editor.set(true);
  }

  protected move(index: number, offset: number): void {
    const [item] = this.draft.subgoals.splice(index, 1);
    this.draft.subgoals.splice(index + offset, 0, item);
  }

  protected async save(): Promise<void> {
    if (this.saving()) return;
    this.saving.set(true);
    this.error.set('');
    try {
      const draft = { ...this.draft, scheduled_at: limaISO(this.draft.scheduled_at) };
      const goal = this.selected
        ? await this.api.put<Goal>(`planning/goals/${this.selected.id}`, { ...draft, revision: this.selected.revision })
        : await this.api.post<Goal>('planning/goals', draft);
      this.week.set(monday(new Date(goal.scheduled_at)));
      this.editor.set(false);
      this.notice.set('Meta guardada.');
      await this.loadWeek();
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.saving.set(false);
    }
  }

  protected async loadHistory(): Promise<void> {
    if (this.selected) {
      try {
        this.history.set(await this.api.get<Revision[]>(`planning/goals/${this.selected.id}/history`));
      } catch (error) {
        this.error.set(message(error));
      }
    }
  }

  protected done(goal: Goal): number {
    return goal.subgoals.filter(item => item.done).length;
  }
}

