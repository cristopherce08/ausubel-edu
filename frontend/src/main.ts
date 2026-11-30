import { registerLocaleData } from '@angular/common';
import localePe from '@angular/common/locales/es-PE';
import { provideHttpClient } from '@angular/common/http';
import { inject, provideAppInitializer, provideZonelessChangeDetection } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideRouter, withInMemoryScrolling } from '@angular/router';
import { AppComponent } from './app/app.component';
import { routes } from './app/app.routes';
import { BrandService } from './app/core/brand.service';

registerLocaleData(localePe);

void bootstrapApplication(AppComponent, {
  providers: [
    provideZonelessChangeDetection(),
    provideHttpClient(),
    provideRouter(routes, withInMemoryScrolling({ anchorScrolling: 'enabled', scrollPositionRestoration: 'top' })),
    provideAppInitializer(() => inject(BrandService).load()),
  ],
});
