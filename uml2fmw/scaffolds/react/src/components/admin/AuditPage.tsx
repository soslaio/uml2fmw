import { useEffect, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router';
import { errorMessage, request, type Page } from '../../api';

interface AuditEntry {
  id: number;
  at: string;
  username: string;
  action: string;
  entity: string;
  object_pk: string;
  object_label: string;
  changes: unknown;
  ip_address: string;
}

const PAGE_SIZE = 50;

export default function AuditPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const page = Math.max(1, Number(searchParams.get('page') ?? '1') || 1);
  const entity = searchParams.get('entity') ?? '';
  const username = searchParams.get('username') ?? '';
  const [data, setData] = useState<Page<AuditEntry> | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const query = new URLSearchParams({ offset: String((page - 1) * PAGE_SIZE), limit: String(PAGE_SIZE) });
    if (entity) query.set('entity', entity);
    if (username) query.set('username', username);
    request<Page<AuditEntry>>(`/api/audit?${query}`).then(setData).catch((reason) => setError(errorMessage(reason)));
  }, [page, entity, username]);

  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const next: Record<string, string> = {};
    for (const name of ['entity', 'username']) {
      const value = String(form.get(name) ?? '').trim();
      if (value) next[name] = value;
    }
    setSearchParams(next);
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const go = (target: number) => setSearchParams({ ...Object.fromEntries(searchParams), page: String(target) });

  return (
    <>
      <h1>Audit log</h1>
      <form className="filters" onSubmit={filter}>
        <input name="username" placeholder="User" defaultValue={username} aria-label="User" />
        <input name="entity" placeholder="Resource (e.g. books)" defaultValue={entity} aria-label="Resource" />
        <button type="submit">Filter</button>
      </form>
      {error && <p className="message error">{error}</p>}
      {data && (
        <table>
          <thead>
            <tr>
              <th>When</th>
              <th>User</th>
              <th>Action</th>
              <th>Resource</th>
              <th>Object</th>
              <th>Changes</th>
              <th>Address</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((entry) => (
              <tr key={entry.id}>
                <td>{new Date(entry.at).toLocaleString()}</td>
                <td>{entry.username || '—'}</td>
                <td>{entry.action}</td>
                <td>{entry.entity || '—'}</td>
                <td>{entry.object_label || entry.object_pk || '—'}</td>
                <td className="code">{entry.changes ? JSON.stringify(entry.changes) : ''}</td>
                <td>{entry.ip_address}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {data && pages > 1 && (
        <nav className="pagination">
          <button disabled={page <= 1} onClick={() => go(page - 1)}>« Previous</button>
          <span>Page {page} of {pages}</span>
          <button disabled={page >= pages} onClick={() => go(page + 1)}>Next »</button>
        </nav>
      )}
    </>
  );
}
