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
}
