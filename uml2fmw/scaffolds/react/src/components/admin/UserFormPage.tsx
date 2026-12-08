import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { ApiError, errorMessage, request } from '../../api';
import { useAuth } from '../../auth';
import type { UserRow } from './UsersPage';

interface RoleInfo {
  name: string;
  label: string;
  description: string;
}

export default function UserFormPage() {
  const { userId } = useParams();
  const { user: me } = useAuth();
  const navigate = useNavigate();
  const editing = userId !== undefined;
  const [roles, setRoles] = useState<RoleInfo[]>([]);
  const [username, setUsername] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [selected, setSelected] = useState<string[]>([]);
  const [active, setActive] = useState(true);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    request<RoleInfo[]>('/api/roles').then(setRoles).catch((reason) => setError(errorMessage(reason)));
    if (userId !== undefined) {
      request<UserRow>(`/api/users/${encodeURIComponent(userId)}`)
        .then((user) => {
          setUsername(user.username);
          setFullName(user.full_name);
          setEmail(user.email);
          setSelected(user.roles);
          setActive(user.is_active);
        })
        .catch((reason) => setError(errorMessage(reason)));
    }
  }, [userId]);

  function toggle(role: string) {
    setSelected((current) => (current.includes(role) ? current.filter((r) => r !== role) : [...current, role]));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    setFieldErrors({});
    const data: Record<string, unknown> = { full_name: fullName, email, roles: selected, is_active: active };
    if (password) {
      data.password = password;
    }
    try {
      if (userId !== undefined) {
        await request(`/api/users/${encodeURIComponent(userId)}`, { method: 'PATCH', body: JSON.stringify(data) });
      } else {
        await request('/api/users', { method: 'POST', body: JSON.stringify({ ...data, username }) });
      }
      navigate('/admin/users', { state: { message: 'The user was saved.' } });
    } catch (reason) {
      setError(errorMessage(reason));
      if (reason instanceof ApiError) {
        setFieldErrors(reason.fieldErrors);
      }
    }
  }

  async function remove() {
    if (userId === undefined || !window.confirm(`Delete the user ${username}?`)) {
      return;
    }
    try {
      await request(`/api/users/${encodeURIComponent(userId)}`, { method: 'DELETE' });
      navigate('/admin/users', { state: { message: 'The user was deleted.' } });
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  return (
    <>
      <p>
        <Link to="/admin/users">« Users</Link>
      </p>
      <h1>{editing ? `User ${username}` : 'Add user'}</h1>
      {error && <p className="message error">{error}</p>}
      <form onSubmit={submit}>
        <div className="field">
          <label htmlFor="username">Username *</label>
          <input id="username" required disabled={editing} value={username} autoComplete="off"
                 onChange={(event) => setUsername(event.target.value)} />
          {fieldErrors.username && <small className="field-error">{fieldErrors.username}</small>}
        </div>
        <div className="field">
          <label htmlFor="full-name">Full name</label>
          <input id="full-name" value={fullName} onChange={(event) => setFullName(event.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} />
        </div>
        <fieldset className="field">
          <legend>Roles</legend>
          {roles.map((role) => (
            <label key={role.name} className="checkbox">
              <input type="checkbox" checked={selected.includes(role.name)} onChange={() => toggle(role.name)} />
              {role.label}
              {role.description && <small className="help"> — {role.description}</small>}
            </label>
          ))}
          {fieldErrors.roles && <small className="field-error">{fieldErrors.roles}</small>}
        </fieldset>
        <div className="field">
          <label className="checkbox">
            <input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} />
            Active (can sign in)
          </label>
        </div>
        <div className="field">
          <label htmlFor="password">{editing ? 'New password (leave empty to keep it)' : 'Password *'}</label>
          <input id="password" type="password" autoComplete="new-password" required={!editing} value={password}
                 onChange={(event) => setPassword(event.target.value)} />
          <small className="help">At least 10 characters; avoid common passwords.</small>
          {fieldErrors.password && <small className="field-error">{fieldErrors.password}</small>}
        </div>
        <p className="actions">
          <button type="submit">Save</button>
          {editing && String(me?.id) !== userId && (
            <button type="button" className="danger" onClick={remove}>
              Delete
            </button>
          )}
        </p>
      </form>
    </>
  );
}
