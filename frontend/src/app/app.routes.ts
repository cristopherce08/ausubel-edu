import { inject } from '@angular/core';
import { CanActivateFn, Router, Routes } from '@angular/router';
import { Role, SessionService } from './core/session.service';
import { features } from './learning/navigation';

const entryGuard: CanActivateFn = async () => {
  const session = inject(SessionService);
  const router = inject(Router);
  const account = await session.restore();
  return account ? router.createUrlTree(['/espacio', account.role]) : true;
};

const workspaceGuard: CanActivateFn = async (route) => {
  const session = inject(SessionService);
  const router = inject(Router);
  const role = route.data['role'] as Role;
  try {
    await session.authorize(role);
    return true;
  } catch {
    const account = await session.restore();
    if (account && account.role !== role) {
      return router.createUrlTree(['/espacio', account.role]);
    }
    return router.createUrlTree(['/acceso'], { queryParams: { estado: 'sesion' } });
  }
};

const roles: Role[] = ['student', 'teacher', 'researcher', 'admin'];

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'ingreso' },
  { path: 'ingreso', canActivate: [entryGuard], loadComponent: () => import('./login/login.component').then(m => m.LoginComponent) },
  { path: 'acceso', loadComponent: () => import('./login/login.component').then(m => m.LoginComponent) },
  ...roles.flatMap(role => ['', ...features[role].map(item => item.path), ...(role === 'student' ? ['reflexion'] : [])].map(feature => ({
    path: `espacio/${role}${feature ? '/' + feature : ''}`,
    canActivate: [workspaceGuard],
    data: { role, feature },
    loadComponent: () => import('./workspace/workspace.component').then(m => m.WorkspaceComponent),
  }))),
  { path: '**', redirectTo: 'ingreso' },
];
