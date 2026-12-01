import { HttpClient } from '@angular/common/http';
import { inject, Injectable, signal } from '@angular/core';
import { firstValueFrom, timeout } from 'rxjs';

export type Role = 'student' | 'teacher' | 'researcher' | 'admin';
export interface Account {
  code: string;
  role: Role;
  is_demo: boolean;
}
export interface ServiceStatus {
  available: boolean;
  latency_ms: number;
}
export type ServiceName = 'postgres' | 'qdrant' | 'ollama' | 'models';
export interface TutorQueueStatus {
  active: number;
  queued: number;
  concurrency_limit: number;
  queue_limit: number;
  student_active: number;
  lab_active: number;
  student_queued: number;
  lab_queued: number;
}
export interface TutorRuntimeStatus {
  ollama_available: boolean;
  chat_model: string;
  embed_model: string;
  chat_loaded: boolean;
  embed_loaded: boolean;
  preparation_state: 'cold' | 'warming' | 'ready' | 'incident';
  last_checked_at: string | null;
  last_preheat_at: string | null;
  last_preheat_duration_ms: number | null;
  incident: string | null;
  queue: TutorQueueStatus;
  elapsed_ms?: number;
}
export type AutomationStatus = 'running' | 'success' | 'warning' | 'error' | 'blocked';
export interface AutomationRunRecord {
  id: string;
  workflow_code: string;
  profile: string;
  trigger_source: string;
  status: AutomationStatus;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  incident: string | null;
  summary: Record<string, unknown> | null;
  next_run_at: string | null;
  external_execution_id: string | null;
}
export interface AutomationWorkflowView {
  code: string;
  name: string;
  description: string;
  endpoint_path: string;
  schedule_cron: string | null;
  schedule_label: string;
  enabled: boolean;
  next_run_at: string | null;
  last_run: AutomationRunRecord | null;
  recent_incidents_count: number;
}
export interface PendingMaterialNotification {
  pending_count: number;
  technical_error_count: number;
  headline: string;
  items: {
    material_id: string;
    version_id: string;
    title: string;
    provenance: string;
    version: number;
    technical: string;
    uploaded_at: string;
  }[];
}
export interface AutomationOverview {
  profile: string;
  automation_enabled: boolean;
  notice: string | null;
  workflows: AutomationWorkflowView[];
  history: AutomationRunRecord[];
  incidents: AutomationRunRecord[];
  pending_notifications: PendingMaterialNotification | null;
}

@Injectable({ providedIn: 'root' })
export class SessionService {
  private readonly http = inject(HttpClient);
  readonly account = signal<Account | null>(null);

  async restore(): Promise<Account | null> {
    try {
      this.account.set(await firstValueFrom(this.http.get<Account>('/api/auth/me').pipe(timeout(5000))));
    } catch {
      this.account.set(null);
    }
    return this.account();
  }

  async authorize(role: Role): Promise<void> {
    const account = await firstValueFrom(this.http.get<Account>(`/api/workspaces/${role}`).pipe(timeout(5000)));
    this.account.set(account);
  }

  async login(code: string, password: string): Promise<Account> {
    const account = await firstValueFrom(
      this.http.post<Account>('/api/auth/login', { code, password }).pipe(timeout(8000)),
    );
    this.account.set(account);
    return account;
  }

  async logout(): Promise<void> {
    await firstValueFrom(this.http.post<void>('/api/auth/logout', null).pipe(timeout(5000)));
    this.account.set(null);
  }

  checkServices(): Promise<Record<ServiceName, ServiceStatus>> {
    return firstValueFrom(
      this.http.get<Record<ServiceName, ServiceStatus>>('/api/health/services').pipe(timeout(9000)),
    );
  }

  checkTutorRuntime(): Promise<TutorRuntimeStatus> {
    return firstValueFrom(
      this.http.get<TutorRuntimeStatus>('/api/health/tutor').pipe(timeout(9000)),
    );
  }

  preheatModels(): Promise<TutorRuntimeStatus> {
    return firstValueFrom(
      this.http.post<TutorRuntimeStatus>('/api/health/preheat', null).pipe(timeout(25000)),
    );
  }

  getAutomations(): Promise<AutomationOverview> {
    return firstValueFrom(
      this.http.get<AutomationOverview>('/api/admin/automations').pipe(timeout(9000)),
    );
  }

  triggerAutomation(code: string): Promise<AutomationRunRecord> {
    return firstValueFrom(
      this.http.post<AutomationRunRecord>(`/api/admin/automations/${encodeURIComponent(code)}/trigger`, null).pipe(timeout(40000)),
    );
  }
}
