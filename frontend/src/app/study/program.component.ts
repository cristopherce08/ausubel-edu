import { DatePipe } from '@angular/common';
import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Context, Course, LearningApi, message } from '../learning/api';
import { Slot, slotStates } from './followup.component';

interface Program { id: string; section_id: string; section: string; title: string; status: string; slots?: Slot[] }
interface Options {
  courses: Course[];
  teachers: { offering_id: string; id: string; code: string }[];
  materials: { id: string; title: string; context_id: string; unit_id: string; topic_id: string | null; version: number }[];
}
interface Entry { number: number; offering_id: string; unit_id: string; topic_id: string; teacher_id: string; version_id: string; scheduled_at: string }
const local = (date: Date): string => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

@Component({
  selector: 'ae-program', imports: [DatePipe, FormsModule],
  templateUrl: './program.component.html', styleUrl: './completion.scss',
})
export class ProgramComponent implements OnInit {
  private readonly api = inject(LearningApi);
  protected readonly options = signal<Options | null>(null);
  protected readonly contexts = signal<Context[]>([]);
  protected readonly groups = computed(() => [...new Map((this.options()?.courses ?? []).map(course => [course.section_id, course])).values()]);
  protected readonly programs = signal<Program[]>([]);
  protected readonly selected = signal<Program | null>(null);
  protected readonly error = signal('');
  protected readonly busy = signal(false);
  protected readonly status = signal('');
  protected readonly slotStates = slotStates;
  protected readonly programStates: Record<string, string> = { draft: 'Borrador', ready: 'Preparado', archived: 'Archivado' };
  protected title = '';
  protected section = '';
  protected start = '';
  protected entries: Entry[] = [];

  ngOnInit(): void {
    void this.work(async () => {
      const [options, contexts, programs] = await Promise.all([
        this.api.get<Options>('study/programs/options'), this.api.get<Context[]>('academic/contexts'), this.api.get<Program[]>('study/programs'),
      ]);
      this.options.set(options);
      this.contexts.set(contexts);
      this.programs.set(programs);
    });
  }

  private async work(operation: () => Promise<void>): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.status.set('');
    try { await operation(); } catch (error) { this.error.set(message(error)); }
    finally { this.busy.set(false); }
  }

  protected async create(): Promise<void> {
    if (!this.section || !this.title.trim()) return;
    await this.work(async () => {
      const value = await this.api.post<Program>('study/programs', { section_id: this.section, title: this.title });
      this.programs.update(items => [value, ...items]);
      this.title = '';
      await this.read(value.id);
    });
  }

  protected async open(id: string): Promise<void> { await this.work(() => this.read(id)); }

  private async read(id: string): Promise<void> {
    const value = await this.api.get<Program>('study/programs/' + id);
    this.selected.set(value);
    this.programs.update(items => items.map(row => row.id === value.id ? value : row));
    this.entries = (value.slots ?? []).map(item => ({
      number: item.number, offering_id: item.offering_id, unit_id: item.unit_id, topic_id: item.topic_id ?? '',
      teacher_id: item.teacher_id, version_id: item.version_id, scheduled_at: local(new Date(item.scheduled_at)),
    }));
  }

  protected generate(): void {
    if (!this.start) return;
    const start = new Date(this.start);
    const delta = (start.getDay() + 6) % 7;
    if (delta > 3) {
      this.error.set('Elige un inicio entre lunes y jueves para distribuir dos fechas en la primera semana.');
      return;
    }
    this.error.set('');
    const exemplar = this.entries[0];
    this.entries = Array.from({ length: 12 }, (_, i) => {
      const date = new Date(start);
      date.setDate(date.getDate() + Math.floor(i / 2) * 7 + (i % 2 ? 2 : 0));
      return { offering_id: exemplar?.offering_id ?? '', unit_id: exemplar?.unit_id ?? '', topic_id: exemplar?.topic_id ?? '',
        teacher_id: exemplar?.teacher_id ?? '', version_id: exemplar?.version_id ?? '', number: i+1, scheduled_at: local(date) };
    });
  }

  protected applyContext(): void {
    const first = this.entries[0];
    if (!first) return;
    const { offering_id, unit_id, topic_id, teacher_id, version_id } = first;
    this.entries = this.entries.map(item => ({ ...item, offering_id, unit_id, topic_id, teacher_id, version_id }));
  }

  protected groupCourses(): Course[] { return this.options()?.courses.filter(item => item.section_id === this.selected()?.section_id) ?? []; }
  protected units(row: Entry) { return this.contexts().find(item => item.id === this.groupCourses().find(c => c.offering_id === row.offering_id)?.grade_subject_id)?.units ?? []; }
  protected topics(row: Entry) { return this.units(row).find(unit => unit.id === row.unit_id)?.topics ?? []; }
  protected teachers(row: Entry) { return this.options()?.teachers.filter(item => item.offering_id === row.offering_id) ?? []; }
  protected materials(row: Entry) {
    const context = this.groupCourses().find(item => item.offering_id === row.offering_id)?.grade_subject_id;
    return this.options()?.materials.filter(m => m.context_id === context && m.unit_id === row.unit_id && (!row.topic_id || !m.topic_id || m.topic_id === row.topic_id)) ?? [];
  }

  protected async save(): Promise<void> {
    const selected = this.selected();
    if (!selected || this.entries.length !== 12) return;
    await this.work(async () => {
      await this.api.put('study/programs/' + selected.id + '/calendar', {
        slots: this.entries.map(item => ({ ...item, scheduled_at: new Date(item.scheduled_at).toISOString(), topic_id: item.topic_id || null })),
      });
      await this.read(selected.id);
      this.status.set('Calendario guardado.');
    });
  }

  protected async setStatus(status: string): Promise<void> {
    const id = this.selected()?.id;
    if (!id) return;
    await this.work(async () => {
      await this.api.put('study/programs/' + id + '/state', { status });
      await this.read(id);
      this.status.set('Estado del programa actualizado.');
    });
  }

  protected async changeSlot(slot: Slot, status: string): Promise<void> {
    await this.work(async () => {
      await this.api.put(`study/programs/${slot.program_id}/slots/${slot.number}/state`, { status });
      await this.read(slot.program_id);
      this.status.set('Estado de la fecha actualizado.');
    });
  }
}
