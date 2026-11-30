import { HttpClient } from '@angular/common/http';
import { DOCUMENT, inject, Injectable, signal } from '@angular/core';
import { firstValueFrom, timeout } from 'rxjs';

interface Identity {
  name: string;
  institution: string;
  locality: string;
  logo: string;
  studyGraphic: string;
  primary: string;
  secondary: string;
  displayFont: string;
  bodyFont: string;
}

@Injectable({ providedIn: 'root' })
export class BrandService {
  private readonly http = inject(HttpClient);
  private readonly document = inject(DOCUMENT);
  readonly identity = signal<Identity | null>(null);

  async load(): Promise<void> {
    try {
      const identity = await firstValueFrom(this.http.get<Identity>('/brand/identity.json').pipe(timeout(4000)));
      this.document.title = identity.name;
      this.document.querySelector('link[rel="icon"]')?.setAttribute('href', identity.logo);
      const tokens = this.document.documentElement.style;
      tokens.setProperty('--brand-primary', identity.primary);
      tokens.setProperty('--brand-secondary', identity.secondary);
      tokens.setProperty('--brand-display-font', `"${identity.displayFont}"`);
      tokens.setProperty('--brand-body-font', `"${identity.bodyFont}"`);
      this.identity.set(identity);
    } catch {
      this.identity.set(null);
    }
  }
}
