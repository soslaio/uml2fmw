// @vitest-environment jsdom
// End-to-end test of the React frontend generated for examples/hr_payroll.uml, run by tests/targets/react/test_react_examples.py.
import { afterEach, beforeAll, expect, test } from 'vitest';
import { choose, cleanup, fill, installFetch, open, screen, signIn, userEvent, waitFor } from './harness';

beforeAll(async () => {
  installFetch();
  await signIn();
});
afterEach(cleanup);

test('text primary key, self reference and contracts', async () => {
  open('/departments/new');
  await fill(/^Name/, 'Engineering');
  await userEvent.click(await screen.findByRole('button', { name: 'Save' }));
  await screen.findByRole('heading', { name: 'Engineering' });
  cleanup();

  open('/employees/new');
  await screen.findByRole('heading', { name: 'Add employee' });
  await fill(/^Employee number/, 'E0042');
  await fill(/^Full name/, 'Grace Hopper');
  await fill(/^Email/, 'grace@example.com');
  await fill(/^Hire date/, '2020-01-06');
  await choose(/^Department/, 'Engineering');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  await screen.findByRole('heading', { name: 'Grace Hopper' });
  expect(window.location.pathname).toBe('/employees/E0042');
  cleanup();

  open('/employees/new');
  await fill(/^Employee number/, 'E0043');
  await fill(/^Full name/, 'Ada Lovelace');
  await fill(/^Email/, 'ada@example.com');
  await fill(/^Hire date/, '2021-02-01');
  await choose(/^Department/, 'Engineering');
  await choose(/^Manager/, 'Grace Hopper');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  await screen.findByRole('heading', { name: 'Ada Lovelace' });
  expect(screen.getByRole('link', { name: 'Grace Hopper' }).getAttribute('href')).toBe('/employees/E0042');
  cleanup();

  // Editing: the primary key is shown but can't be changed.
  open('/employees/E0043/edit');
  await screen.findByRole('heading', { name: 'Edit Ada Lovelace' });
  expect(((await screen.findByLabelText(/^Employee number/)) as HTMLInputElement).disabled).toBe(true);
  await waitFor(() => expect((screen.getByLabelText(/^Manager/) as HTMLSelectElement).value).toBe('E0042'));
  await fill(/^Full name/, 'Augusta Ada King');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  await screen.findByRole('heading', { name: 'Augusta Ada King' });
  cleanup();

  open('/contracts/new');
  await screen.findByRole('heading', { name: 'Add contract' });
  await choose(/^Type/, 'Fixed term');
  await fill(/^Start date/, '2024-01-01');
  await fill(/^Salary/, '5000.00');
  await choose(/^Employee/, 'Augusta Ada King');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('heading', { name: /^Contract #/ })).toBeTruthy();
  expect(screen.getByText('Fixed term')).toBeTruthy();
  expect(screen.getByText('40')).toBeTruthy();  // weekly hours default
  cleanup();

  // Grace manages Ada: deleting Grace sets Ada's manager to null (0..1 -> SET NULL).
  open('/employees/E0042');
  await screen.findByRole('heading', { name: 'Grace Hopper' });
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }));
  await screen.findByText('The employee was deleted.');
  cleanup();
  open('/employees/E0043');
  await screen.findByRole('heading', { name: 'Augusta Ada King' });
  const manager = screen.getByText('Manager').nextElementSibling!;
  expect(manager.textContent).toBe('—');
}, 60000);
