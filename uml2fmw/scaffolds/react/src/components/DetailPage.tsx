import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { api, errorMessage } from '../api';
import { useAuth } from '../auth';
import { findModel, objectLabel, type FieldConfig, type ModelConfig, type ObjectRef, type Row } from '../config';
import { displayValue, EMPTY } from '../format';

function FieldValue({ field, value }: { field: FieldConfig; value: unknown }) {
  const { can } = useAuth();
  const found = findModel(field.target);
  const target = found && can(found.key, 'view') ? found : undefined;
  if (field.type === 'ref' && target && value) {
    const ref = value as ObjectRef;
    return <Link to={`/${target.key}/${encodeURIComponent(String(ref.pk))}`}>{ref.label}</Link>;
  }
  if (field.type === 'refs' && target && Array.isArray(value) && value.length > 0) {
    return (
      <>
        {(value as ObjectRef[]).map((ref, index) => (
          <span key={String(ref.pk)}>
            {index > 0 && ', '}
            <Link to={`/${target.key}/${encodeURIComponent(String(ref.pk))}`}>{ref.label}</Link>
          </span>
        ))}
      </>
    );
  }
  return <>{displayValue(field, value)}</>;
}

export default function DetailPage({ model, pk }: { model: ModelConfig; pk: string }) {
  const navigate = useNavigate();
  const { can } = useAuth();
  const [row, setRow] = useState<Row | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get(model, pk).then(setRow).catch((reason: unknown) => setError(errorMessage(reason)));
  }, [model, pk]);

  async function remove() {
    if (!row || !window.confirm(`Delete ${objectLabel(model, row)}?`)) {
      return;
    }
    try {
      await api.remove(model, pk);
      navigate(`/${model.key}`, { state: { message: `The ${model.label.toLowerCase()} was deleted.` } });
    } catch (reason) {
      setError(errorMessage(reason));
    }
  }

  return (
    <>
      <p>
        <Link to={`/${model.key}`}>« {model.labelPlural}</Link>
      </p>
      {error && <p className="message error">{error}</p>}
      {row && (
        <>
          <h1>{objectLabel(model, row)}</h1>
          <dl>
            {model.fields.map((field) => (
              <div key={field.name}>
                <dt>{field.label}</dt>
                <dd>{row[field.name] === undefined ? EMPTY : <FieldValue field={field} value={row[field.name]} />}</dd>
              </div>
            ))}
          </dl>
          <p className="actions">
            {can(model.key, 'update') && (
              <Link className="button" to={`/${model.key}/${encodeURIComponent(pk)}/edit`}>
                Edit
              </Link>
            )}
            {can(model.key, 'delete') && (
              <button className="danger" onClick={remove}>
                Delete
              </button>
            )}
          </p>
        </>
      )}
    </>
  );
}
