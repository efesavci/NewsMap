export function accountData(client, base, preview) {
  function requireLive() {
    if (preview) throw new Error('Account actions are unavailable in preview');
  }
  return {
    async download() {
      requireLive();
      const { data } = await client.get(base + '/api/account/export', { responseType: 'text' });
      // Validate without reserializing potentially large numeric IDs.
      if (JSON.parse(data)?.format !== 'newsmap-account-export-v1') throw new Error('Unexpected export');
      return new Blob([data], { type: 'application/json' });
    },
    async remove(password) {
      requireLive();
      if (!password) throw new Error('Password required');
      const response = await client.delete(base + '/api/account', { data: { password } });
      if (response.status !== 204) throw new Error('Deletion unconfirmed');
    },
  };
}
