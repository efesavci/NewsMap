import { useRef, useState } from 'react';
import axios from 'axios';
import { accountData } from '../accountData.mjs';
import './AccountSettings.css';

export default function AccountSettings({ name, preview, apiBase, signOut }) {
  const dialog = useRef(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const api = accountData(axios, apiBase, preview);

  function reset() {
    setConfirming(false);
    setError('');
  }

  async function run(action, form) {
    if (busy || preview) return;
    setBusy(action);
    setError('');
    try {
      if (action === 'delete') {
        const password = new FormData(form).get('password');
        form.reset();
        await api.remove(password);
        window.location.reload();
        return;
      }
      if (action === 'logout') {
        await signOut();
        return;
      }
      const blob = await api.download();
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = 'newsmap-account-' + new Date().toISOString().slice(0, 10) + '.json';
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch (err) {
      const status = err.response?.status;
      if (status === 401) setError('Your session expired. Reload and sign in again.');
      else if (action === 'delete' && status === 403) setError('Check your password. If this continues, reload and sign in again.');
      else if (action === 'delete') setError('Deletion could not be confirmed. Reload to check your account.');
      else setError(action === 'logout' ? 'Could not sign out. Please retry.' : 'Download failed. Please retry.');
    } finally {
      setBusy('');
    }
  }

  return <>
    <button className="account-trigger" aria-haspopup="dialog" onClick={() => dialog.current.showModal()}>
      <span>{preview ? 'Preview' : name}</span><b>Account</b>
    </button>
    <dialog ref={dialog} className="account-sheet" aria-labelledby="account-title"
      onClose={reset} onCancel={event => { if (busy) event.preventDefault(); }}>
      <header>
        <h2 id="account-title">Account settings</h2>
        <button disabled={!!busy} onClick={() => dialog.current.close()}>Close</button>
      </header>
      {preview ? <p>This archive preview has no live account. Data downloads and account deletion are available only when signed in to the live service.</p> :
        confirming ? <form onSubmit={event => { event.preventDefault(); run('delete', event.currentTarget); }}>
          <h3>Delete {name}’s account?</h3>
          <p>Your saved news, follows and preferences will be permanently deleted. You’ll be signed out on all devices. This cannot be undone.</p>
          <label>Current password
            <input name="password" type="password" autoComplete="current-password" required />
          </label>
          <footer>
            <button type="button" disabled={!!busy} onClick={reset}>Cancel</button>
            <button className="danger" disabled={!!busy}>{busy ? 'Deleting…' : 'Permanently delete account'}</button>
          </footer>
        </form> : <>
          <p>Signed in as <strong>{name}</strong></p>
          <h3>Your data</h3>
          <p>Download a private JSON copy of your profile, follows, saved news and activity.</p>
          <button disabled={!!busy} onClick={() => run('download')}>{busy === 'download' ? 'Preparing…' : 'Download my data'}</button>
          <footer>
            <button disabled={!!busy} onClick={() => run('logout')}>Sign out</button>
            <button className="danger" disabled={!!busy} onClick={() => { setError(''); setConfirming(true); }}>Delete account…</button>
          </footer>
        </>}
      {error && <p role="alert">{error}</p>}
    </dialog>
  </>;
}
