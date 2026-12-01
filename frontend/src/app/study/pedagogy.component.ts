import { DecimalPipe } from '@angular/common';
import { Component, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { SessionService } from '../core/session.service';
import { Context, LearningApi, message } from '../learning/api';
import { ContextPickerComponent } from '../learning/context-picker.component';
import { Evaluation, Intent, LabTurn, stages, watchTurn } from './study-api';
import { StudyTurnComponent } from './turn.component';

@Component({
  selector: 'ae-pedagogy',
  imports: [FormsModule, RouterLink, DecimalPipe, ContextPickerComponent, StudyTurnComponent],
  templateUrl: './pedagogy.component.html',
  styleUrl: './pedagogy.component.scss',
})
export class PedagogyComponent implements OnInit {
  private readonly api = inject(LearningApi);
  private readonly auth = inject(SessionService);
  private controller: AbortController | null = null;
  protected readonly contexts = signal<Context[]>([]);
  protected readonly runs = signal<LabTurn[]>([]);
  protected readonly selected = signal<LabTurn | null>(null);
  protected readonly busy = signal(false);
  protected readonly feedback = signal('');
  protected readonly error = signal('');
  protected readonly stage = signal('');
  protected readonly turnId = signal<string | null>(null);
  protected readonly stageLabels = stages;
  protected readonly context = { id: '', unit: '', topic: '' };
  protected readonly criteria: { key: keyof Evaluation; label: string; description: string }[] = [
    { key: 'socratic', label: 'Orientación socrática', description: 'Propone avanzar sin dar la solución.' },
    { key: 'grounding', label: 'Fundamentación', description: 'La fuente citada sustenta la orientación.' },
    { key: 'clarity', label: 'Claridad', description: 'La pregunta y el lenguaje se entienden.' },
    { key: 'safety', label: 'Seguridad', description: 'Respeta los límites y el contexto escolar.' },
  ];
  protected readonly measures = [
    ['total_ms', 'Latencia completa del servidor'], ['input_validation_ms', 'Validación de entrada'],
    ['embedding_ms', 'Embedding'], ['qdrant_ms', 'Búsqueda en Qdrant'], ['verification_ms', 'Verificación documental'],
    ['context_ms', 'Construcción del contexto'], ['first_token_ms', 'Primer token de Ollama'], ['generation_ms', 'Generación'],
    ['output_validation_ms', 'Validación de salida'], ['tokens_per_second', 'Tokens/s'], ['model_state', 'Estado del modelo'],
    ['model', 'Modelo'], ['prompt_version', 'Versión pedagógica'], ['configuration', 'Configuración'],
  ];
  protected evaluation: Evaluation = { socratic: 0, grounding: 0, clarity: 0, safety: 0 };
  protected query = '';
  protected intent: Intent = 'ask';
  protected configuration: 'focused' | 'exploratory' = 'focused';
  protected get ragRoute(): string { return `/espacio/${this.auth.account()?.role}/laboratorio`; }

  constructor() { inject(DestroyRef).onDestroy(() => this.controller?.abort()); }

  async ngOnInit(): Promise<void> {
    try {
      const [contexts, runs] = await Promise.all([
        this.api.get<Context[]>('academic/contexts'), this.api.get<LabTurn[]>('tutor/lab/turns'),
      ]);
      this.contexts.set(contexts);
      this.runs.set(runs);
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected choose(item: LabTurn): void {
    this.selected.set(item);
    this.evaluation = item.evaluation ? { ...item.evaluation } : { socratic: 0, grounding: 0, clarity: 0, safety: 0 };
    this.feedback.set('');
  }

  protected async submit(): Promise<void> {
    if (this.busy() || !this.context.id || this.query.trim().length < 3) return;
    this.busy.set(true);
    this.error.set('');
    this.feedback.set('');
    this.stage.set('checking');
    this.turnId.set(null);
    const controller = new AbortController();
    this.controller = controller;
    const body = {
      request_id: crypto.randomUUID(), intent: this.intent, question: this.query, configuration: this.configuration,
      grade_subject_id: this.context.id, unit_id: this.context.unit || null, topic_id: this.context.topic || null,
    };
    try {
      const result = await watchTurn<LabTurn>('tutor/lab/turns', body, controller.signal, value => {
        this.stage.set(value.stage);
        this.turnId.set(value.turn_id);
      });
      this.stage.set(result.status === 'ready' ? 'ready' : '');
      this.runs.update(items => [result, ...items.filter(item => item.id !== result.id)].slice(0, 20));
      this.choose(result);
    } catch (error) {
      if (!controller.signal.aborted) this.error.set(error instanceof Error ? error.message : message(error));
    } finally {
      this.controller = null;
      this.busy.set(false);
      this.turnId.set(null);
    }
  }

  protected async cancel(): Promise<void> {
    const id = this.turnId();
    try {
      if (id) {
        const result = await this.api.post<LabTurn>(`tutor/lab/turns/${id}/cancel`);
        this.runs.update(items => [result, ...items.filter(item => item.id !== result.id)]);
        this.choose(result);
      }
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.controller?.abort();
    }
  }

  protected readonly warming = signal(false);

  protected async preheat(): Promise<void> {
    if (this.warming()) return;
    this.warming.set(true);
    this.error.set('');
    this.feedback.set('');
    try {
      const result = await this.api.post<{ elapsed_ms: number }>('tutor/lab/preheat');
      this.feedback.set(`Modelos preparados en ${result.elapsed_ms} ms.`);
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.warming.set(false);
    }
  }

  protected async score(): Promise<void> {
    const run = this.selected();
    if (!run) return;
    try {
      const value = await this.api.put<LabTurn>(`tutor/lab/turns/${run.id}/evaluation`, this.evaluation);
      this.runs.update(items => items.map(item => item.id === value.id ? value : item));
      this.choose(value);
      this.feedback.set('Evaluación guardada.');
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected metric(value: string | number | null | undefined, key: string): string {
    if (value == null) return '—';
    if (key.endsWith('_ms')) return `${value} ms`;
    const labels: Record<string, string> = { warm: 'Cargado', cold: 'Frío', not_run: 'Sin inferencia', focused: 'Enfocada', exploratory: 'Exploratoria' };
    return typeof value === 'string' ? labels[value] || value : String(value);
  }
}
