import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { api, errorMessage, type Page } from '../api';
import { useAuth } from '../auth';
import { objectLabel, primaryKeyOf, type ModelConfig } from '../config';
import { displayValue } from '../format';

const PAGE_SIZE = 25;

export default function ListPage({ model }: { model: ModelConfig }) {
  const { can } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const page = Math.max(1, Number(searchParams.get('page') ?? '1') || 1);
  const [data, setData] = useState<Page | null>(null);
  const [error, setError] = useState('');
  const columns = model.fields.filter((field) => field.listed);

  useEffect(() => {
    let active = true;
    api
      .list(model, (page - 1) * PAGE_SIZE, PAGE_SIZE)
      .then((result) => active && setData(result))
      .catch((reason: unknown) => active && setError(errorMessage(reason)));
    return () => {
      active = false;
    };
  }, [model, page]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <>
      <h1>{model.labelPlural}</h1>
      {can(model.key, 'create') && (
        <p>
          <Link className="button" to={`/${model.key}/new`}>
            Add {model.label.toLowerCase()}
          </Link>
        </p>
      )}
      {error && <p className="message error">{error}</p>}
      {!data && !error && <p>Loading…</p>}
      {data && data.items.length === 0 && <p>There are no {model.labelPlural.toLowerCase()} yet.</p>}
      {data && data.items.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>{model.label}</th>
              {columns.map((field) => (
                <th key={field.name}>{field.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.items.map((row) => (
              <tr key={primaryKeyOf(model, row)}>
                <td>
                  <Link to={`/${model.key}/${encodeURIComponent(primaryKeyOf(model, row))}`}>
                    {objectLabel(model, row)}
                  </Link>
                </td>
                {columns.map((field) => (
                  <td key={field.name}>{displayValue(field, row[field.name])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {data && pages > 1 && (
        <nav className="pagination">
          <button disabled={page <= 1} onClick={() => setSearchParams({ page: String(page - 1) })}>
            « Previous
          </button>
          <span>
            Page {page} of {pages}
          </span>
          <button disabled={page >= pages} onClick={() => setSearchParams({ page: String(page + 1) })}>
            Next »
          </button>
        </nav>
      )}
    </>
  );
}
