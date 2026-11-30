import { Component, inject } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { BrandService } from './core/brand.service';

@Component({
  selector: 'ae-root',
  imports: [RouterOutlet],
  template: `
    @if (brand.identity()) {
      <router-outlet />
    } @else {
      <main class="system-message">
        <h1>La aplicación no pudo cargar</h1>
        <p>Recarga la página para volver a intentar.</p>
        <a class="button button--primary" href="/">Recargar</a>
      </main>
    }
  `,
})
export class AppComponent {
  protected readonly brand = inject(BrandService);
}
