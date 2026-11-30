import { DatePipe } from '@angular/common';
import { Component, DestroyRef, computed, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { SessionService } from '../core/session.service';
import { Context, LearningApi, Material, Paragraph, approvalLabels, errorLabels, indexLabels, message } from './api';
import { ContextPickerComponent } from './context-picker.component';

@Component({
  selector: 'ae-library',
  imports: [FormsModule, DatePipe, ContextPickerComponent],
  templateUrl: './library.component.html',
  styleUrl: './library.component.scss',
})
export class LibraryComponent implements OnInit {
  private readonly api = inject(LearningApi);
  private readonly session = inject(SessionService);
  private readonly destroy = inject(DestroyRef);
  protected readonly role = computed(() => this.session.account()?.role);
  protected readonly maintain = computed(() => this.role() === 'teacher' || this.role() === 'admin');
  protected readonly contexts = signal<Context[]>([]);
  protected readonly documents = signal<Material[]>([]);
  protected readonly selected = signal<Material | null>(null);
  protected readonly text = signal<Paragraph[] | null>(null);
  protected readonly busy = signal(false);
  protected readonly loading = signal(true);
  protected readonly editing = signal(false);
  protected readonly error = signal('');
  protected readonly notice = signal('');
  protected readonly approvals = approvalLabels;
  protected readonly indexing = indexLabels;
  protected readonly errors = errorLabels;
  protected readonly filter = { context: '', unit: '', topic: '' };
  protected draft = { context: '', unit: '', topic: '', title: '', description: '', provenance: '' };
  protected uploadFile: File | null = null;
  protected newVersion: Material | null = null;

  async ngOnInit(): Promise<void> {
    const interval = setInterval(() => {
      if (this.documents().some(item => ['queued', 'running'].includes(item.technical))) void this.refresh();
    }, 2000);
    this.destroy.onDestroy(() => clearInterval(interval));
    try {
      this.contexts.set(await this.api.get<Context[]>('academic/contexts'));
      await this.refresh();
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async refresh(): Promise<void> {
    const params: Record<string, string> = {};
    if (this.filter.context) {
      params['grade_subject_id'] = this.filter.context;
      if (this.filter.unit) params['unit_id'] = this.filter.unit;
      if (this.filter.topic) params['topic_id'] = this.filter.topic;
    }
    try {
      const documents = await this.api.get<Material[]>('library/materials', params);
      this.documents.set(documents);
      if (this.selected()) this.selected.set(documents.find(item => item.version_id === this.selected()?.version_id) ?? null);
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected location(item: Material): string {
    const context = this.contexts().find(row => row.id === item.grade_subject_id);
    const unit = context?.units.find(row => row.id === item.unit_id);
    const topic = unit?.topics.find(row => row.id === item.topic_id);
    return [context?.subject, context?.grade, unit?.name, topic?.name].filter(Boolean).join(' · ');
  }

  protected choose(document: Material): void {
    this.selected.set(document);
    this.text.set(null);
    this.error.set('');
  }

  protected open(document?: Material): void {
    this.newVersion = document ?? null;
    this.draft = {
      context: document?.grade_subject_id ?? this.filter.context,
      unit: document?.unit_id ?? this.filter.unit,
      topic: document?.topic_id ?? this.filter.topic,
      title: document?.title ?? '', description: document?.description ?? '', provenance: document?.provenance ?? '',
    };
    this.uploadFile = null;
    this.editing.set(true);
  }

  protected chooseFile(event: Event): void {
    this.uploadFile = (event.target as HTMLInputElement).files?.item(0) ?? null;
  }

  protected async upload(): Promise<void> {
    if (this.busy() || !this.uploadFile || !this.draft.context || !this.draft.unit) return;
    this.busy.set(true);
    this.error.set('');
    const body = new FormData();
    body.append('file', this.uploadFile);
    body.append('grade_subject_id', this.draft.context);
    body.append('unit_id', this.draft.unit);
    if (this.draft.topic) body.append('topic_id', this.draft.topic);
    if (this.newVersion) body.append('document_id', this.newVersion.document_id);
    for (const field of ['title', 'description', 'provenance'] as const) body.append(field, this.draft[field]);
    try {
      const document = await this.api.post<Material>('library/upload', body);
      this.filter.context = this.draft.context;
      this.filter.unit = this.draft.unit;
      this.filter.topic = this.draft.topic;
      this.choose(document);
      this.editing.set(false);
      this.notice.set('Documento en cola de extracción.');
      await this.refresh();
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }

  protected async review(): Promise<void> {
    const selected = this.selected();
    if (!selected) return;
    try {
      this.text.set(await this.api.get<Paragraph[]>(`library/versions/${selected.version_id}/text`));
    } catch (error) {
      this.error.set(message(error));
    }
  }

  protected async action(action: string): Promise<void> {
    const selected = this.selected();
    if (!selected || this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    try {
      const material = await this.api.post<Material>(`library/versions/${selected.version_id}/${action}`);
      this.selected.set(material);
      this.notice.set(action === 'archive' ? 'Versión archivada.' : 'Procesamiento solicitado.');
      await this.refresh();
    } catch (error) {
      this.error.set(message(error));
    } finally {
      this.busy.set(false);
    }
  }
}
