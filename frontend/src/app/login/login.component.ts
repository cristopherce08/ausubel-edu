import { HttpErrorResponse } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { ArrowRight, Eye, EyeOff, KeyRound, LockKeyhole, LucideAngularModule, ScanLine } from 'lucide-angular';
import { BrandService } from '../core/brand.service';
import { FocusTargetDirective } from '../core/focus-target.directive';
import { SessionService } from '../core/session.service';

@Component({
  selector: 'ae-login',
  imports: [FocusTargetDirective, ReactiveFormsModule, LucideAngularModule],
  templateUrl: './login.component.html',
  styleUrl: './login.component.scss',
})
export class LoginComponent {
  private readonly session = inject(SessionService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  protected readonly brand = inject(BrandService).identity;
  protected readonly icons = { ArrowRight, Eye, EyeOff, KeyRound, LockKeyhole, ScanLine };
  protected readonly pending = signal(false);
  protected readonly showPassword = signal(false);
  protected readonly error = signal(
    this.route.snapshot.queryParamMap.has('estado') ? 'Vuelve a iniciar sesión para acceder a tu espacio.' : '',
  );
  protected readonly form = inject(FormBuilder).nonNullable.group({
    code: ['', [Validators.required, Validators.maxLength(32)]],
    password: ['', [Validators.required, Validators.maxLength(128)]],
  });

  protected async submit(): Promise<void> {
    if (this.pending()) return;
    this.form.markAllAsTouched();
    if (this.form.invalid || !this.form.controls.code.value.trim()) {
      this.error.set('Ingresa tu código y tu contraseña.');
      return;
    }

    this.pending.set(true);
    this.error.set('');
    const { code, password } = this.form.getRawValue();
    try {
      const account = await this.session.login(code, password);
      this.form.controls.password.reset();
      await this.router.navigate(['/espacio', account.role]);
    } catch (error) {
      if (error instanceof HttpErrorResponse) {
        const messages: Record<number, string> = {
          401: 'El código o la contraseña no coinciden.',
          403: 'Abre la aplicación desde su dirección local.',
          422: 'Revisa el formato de tu código de acceso.',
          429: 'Hubo demasiados intentos. Espera unos minutos y vuelve a intentar.',
        };
        this.error.set(messages[error.status] ?? 'El servicio no está disponible. Vuelve a intentar en unos minutos.');
      } else {
        this.error.set('El servicio tardó demasiado. Vuelve a intentar.');
      }
    } finally {
      this.pending.set(false);
    }
  }
}
