// Shared setup of the end-to-end tests: fetch with cookie jars (one per simulated browser) against the
// generated API started by tests/targets/react/test_react_examples.py, and helpers to render the application and sign in.
import { cleanup, configure, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createElement } from 'react';
import { expect } from 'vitest';
import App from '../src/App';

// Generous timeouts: the servers may be slow on their first requests (JIT) or on a busy machine.
configure({ asyncUtilTimeout: 10000 });

export const SERVER = process.env.E2E_SERVER ?? 'http://127.0.0.1:8000';
export const ADMIN = { username: process.env.E2E_ADMIN ?? 'admin', password: process.env.E2E_PASSWORD ?? '' };

const jars: Record<string, Map<string, string>> = { default: new Map() };
let current = 'default';

/** Switch to another simulated browser (cookie jar). */
export function useBrowser(name: string) {
  jars[name] ??= new Map();
  current = name;
}

export function clearCookies() {
  jars[current].clear();
}

export function installFetch() {
  const nodeFetch = globalThis.fetch;
  globalThis.fetch = (async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const jar = jars[current];
    const headers = new Headers(init.headers);
    if (jar.size) {
      headers.set('Cookie', [...jar].map(([name, value]) => `${name}=${value}`).join('; '));
    }
    const response = await nodeFetch(new URL(String(input), SERVER), { ...init, headers });
    for (const cookie of response.headers.getSetCookie()) {
      const [pair, ...attributes] = cookie.split(';');
      const [name, ...rest] = pair.split('=');
      const expired = attributes.some((a) => /max-age=0|expires=thu, 01 jan 1970/i.test(a.trim()));
      if (expired || rest.join('=') === '' || rest.join('=') === '""') {
        jar.delete(name.trim());
      } else {
        jar.set(name.trim(), rest.join('='));
      }
    }
    return response;
  }) as typeof fetch;
  window.confirm = () => true;
}

export function open(path: string) {
  window.history.pushState({}, '', path);
  return render(createElement(App));
}

export async function fill(label: RegExp, value: string) {
  const input = await screen.findByLabelText(label);
  await userEvent.clear(input);
  // '{' and '[' have a special meaning for user-event.
  await userEvent.type(input, value.replace(/[{[]/g, (c) => c + c));
}

export async function choose(label: RegExp, option: string) {
  const select = (await screen.findByLabelText(label)) as HTMLSelectElement;
  await waitFor(() => expect(within(select).getByRole('option', { name: option })).toBeTruthy());
  await userEvent.selectOptions(select, option);
}

/** Open ``path`` and sign in when the application asks for it. */
export async function signIn(path = '/', username = ADMIN.username, password = ADMIN.password) {
  open(path);
  await screen.findByRole('heading', { name: 'Sign in' });
  await fill(/^Username/, username);
  await fill(/^Password/, password);
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  await waitFor(() => expect(screen.queryByRole('heading', { name: 'Sign in' })).toBeNull());
  cleanup();
}

export { cleanup, screen, userEvent, waitFor, within };
