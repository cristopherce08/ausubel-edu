import { DecimalPipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { SessionService } from '../core/session.service';
import { LearningApi, Context, Material, Search, approvalLabels, indexLabels, message } from './api';
import { ContextPickerComponent } from './context-picker.component';

@Component({
  selector: 'ae-rag-lab',
  imports: [FormsModule, DecimalPipe, ContextPickerComponent, RouterLink],
  templateUrl: './lab.component.html',
  styleUrl: './lab.component.scss',
})
export class LabComponent implements OnInit {
  private readonly session = inject(SessionService);
  protected get pedagogyRoute(): string { return `/espacio/${this.session.account()?.role}/pedagogia`; }
  private readonly api = inject(LearningApi);
  protected readonly contexts = signal<Context[]>([]);
  protected readonly documents = signal<Material[]>([]);
  protected readonly result = signal<Search | null>(null);
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  protected readonly approval = approvalLabels;
  protected readonly indexing = indexLabels;
  protected readonly state: Record<string, string> = { cold: 'Frío', warm: 'Cargado', unknown: 'Sin lectura', not_run: 'Sin inferencia' };
  protected context = '';
  protected unit = '';
  protected topic = '';
  protected query = '';
  private request = 0;

  async ngOnInit(): Promise<void> {
    try {
      this.contexts.set(await this.api.get<Context[]>('academic/contexts'));
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected async inspect(): Promise<void> {
    const sequence = ++this.request;
    this.result.set(null);
    this.documents.set([]);
    this.error.set('');
    if (!this.context) return;
    const params: Record<string, string> = { grade_subject_id: this.context };
    if (this.unit) params['unit_id'] = this.unit;
    if (this.topic) params['topic_id'] = this.topic;
    try {
      const documents = await this.api.get<Material[]>('library/materials', params);
      if (sequence === this.request) this.documents.set(documents);
    } catch (error) {
      if (sequence === this.request) this.error.set(message(error));
    }
  }

  protected async search(): Promise<void> {
    if (this.loading() || !this.context) return;
    this.loading.set(true);
    this.error.set('');
    this.result.set(null);
    try {
      const context = { grade_subject_id: this.context, unit_id: this.unit || null, topic_id: this.topic || null };
      const response = await this.api.post<Search>('rag/search', { ...context, query: this.query });
      if (this.context === context.grade_subject_id && this.unit === (context.unit_id ?? '') && this.topic === (context.topic_id ?? '')) {
        this.result.set(response);
      }
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.loading.set(false);
    }
  }
}
