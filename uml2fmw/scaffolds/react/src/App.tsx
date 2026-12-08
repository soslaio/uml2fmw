import type { ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation, useParams } from 'react-router';
import { AuthProvider, useAuth } from './auth';
import AuditPage from './components/admin/AuditPage';
import UserFormPage from './components/admin/UserFormPage';
import UsersPage from './components/admin/UsersPage';
import DetailPage from './components/DetailPage';
import FormPage from './components/FormPage';
import HomePage from './components/HomePage';
import Layout from './components/Layout';
import ListPage from './components/ListPage';
import LoginPage from './components/LoginPage';
import NotAllowed from './components/NotAllowed';
import NotFound from './components/NotFound';
import PasswordPage from './components/PasswordPage';
import { findModel } from './config';

type PageKind = 'list' | 'detail' | 'create' | 'update';

/** Pages that need a signed-in user (redirects to the sign-in page otherwise). */
function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return <p>Loading…</p>;
  }
  if (!user) {
    return <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  }
  return <>{children}</>;
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return user?.is_admin ? <>{children}</> : <NotAllowed />;
}

/** Resolves the model of the URL; pages are re-created when the model or object changes. */
function ModelRoute({ page }: { page: PageKind }) {
  const { modelKey, pk } = useParams();
  const { can } = useAuth();
  const model = findModel(modelKey);
  if (!model) {
    return <NotFound />;
  }
  const action = page === 'list' || page === 'detail' ? 'view' : page;
  if (!can(model.key, action)) {
    return <NotAllowed />;
  }
  const key = `${model.key}/${pk ?? ''}`;
  if (page === 'list') {
    return <ListPage key={key} model={model} />;
  }
  if (page === 'detail') {
    return <DetailPage key={key} model={model} pk={pk!} />;
  }
  return <FormPage key={key} model={model} pk={pk} />;
}

function Protected({ children }: { children: ReactNode }) {
  return <RequireAuth>{children}</RequireAuth>;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="login" element={<LoginPage />} />
            <Route index element={<Protected><HomePage /></Protected>} />
            <Route path="account/password" element={<Protected><PasswordPage /></Protected>} />
            <Route path="admin/users" element={<Protected><RequireAdmin><UsersPage /></RequireAdmin></Protected>} />
            <Route path="admin/users/new"
                   element={<Protected><RequireAdmin><UserFormPage /></RequireAdmin></Protected>} />
            <Route path="admin/users/:userId"
                   element={<Protected><RequireAdmin><UserFormPage /></RequireAdmin></Protected>} />
            <Route path="admin/audit" element={<Protected><RequireAdmin><AuditPage /></RequireAdmin></Protected>} />
            <Route path=":modelKey" element={<Protected><ModelRoute page="list" /></Protected>} />
            <Route path=":modelKey/new" element={<Protected><ModelRoute page="create" /></Protected>} />
            <Route path=":modelKey/:pk" element={<Protected><ModelRoute page="detail" /></Protected>} />
            <Route path=":modelKey/:pk/edit" element={<Protected><ModelRoute page="update" /></Protected>} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
