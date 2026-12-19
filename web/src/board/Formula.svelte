<script lang="ts">
  import katex from 'katex'
  let { source }: {source: string} = $props()
  function render(element: HTMLDivElement, text: string) {
    function update(value: string) {
      try {
        katex.render(value, element, {
          displayMode: true, throwOnError: true, trust: false, strict: 'error', maxExpand: 450, maxSize: 12
        })
      } catch {
        element.textContent = value
      }
    }
    update(text)
    return {update}
  }
</script>
<div use:render={source}></div>
<style>
  div {font-size:1.23em; overflow:auto; text-align:center; padding:.17em; overflow-wrap:anywhere}
  div :global(.katex-display) {margin:.25em 0}
</style>
