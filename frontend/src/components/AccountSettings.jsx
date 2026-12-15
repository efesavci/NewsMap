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
      if (action === 'password' || action === 'logout-all') {
        let body = {};
        if (action === 'password') {
          const values = new FormData(form);
          const newPassword = values.get('newPassword');
          if (newPassword !== values.get('repeatPassword')) return setError('The two new passwords must match.');
          if (new TextEncoder().encode(newPassword).length > 72) return setError('The new password exceeds 72 UTF-8 bytes.');
          body = {currentPassword: values.get('currentPassword'), newPassword};
          form.reset();
        }
        const response = await axios.post(apiBase + '/api/auth/' + action, body);
        if (response.status !== 204) throw new Error('Unconfirmed session change');
        window.location.reload();
        return;
      }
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
      else if (action === 'password') setError(status === 403 ? 'Check your current password or sign in again.' :
        status === 400 ? 'Choose a different password of at least 10 characters.' : 'Password change unconfirmed. Sign in again to check.');
      else if (action === 'logout-all') setError('Sign-out could not be confirmed. Try again.');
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
      onClose={event => {event.currentTarget.querySelectorAll('form').forEach(form => form.reset()); reset();}} onCancel={event => { if (busy) event.preventDefault(); }}>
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
          <h3>Security</h3>
          <details className="account-security">
            <summary>Change password</summary>
            <form onSubmit={event => {event.preventDefault();run('password',event.currentTarget);}}>
              <label>Current password<input type="password" autoComplete="current-password" name="currentPassword" required /></label>
              <label>New password<input type="password" autoComplete="new-password" name="newPassword" required minLength={10} maxLength={72} /></label>
              <label>Repeat new password<input type="password" autoComplete="new-password" name="repeatPassword" required minLength={10} maxLength={72} /></label>
              <p>Use at least 10 characters. Changing your password signs you out on all devices.</p>
              <button disabled={!!busy}>Change password and sign out</button>
            </form>
          </details>
          <button disabled={!!busy} onClick={() => run('logout-all')}>Sign out everywhere</button>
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
