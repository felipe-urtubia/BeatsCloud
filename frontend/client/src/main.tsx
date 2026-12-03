import React from 'react';
import ReactDOM from 'react-dom/client';
import { App } from './App';
import { AppProvider } from './context/AppContext';
import './index.css';

const AccountActivationPage = React.lazy(() => import('./components/AccountActivationPage').then(module => ({ default: module.AccountActivationPage })));
const PasswordResetPage = React.lazy(() => import('./components/PasswordResetPage').then(module => ({ default: module.PasswordResetPage })));

const activationMatch = window.location.pathname.match(/^\/activar\/([^/]+)\/([^/]+)\/?$/);
const passwordResetMatch = window.location.pathname.match(/^\/restablecer\/([^/]+)\/([^/]+)\/?$/);

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <React.Suspense fallback={<div role="status" className="p-6 text-zinc-400">Cargando sección...</div>}>
    {activationMatch ? (
      <AccountActivationPage
        uidb64={activationMatch[1]}
        token={activationMatch[2]}
      />
    ) : passwordResetMatch ? (
      <PasswordResetPage uidb64={passwordResetMatch[1]} token={passwordResetMatch[2]} />
    ) : (
      <AppProvider>
        <App />
      </AppProvider>
    )}
    </React.Suspense>
  </React.StrictMode>
);
