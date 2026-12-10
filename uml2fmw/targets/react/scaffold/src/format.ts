// Display of field values.
import type { FieldConfig, ObjectRef } from './config';

export const EMPTY = '—';

export function displayValue(field: FieldConfig, value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return EMPTY;
  }
  switch (field.type) {
    case 'boolean':
      return value ? 'Yes' : 'No';
    case 'enum':
      return field.options?.find((option) => option.value === value)?.label ?? String(value);
    case 'ref':
      return (value as ObjectRef).label;
    case 'refs':
      return (value as ObjectRef[]).map((ref) => ref.label).join(', ') || EMPTY;
    case 'json':
      return JSON.stringify(value);
    case 'datetime': {
      const date = new Date(String(value));
      return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
    }
    default:
      return String(value);
  }
}
