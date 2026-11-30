import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom, timeout } from 'rxjs';
import { Role } from '../core/session.service';

export interface Course {
  offering_id: string;
  grade_subject_id: string;
  subject: string;
  grade: string;
  section: string;
  section_id: string;
  period: string;
}
export interface Named { id: string; name: string }
export interface Unit extends Named { topics: Named[] }
export interface Context { id: string; subject: string; grade: string; units: Unit[] }
export type Value = string | number | boolean | null;
export interface CatalogItem { id: string; values: Record<string, Value> }
export interface ManagedAccount { id: string; code: string; role: Role; active: boolean }
export type GoalStatus = 'pending' | 'in_progress' | 'completed' | 'cancelled';
export interface Subgoal { id?: string | null; title: string; done: boolean }
export interface GoalDraft {
  title: string; description: string; offering_id: string; unit_id: string | null; topic_id: string | null;
  scheduled_at: string; duration_minutes: number; strategy: string; resources: string;
  criterion: string; status: GoalStatus; subgoals: Subgoal[];
}
export interface Goal extends GoalDraft { id: string; subject: string; revision: number; updated_at: string }
export interface Revision { revision: number; changed_at: string; snapshot: Goal }
export interface Material {
  document_id: string; version_id: string; version: number; grade_subject_id: string; unit_id: string; topic_id: string | null;
  title: string; description: string; provenance: string; uploaded_at: string; filename: string; sha256: string;
  approval: string; technical: string; attempts: number; error: string | null; fragment_count: number;
  extraction_ms: number | null; embedding_ms: number | null; indexing_ms: number | null; model_state: string | null;
  uploaded_by_code: string; approved_by_code: string | null; approved_at: string | null; size_bytes: number;
}
export interface Paragraph { reference: string; text: string }
export interface SearchHit {
  document_id: string; version_id: string; fragment_id: string; title: string; version: number;
  fragment: string; reference: string; score: number;
}
export interface Search {
  status: 'evidence' | 'insufficient_knowledge'; results: SearchHit[]; threshold: number; total_ms: number;
  embedding_ms: number; retrieval_ms: number; model_state: string;
}

@Injectable({ providedIn: 'root' })
export class LearningApi {
  private readonly http = inject(HttpClient);
  get<T>(path: string, params: Record<string, string> = {}): Promise<T> {
    return firstValueFrom(this.http.get<T>(`/api/${path}`, { params }).pipe(timeout(40000)));
  }
  post<T>(path: string, payload: unknown = null): Promise<T> {
    return firstValueFrom(this.http.post<T>(`/api/${path}`, payload).pipe(timeout(45000)));
  }
  put<T>(path: string, payload: unknown): Promise<T> {
    return firstValueFrom(this.http.put<T>(`/api/${path}`, payload).pipe(timeout(20000)));
  }
}

export function message(error: unknown): string {
  return error instanceof HttpErrorResponse && typeof error.error?.detail === 'string'
    ? error.error.detail
    : 'No se pudo completar la operación. Vuelve a intentar.';
}

export const goalLabels: Record<GoalStatus, string> = {
  pending: 'Pendiente', in_progress: 'En progreso', completed: 'Completada', cancelled: 'Cancelada',
};
export const approvalLabels: Record<string, string> = {
  draft: 'Borrador', pending: 'Pendiente de revisión', approved: 'Aprobado', archived: 'Archivado',
};
export const indexLabels: Record<string, string> = {
  queued: 'En cola', running: 'Procesando', extracted: 'Texto extraído', indexed: 'Indexado',
  error: 'Error', removed: 'Desindexado',
};
export const errorLabels: Record<string, string> = {
  requires_ocr: 'El PDF requiere OCR para extraer su texto.', empty_document: 'El documento no contiene texto.',
  local_service_unavailable: 'Ollama o Qdrant no respondió. Comprueba los servicios y vuelve a intentar.',
  invalid_document: 'El formato de este documento es inválido.', text_limit: 'El texto supera el límite del procesamiento.',
  file_integrity: 'El archivo difiere de su huella SHA-256.', fragment_limit: 'El documento supera el límite de fragmentos.',
};
