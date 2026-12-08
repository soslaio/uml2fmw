import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { errorMessage, request, type Page } from '../../api';

export interface UserRow {
  id: number;
  username: string;
  full_name: string;
  email: string;
  roles: string[];
  is_active: boolean;
  last_login: string | null;
  created_at: string;
}

export default function UsersPage() {
  const [page, setPage] = useState<Page<UserRow> | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    request<Page<UserRow>>('/api/users?limit=1000').then(setPage).catch((reason) => setError(errorMessage(reason)));
  }, []);

  return (
    <>
      <h1>Users</h1>
      <p>
        <Link className="button" to="/admin/users/new">
          Add user
        </Link>
      </p>
      {error && <p className="message error">{error}</p>}
      {page && (
        <table>
          <thead>
            <tr>
              <th>Username</th>
              <th>Name</th>
              <th>Roles</th>
              <th>Active</th>
              <th>Last sign-in</th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((user) => (
              <tr key={user.id}>
                <td>
                  <Link to={`/admin/users/${user.id}`}>{user.username}</Link>
                </td>
                <td>{user.full_name || '—'}</td>
                <td>{user.roles.join(', ') || '—'}</td>
                <td>{user.is_active ? 'Yes' : 'No'}</td>
                <td>{user.last_login ? new Date(user.last_login).toLocaleString() : 'Never'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
