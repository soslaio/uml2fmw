import type { FieldConfig, Option } from '../config';

/** Value of an input while editing: text, checkbox state or selected keys. */
export type FormValue = string | boolean | string[];

interface Props {
  field: FieldConfig;
  value: FormValue;
  options: Option[];
  disabled?: boolean;
  onChange: (value: FormValue) => void;
}

const INPUT_TYPES: Partial<Record<FieldConfig['type'], string>> = {
  email: 'email',
  url: 'url',
  integer: 'number',
  number: 'number',
  decimal: 'number',
  date: 'date',
  datetime: 'datetime-local',
  time: 'time',
};

/** Input for a field, chosen from its type. */
export default function FieldInput({ field, value, options, disabled = false, onChange }: Props) {
  const id = `field-${field.writeName}`;
  const required = field.required && !disabled;

  if (field.type === 'boolean') {
    return (
      <input id={id} type="checkbox" checked={value === true} disabled={disabled}
             onChange={(event) => onChange(event.target.checked)} />
    );
  }
  if (field.type === 'enum' || field.type === 'ref') {
    return (
      <select id={id} value={String(value)} required={required} disabled={disabled}
              onChange={(event) => onChange(event.target.value)}>
        <option value="">{field.required ? 'Select…' : '—'}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }
  if (field.type === 'refs') {
    return (
      <select id={id} multiple value={value as string[]} required={required} disabled={disabled}
              size={Math.min(8, Math.max(3, options.length))}
              onChange={(event) => onChange(Array.from(event.target.selectedOptions, (option) => option.value))}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    );
  }
  if (field.type === 'text' || field.type === 'json') {
    return (
      <textarea id={id} value={String(value)} required={required} disabled={disabled} rows={field.type === 'json' ? 4 : 6}
                className={field.type === 'json' ? 'code' : undefined}
                onChange={(event) => onChange(event.target.value)} />
    );
  }
  const step = field.type === 'integer' ? '1' : field.type === 'number' ? 'any' : field.type === 'time' ? '1' : field.step;
  return (
    <input id={id} type={INPUT_TYPES[field.type] ?? 'text'} value={String(value)} required={required}
           disabled={disabled} maxLength={field.maxLength} step={step}
           onChange={(event) => onChange(event.target.value)} />
  );
}
