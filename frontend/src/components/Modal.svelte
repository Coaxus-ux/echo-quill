<script>
  // A <dialog> shown while app.dialog (or app.detail) says so.
  let { open, onclose, children, side = false, label } = $props();
  let dlg;
  $effect(() => {
    if (open && !dlg.open) dlg.showModal();
    else if (!open && dlg.open) dlg.close();
  });
</script>

<dialog bind:this={dlg} class:side aria-label={label} {onclose}
  onclick={(e) => { if (e.target === dlg) dlg.close(); }}>
  {#if open}{@render children()}{/if}
</dialog>

<style>
  dialog.side {
    margin: 0 0 0 auto; height: 100vh; max-height: 100vh; width: min(560px, 100vw); max-width: 100vw;
    border-radius: 0; border-width: 0 0 0 1px; box-shadow: -12px 0 32px rgb(0 0 0 / .12);
  }
</style>
