// @vitest-environment jsdom
// End-to-end test of the React frontend generated for examples/library.uml, run by tests/targets/react/test_react_examples.py
// (jsdom + Testing Library, against the generated API running in uvicorn).
import { afterEach, beforeAll, expect, test } from 'vitest';
import {
  ADMIN, choose, cleanup, clearCookies, fill, installFetch, open, screen, signIn, useBrowser, userEvent, waitFor, within,
} from './harness';

beforeAll(installFetch);
afterEach(cleanup);

test('pages require signing in, and the requested page is shown afterwards', async () => {
  open('/books');
  expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy();
  await fill(/^Username/, ADMIN.username);
  await fill(/^Password/, 'wrong password');
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  expect(await screen.findByText('Invalid username or password.')).toBeTruthy();
  await fill(/^Password/, ADMIN.password);
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  expect(await screen.findByRole('heading', { name: 'Books' })).toBeTruthy();
  expect(window.location.pathname).toBe('/books');
});

test('home page lists the models', async () => {
  open('/');
  expect(await screen.findByRole('heading', { name: 'Library' })).toBeTruthy();
  expect(screen.getByText('Catalogue and loans of a small library.')).toBeTruthy();
  expect(screen.getAllByRole('link', { name: 'Books' }).length).toBeGreaterThan(0);
});

test('create related objects, a book, edit it, list it and delete it', async () => {
  open('/publishers/new');
  await screen.findByRole('heading', { name: 'Add publisher' });
  await fill(/^Name/, 'Penguin');
  await fill(/^Address/, '{"city": "London"}');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('heading', { name: 'Penguin' })).toBeTruthy();
  expect(screen.getByText('The publisher was saved.')).toBeTruthy();
  expect(screen.getByText('{"city":"London"}')).toBeTruthy();
  cleanup();

  open('/authors/new');
  await screen.findByRole('heading', { name: 'Add author' });
  await fill(/^Full name/, 'Ursula K. Le Guin');
  await fill(/^Birth date/, '1929-10-21');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('heading', { name: 'Ursula K. Le Guin' })).toBeTruthy();
  cleanup();

  open('/books/new');
  await screen.findByRole('heading', { name: 'Add book' });
  await fill(/^Title/, 'The Dispossessed');
  await fill(/^ISBN/, '9780060512750');
  await fill(/^Price/, '12.50');
  await fill(/^Pages/, '387');
  await fill(/^Keywords/, '["sf", "utopia"]');
  const authors = (await screen.findByLabelText(/^Authors/)) as HTMLSelectElement;
  await waitFor(() => expect(within(authors).getByRole('option', { name: 'Ursula K. Le Guin' })).toBeTruthy());
  await userEvent.selectOptions(authors, 'Ursula K. Le Guin');
  const publisher = (await screen.findByLabelText(/^Publisher/)) as HTMLSelectElement;
  await waitFor(() => expect(within(publisher).getByRole('option', { name: 'Penguin' })).toBeTruthy());
  await userEvent.selectOptions(publisher, 'Penguin');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('heading', { name: 'The Dispossessed' })).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Ursula K. Le Guin' })).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Penguin' })).toBeTruthy();
  expect(screen.getByText('12.50')).toBeTruthy();
  const bookUrl = window.location.pathname;
  cleanup();

  // Edit: the form is filled with the current values.
  open(bookUrl + '/edit');
  await screen.findByRole('heading', { name: 'Edit The Dispossessed' });
  expect(((await screen.findByLabelText(/^ISBN/)) as HTMLInputElement).value).toBe('9780060512750');
  await waitFor(() => expect((screen.getByLabelText(/^Publisher/) as HTMLSelectElement).value).not.toBe(''));
  await fill(/^Title/, 'The Dispossessed (2nd ed.)');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('heading', { name: 'The Dispossessed (2nd ed.)' })).toBeTruthy();
  expect(screen.getByRole('link', { name: 'Penguin' })).toBeTruthy();  // relationships kept
  cleanup();

  // List page.
  open('/books');
  expect(await screen.findByRole('link', { name: 'The Dispossessed (2nd ed.)' })).toBeTruthy();
  expect(screen.getByText('9780060512750')).toBeTruthy();
  cleanup();

  // A copy with the enumeration default, then a loan referencing it: the copy can't be deleted (PROTECT).
  open('/copies/new');
  await screen.findByRole('heading', { name: 'Add copy' });
  expect(((await screen.findByLabelText(/^Status/)) as HTMLSelectElement).value).toBe('available');
  await fill(/^Barcode/, 'C-1');
  const book = (await screen.findByLabelText(/^Book/)) as HTMLSelectElement;
  await waitFor(() => expect(within(book).getByRole('option', { name: 'The Dispossessed (2nd ed.)' })).toBeTruthy());
  await userEvent.selectOptions(book, 'The Dispossessed (2nd ed.)');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('heading', { name: 'C-1' })).toBeTruthy();
  expect(screen.getByText('Available')).toBeTruthy();
  const copyUrl = window.location.pathname;
  cleanup();

  open('/members/new');
  await screen.findByRole('heading', { name: 'Add member' });
  await fill(/^Full name/, 'Bob');
  await fill(/^Card number/, 'M-1');
  expect(((await screen.findByLabelText(/^Active/)) as HTMLInputElement).checked).toBe(true);
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  await screen.findByRole('heading', { name: 'Bob' });
  cleanup();

  open('/loans/new');
  await screen.findByRole('heading', { name: 'Add loan' });
  await fill(/^Borrowed on/, '2024-01-01');
  await fill(/^Due on/, '2024-01-15');
  await choose(/^Member/, 'Bob');
  await choose(/^Copy/, 'C-1');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByRole('heading', { name: /^Loan #/ })).toBeTruthy();
  cleanup();

  open(copyUrl);
  await screen.findByRole('heading', { name: 'C-1' });
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }));
  expect(await screen.findByText(/cannot be deleted because other records reference it/)).toBeTruthy();
  cleanup();

  // Deleting a book cascades to its copies... but the copy is referenced by a loan: refused too.
  open(bookUrl);
  await screen.findByRole('heading', { name: 'The Dispossessed (2nd ed.)' });
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }));
  expect(await screen.findByText(/cannot be deleted/)).toBeTruthy();
}, 60000);

test('server validation errors are shown next to the fields', async () => {
  open('/books/new');
  await screen.findByRole('heading', { name: 'Add book' });
  await fill(/^Title/, 'Duplicate');
  await fill(/^ISBN/, '1234567890123');
  await fill(/^Price/, '1');
  const form = screen.getByRole('button', { name: 'Save' }).closest('form')!;
  form.noValidate = true;  // let the server validate
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  // No author selected: 'authors' requires at least one (1..* in the model). The message comes from the API.
  const authors = (await screen.findByLabelText(/^Authors/)).closest('.field')!;
  await waitFor(() => expect(authors.querySelector('.field-error')?.textContent).toBeTruthy());
  expect(screen.getByText('Please correct the errors below.')).toBeTruthy();
});

test('unknown pages', async () => {
  open('/nothing-here');
  expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeTruthy();
});


test('a viewer sees the data but no actions that change it', async () => {
  open('/admin/users/new');
  await screen.findByRole('heading', { name: 'Add user' });
  await fill(/^Username/, 'vera');
  await fill(/^Full name/, 'Vera Viewer');
  await userEvent.click(screen.getByRole('checkbox', { name: /^Viewer/ }));
  await fill(/^Password/, 'a long enough secret');
  await userEvent.click(screen.getByRole('button', { name: 'Save' }));
  expect(await screen.findByText('The user was saved.')).toBeTruthy();
  expect(await screen.findByRole('link', { name: 'vera' })).toBeTruthy();
  cleanup();

  useBrowser('vera');
  await signIn('/books', 'vera', 'a long enough secret');
  open('/books');
  expect(await screen.findByRole('link', { name: 'The Dispossessed (2nd ed.)' })).toBeTruthy();
  expect(screen.queryByRole('link', { name: /^Add/ })).toBeNull();
  expect(screen.queryByRole('link', { name: 'Users' })).toBeNull();
  cleanup();
  open('/books');
  await userEvent.click(await screen.findByRole('link', { name: 'The Dispossessed (2nd ed.)' }));
  await screen.findByRole('heading', { name: 'The Dispossessed (2nd ed.)' });
  expect(screen.queryByRole('link', { name: 'Edit' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Delete' })).toBeNull();
  cleanup();
  open('/books/new');
  expect(await screen.findByRole('heading', { name: 'Not allowed' })).toBeTruthy();
  cleanup();
  open('/admin/users');
  expect(await screen.findByRole('heading', { name: 'Not allowed' })).toBeTruthy();
  cleanup();

  // The session ends (here: the cookie is lost): the next request goes back to the sign-in page.
  open('/books');
  await screen.findByRole('link', { name: 'The Dispossessed (2nd ed.)' });
  clearCookies();
  await userEvent.click(screen.getByRole('link', { name: 'The Dispossessed (2nd ed.)' }));
  expect(await screen.findByText('Your session ended. Please sign in again.')).toBeTruthy();
  useBrowser('default');
}, 60000);

test('the audit log lists the changes', async () => {
  open('/admin/audit');
  await screen.findByRole('heading', { name: 'Audit log' });
  await waitFor(() => expect(screen.getAllByText('create').length).toBeGreaterThan(3));
  expect(screen.getAllByText('login').length).toBeGreaterThan(0);
  await fill(/^User$/, 'vera');
  await userEvent.click(screen.getByRole('button', { name: 'Filter' }));
  await waitFor(() => expect(screen.queryAllByText('create').length).toBe(0));
  expect(screen.getAllByText('login').length).toBeGreaterThan(0);
});

test('signing out', async () => {
  open('/');
  await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }));
  expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy();
  cleanup();
  open('/books');
  expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy();
});
