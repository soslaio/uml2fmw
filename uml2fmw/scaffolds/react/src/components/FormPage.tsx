import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { api, ApiError, errorMessage } from '../api';
import { useAuth } from '../auth';
import {
  findModel, objectLabel, primaryKeyOf, type FieldConfig, type ModelConfig, type ObjectRef, type Option, type Row,
} from '../config';
import FieldInput, { type FormValue } from './FieldInput';

/** Value of an input for an API value (or the field default when creating). */
function toFormValue(field: FieldConfig, value: unknown): FormValue {
  switch (field.type) {
    case 'boolean':
      return value === true;
    case 'refs':
      return Array.isArray(value) ? (value as ObjectRef[]).map((ref) => String(ref.pk)) : [];
    case 'ref':
      return value ? String((value as ObjectRef).pk) : '';
    case 'json':
      return value === null || value === undefined ? '' : JSON.stringify(value, null, 2);
    case 'datetime':
      return value ? String(value).slice(0, 16) : '';
    default:
      return value === null || value === undefined ? '' : String(value);
  }
}

/** API value of an input. Returns undefined to leave the value out of the request. */
function toApiValue(field: FieldConfig, value: FormValue, keyType: 'number' | 'string'): unknown {
  const key = (text: string) => (keyType === 'number' ? Number(text) : text);
  if (field.type === 'boolean') {
    return value === true;
  }
  if (field.type === 'refs') {
    return (value as string[]).map(key);
  }
  const text = String(value);
  if (text === '') {
    if (field.nullable) {
      return null;
    }
    // Empty optional text is stored as an empty string; other optional values use the server default.
    return ['string', 'text', 'email', 'url'].includes(field.type) ? '' : field.required ? null : undefined;
  }
  switch (field.type) {
    case 'ref':
      return key(text);
    case 'integer':
      return Number.parseInt(text, 10);
    case 'number':
      return Number.parseFloat(text);
    case 'json':
      return JSON.parse(text) as unknown;
    default:
      return text;
  }
}

export default function FormPage({ model, pk }: { model: ModelConfig; pk?: string }) {
  const navigate = useNavigate();
  const { can } = useAuth();
  const editing = pk !== undefined;
  const fields = model.fields.filter((field) => !field.readOnly);
  const [values, setValues] = useState<Record<string, FormValue> | null>(null);
  const [title, setTitle] = useState(editing ? '' : `Add ${model.label.toLowerCase()}`);
  const [options, setOptions] = useState<Record<string, Option[]>>({});
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    // Initial values.
    if (pk !== undefined) {
      api
        .get(model, pk)
        .then((row: Row) => {
          setTitle(`Edit ${objectLabel(model, row)}`);
          setValues(Object.fromEntries(fields.map((field) => [field.writeName, toFormValue(field, row[field.name])])));
        })
        .catch((reason: unknown) => setError(errorMessage(reason)));
    } else {
      setValues(Object.fromEntries(fields.map((field) => [field.writeName, toFormValue(field, field.default)])));
    }
    // Options of the selects: enumerations and related objects.
    for (const field of fields) {
      if (field.options) {
        setOptions((current) => ({ ...current, [field.writeName]: field.options! }));
      }
      const target = findModel(field.target);
      if (target && !can(target.key, 'view')) {
        setFieldErrors((current) => ({
          ...current,
          [field.writeName]: `You can't list ${target.labelPlural.toLowerCase()}; ask an administrator.`,
        }));
      } else if (target) {
        api
          .list(target, 0, 1000)
          .then((page) => {
            const related = page.items.map((row) => ({ value: primaryKeyOf(target, row), label: objectLabel(target, row) }));
            setOptions((current) => ({ ...current, [field.writeName]: related }));
          })
          .catch((reason: unknown) => setError(errorMessage(reason)));
      }
    }
  }, [model, pk]); // 'fields' derives from 'model'.

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!values) {
      return;
    }
    const data: Row = {};
    const errors: Record<string, string> = {};
    for (const field of fields) {
      if (editing && field.primaryKey) {
        continue;
      }
      const targetKeyType = findModel(field.target)?.primaryKeyType ?? 'string';
      try {
        const value = toApiValue(field, values[field.writeName], targetKeyType);
        if (value !== undefined) {
          data[field.writeName] = value;
        }
      } catch {
        errors[field.writeName] = 'Invalid JSON.';
      }
    }
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) {
      return;
    }
    setSaving(true);
    setError('');
    try {
      const saved = pk !== undefined ? await api.update(model, pk, data) : await api.create(model, data);
      navigate(`/${model.key}/${encodeURIComponent(primaryKeyOf(model, saved))}`, {
        state: { message: `The ${model.label.toLowerCase()} was saved.` },
      });
    } catch (reason) {
      setError(errorMessage(reason));
      if (reason instanceof ApiError) {
        setFieldErrors(reason.fieldErrors);
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <p>
        <Link to={`/${model.key}`}>« {model.labelPlural}</Link>
      </p>
      <h1>{title}</h1>
      {error && <p className="message error">{error}</p>}
      {values && (
        <form onSubmit={submit}>
          {fields.map((field) => (
            <div className="field" key={field.writeName}>
              <label htmlFor={`field-${field.writeName}`}>
                {field.label}
                {field.required && ' *'}
              </label>
              <FieldInput
                field={field}
                value={values[field.writeName]}
                options={options[field.writeName] ?? []}
                disabled={editing && field.primaryKey}
                onChange={(value) => setValues((current) => ({ ...current!, [field.writeName]: value }))}
              />
              {field.helpText && <small className="help">{field.helpText}</small>}
              {fieldErrors[field.writeName] && <small className="field-error">{fieldErrors[field.writeName]}</small>}
            </div>
          ))}
          <button type="submit" disabled={saving}>
            {saving ? 'Saving…' : 'Save'}
          </button>
        </form>
      )}
    </>
  );
}
