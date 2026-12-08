// Types of the model configuration generated from the UML model (src/generated/models.ts).
import { MODELS } from './generated/models';

export type FieldType =
  | 'string' | 'text' | 'email' | 'url' | 'uuid' | 'duration' | 'binary'
  | 'integer' | 'number' | 'decimal' | 'boolean'
  | 'date' | 'datetime' | 'time' | 'json'
  | 'enum' | 'ref' | 'refs';

export interface Option {
  value: string;
  label: string;
}

export interface FieldConfig {
  /** Attribute in the API responses ('publisher' for relationships). */
  name: string;
  /** Attribute sent to the API ('publisher_id', 'author_ids' for relationships). */
  writeName: string;
  label: string;
  type: FieldType;
  required: boolean;
  nullable: boolean;
  readOnly: boolean;
  primaryKey: boolean;
  /** Shown in the list page. */
  listed: boolean;
  helpText?: string;
  maxLength?: number;
  options?: Option[];
  /** Key of the related model (relationships). */
  target?: string;
  step?: string;
  default?: unknown;
}

export interface ModelConfig {
  /** Used in the URLs of the pages and of the API. */
  key: string;
  name: string;
  label: string;
  labelPlural: string;
  endpoint: string;
  primaryKey: string;
  primaryKeyType: 'number' | 'string';
  /** Field used to represent the objects (null: '<Model> #<pk>'). */
  labelField: string | null;
  /** Listed in the navigation menu. */
  menu: boolean;
  description: string;
  fields: FieldConfig[];
}

export interface ObjectRef {
  pk: number | string;
  label: string;
}

export type Row = Record<string, unknown>;

export function findModel(key: string | undefined): ModelConfig | undefined {
  return MODELS.find((model) => model.key === key);
}

export function primaryKeyOf(model: ModelConfig, row: Row): string {
  return String(row[model.primaryKey]);
}

export function objectLabel(model: ModelConfig, row: Row): string {
  const value = model.labelField ? row[model.labelField] : null;
  return value === null || value === undefined || value === ''
    ? `${model.label} #${primaryKeyOf(model, row)}`
    : String(value);
}

export { MODELS };
