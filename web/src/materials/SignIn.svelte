<script lang="ts">
  import { signIn } from './index'

  let { onDone, google }: { google?:()=>void; onDone: () => void } = $props()
  let email = $state('')
  let password = $state('')
  let busy = $state(false)
  let register = $state(false)
  let error = $state('')

  async function submit() {
    if (busy) return
    busy = true
    error = ''
    try {
      await signIn(register ? 'register' : 'login', email.trim(), password)
      onDone()
    } catch (err) {
      error = err instanceof Error ? err.message : 'Cannot sign in. Try again.'
    } finally {
      password = ''
      busy = false
    }
  }
</script>

<form onsubmit={event => { event.preventDefault(); void submit() }}>
  <fieldset disabled={busy}>
    <label>Email
      <input type="email" autocomplete="off" required maxlength="254" placeholder="you@example.com" bind:value={email}/>
    </label>
    <label>Password
      <input type="password" required minlength="6" maxlength="128" placeholder={register?"At least 6 characters":""}
        autocomplete="off" bind:value={password}/>
    </label>
    {#if error}<p role="alert">{error}</p>{/if}
    <button class="primary">{busy ? 'Signing in…' : register ? 'Create account' : 'Sign in'}</button>
    {#if google}<button type="button" class="secondary" onclick={google}>Continue with Google</button>{/if}
    <button type="button" class="switch" onclick={() => { register = !register; error = ''; password = '' }}>
      {register ? 'Sign in to an existing account' : 'Create account'}
    </button>
  </fieldset>
</form>

<style>
  fieldset { display: grid; gap: 12px; min-width: 0; margin: 0; padding: 0; border: 0; }
  label { display: grid; gap: 7px; font-size: 14px; font-weight: 550; }
  input { padding: 11px 12px; min-width: 0; font: 400 15px var(--sans); background: #ffffff85;
    color: var(--ink); border: 1px solid var(--line); border-radius: 9px; }
  .primary { margin-top: 4px; }
  input:focus-visible {outline:none; border-color:#879990}
  .switch { justify-self: center; font-size: 14px; color: var(--blue); padding: 3px; }
  .switch:hover { text-decoration: underline; }
  [role='alert'] { color: var(--red); }
</style>