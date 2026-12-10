import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { ApiError, errorMessage, request } from '../api';

export default function PasswordPage() {
  const navigate = useNavigate();
  const [current, setCurrent] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError('');
    setFieldErrors({});
    if (password !== confirmation) {
      setFieldErrors({ confirmation: 'The passwords don\'t match.' });
      return;
    }
    try {
      await request<void>('/api/auth/password', {
        method: 'POST',
        body: JSON.stringify({ current_password: current, new_password: password }),
      });
      navigate('/', { state: { message: 'Your password was changed. Your other sessions were signed out.' } });
    } catch (reason) {
      setError(errorMessage(reason));
      if (reason instanceof ApiError) {
        setFieldErrors(reason.fieldErrors);
      }
    }
  }

  return (
    <>
      <h1>Change password</h1>
      {error && <p className="message error">{error}</p>}
      <form onSubmit={submit}>
        <div className="field">
          <label htmlFor="current-password">Current password</label>
          <input id="current-password" type="password" autoComplete="current-password" required value={current}
                 onChange={(event) => setCurrent(event.target.value)} />
          {fieldErrors.current_password && <small className="field-error">{fieldErrors.current_password}</small>}
        </div>
        <div className="field">
          <label htmlFor="new-password">New password</label>
          <input id="new-password" type="password" autoComplete="new-password" required value={password}
                 onChange={(event) => setPassword(event.target.value)} />
          <small className="help">At least 10 characters; avoid common passwords.</small>
          {fieldErrors.new_password && <small className="field-error">{fieldErrors.new_password}</small>}
        </div>
        <div className="field">
          <label htmlFor="confirmation">New password (again)</label>
          <input id="confirmation" type="password" autoComplete="new-password" required value={confirmation}
                 onChange={(event) => setConfirmation(event.target.value)} />
          {fieldErrors.confirmation && <small className="field-error">{fieldErrors.confirmation}</small>}
        </div>
        <button type="submit">Change password</button>
      </form>
    </>
  );
}
