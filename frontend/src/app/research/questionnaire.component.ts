import { Component, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { LearningApi, message } from '../learning/api';

interface Assignment {
  id: string; title: string; kind: string; state: string; answered: number; submitted_at: string | null;
}

interface Questionnaire extends Assignment {
  version_id: string; version: number; instructions: string; version_instructions: string;
  items: { id: string; number: number; text: string; value: number | null }[];
  revision: number; options: Record<string, string>;
}

export const applicationLabels: Record<string, string> = {
  pilot: 'Piloto', pretest: 'Pretest O1', posttest: 'Postest O2', sus: 'Usabilidad SUS', demo: 'Cuestionario de demostración',
};

@Component({
  selector: 'ae-questionnaire', imports: [FormsModule], templateUrl: './questionnaire.component.html',
  styleUrl: './research.scss',
})
export class QuestionnaireComponent implements OnInit {
  private readonly api = inject(LearningApi);
  protected readonly kinds = applicationLabels;
  protected readonly items = signal<Assignment[]>([]);
  protected readonly selected = signal<Questionnaire | null>(null);
  protected readonly responses = signal<Record<string, number>>({});
  protected readonly complete = computed(() => Object.keys(this.responses()).length);
  protected readonly error = signal('');
  protected readonly status = signal('');
  protected readonly busy = signal(false);
  protected page = 0;
  protected confirm = false;

  ngOnInit(): void { void this.load(); }

  protected async load(): Promise<void> {
    this.busy.set(true);
    try { this.items.set(await this.api.get('research/questionnaires')); }
    catch (error) { this.error.set(message(error)); }
    finally { this.busy.set(false); }
  }

  protected async open(id: string): Promise<void> {
    this.busy.set(true);
    this.error.set('');
    this.status.set('');
    this.confirm = false;
    try {
      const result = await this.api.get<Questionnaire>('research/questionnaires/' + id);
      this.page = 0;
      this.use(result);
    } catch (error) { this.error.set(message(error)); }
    finally { this.busy.set(false); }
  }

  private use(result: Questionnaire): void {
    this.selected.set(result);
    this.responses.set(Object.fromEntries(result.items.flatMap(item => item.value === null ? [] : [[item.id, item.value]])));
  }

  protected choose(item: string, value: number): void {
    this.responses.update(previous => ({ ...previous, [item]: value }));
  }

  protected labels(row: Questionnaire): { value: number; label: string }[] {
    return Object.entries(row.options).map(([value, label]) => ({ value: Number(value), label }));
  }

  protected turnPage(index: number): void {
    this.page = index;
    this.confirm = false;
    document.getElementById('question-series')?.focus();
  }

  protected async save(submit: boolean): Promise<void> {
    const row = this.selected();
    if (!row || this.busy() || (submit && !this.confirm)) return;
    this.busy.set(true);
    this.error.set('');
    this.status.set('');
    try {
      const payload = { version_id: row.version_id, revision: row.revision, request_id: crypto.randomUUID(),
        answers: Object.entries(this.responses()).map(([item_id, value]) => ({ item_id, value })) };
      const path = 'research/questionnaires/' + row.id;
      const result = submit ? await this.api.post<Questionnaire>(path + '/submit', payload)
        : await this.api.put<Questionnaire>(path, payload);
      this.use(result);
      this.status.set(submit ? 'Respuestas enviadas.' : 'Avance guardado.');
      if (submit) this.items.update(rows => rows.map(item => item.id === row.id ? { ...item, ...result } : item));
    } catch (error) { this.error.set(message(error)); }
    finally { this.busy.set(false); }
  }
}
