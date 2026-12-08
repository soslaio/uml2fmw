import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router';
import { useAuth } from '../auth';
import { MODELS } from '../config';
import { APP_TITLE } from '../generated/models';

/** Page frame: navigation menu, user menu and messages passed through the navigation state. */
export default function Layout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, can, signOut } = useAuth();
  const message = (location.state as { message?: string } | null)?.message;

  async function signOutAndLeave() {
    await signOut();
    navigate('/login');
  }

  return (
    <>
      <header>
        <nav>
          <Link className="brand" to="/">
            {APP_TITLE}
          </Link>
          {user && MODELS.filter((model) => model.menu && can(model.key, 'view')).map((model) => (
            <NavLink key={model.key} to={`/${model.key}`}>
              {model.labelPlural}
            </NavLink>
          ))}
        </nav>
        {user && (
          <nav className="user-menu" aria-label="User menu">
            {user.is_admin && <NavLink to="/admin/users">Users</NavLink>}
            {user.is_admin && <NavLink to="/admin/audit">Audit log</NavLink>}
            <NavLink to="/account/password" title={`Roles: ${user.roles.join(', ') || 'none'}`}>
              {user.full_name || user.username}
            </NavLink>
            <button className="link" onClick={signOutAndLeave}>
              Sign out
            </button>
          </nav>
        )}
      </header>
      <main>
        {message && <p className="message success">{message}</p>}
        <Outlet />
      </main>
    </>
  );
}
