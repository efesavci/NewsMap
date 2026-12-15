import { defaults, save, clearDesk } from '../desk.mjs';
import { useRef, useState } from 'react';
import axios from 'axios';
import { accountData } from '../accountData.mjs';
import './AccountSettings.css';

export default function AccountSettings({ userId, apply, alerts, renamed, name, preview, apiBase, signOut }) {
  const [draft, setDraft] = useState(() => defaults(userId));
  const [notice, setNotice] = useState('');
  const dialog = useRef(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const api = accountData(axios, apiBase, preview);

  function reset() {
    setDraft(defaults(userId));
    setConfirming(false);
    setNotice('');
    setError('');
  }

  async function run(action, form) {
    if (busy || preview) return;
    setBusy(action);
    setNotice('');
    setError('');
    try {
      if (action === 'rename') {
        const displayName = new FormData(form).get('displayName').trim();
        if (displayName.length < 2) return setError('Use at least two characters.');
        const { data } = await axios.post(apiBase + '/api/auth/profile', { displayName });
        renamed(data);
        setNotice('Display name updated.');
        return;
      }
      if (action === 'delete') {
        const password = new FormData(form).get('password');
        form.reset();
        await api.remove(password);
        clearDesk(userId);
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
      else if (action === 'rename') setError('Could not update your name. Please try again.');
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
      onClose={event => {event.currentTarget.querySelector('form')?.reset(); reset();}} onCancel={event => { if (busy) event.preventDefault(); }}>
      <header>
        <h2 id="account-title">Account settings</h2>
        <button disabled={!!busy} onClick={() => dialog.current.close()}>Close</button>
      </header>
      {!preview && !confirming && <form key={name} onSubmit={event => {
        event.preventDefault();
        run('rename', event.currentTarget);
      }}>
        <label>Display name
          <input name="displayName" required minLength={2} maxLength={60} defaultValue={name} disabled={!!busy} />
        </label>
        <button type="submit" disabled={!!busy}>Update name</button>
        {notice && <span role="status">{notice}</span>}
      </form>}
      {!confirming && <section className="desk-defaults">
        <h3>On this device</h3>
        {[
          ['view','Start in',[['WORLD','World'],['RADAR','My Radar']]],
          ['map','Map style',[['3d','Globe'],['2d','Flat map']]],
          ['hours','Time window',[6,12,24,48].map(h => [h,h+' hours'])],
        ].map(([field,label,choices]) => <label key={field}>{label}
          <select value={draft[field]} disabled={!!busy} onChange={e =>
            setDraft({...draft,[field]:field === 'hours' ? Number(e.target.value) : e.target.value})}>
            {choices.map(([value,text]) => <option key={value} value={value}>{text}</option>)}
          </select>
        </label>)}
        <button disabled={!!busy} onClick={() => {
          if (!save(userId,'defaults',draft)) return setError('Browser storage unavailable. Settings were not saved.');
          apply(draft);
          dialog.current.close();
        }}>Save and apply</button>
        {!preview && <button disabled={!!busy} onClick={() => {dialog.current.close(); alerts();}}>Notification settings</button>}
      </section>}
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
