<script lang="ts">
  import { marked } from 'marked'
  import DOMPurify from 'dompurify'
  let {text}:{text:string}=$props()

  function render(value:string) {
    // Tutor output is untrusted. No links, image fetches, custom attributes or controls.
    const html=marked.parse(value,{async:false, gfm:true, silent:true})
    return DOMPurify.sanitize(html,{
      ALLOWED_TAGS:['p','br','strong','em','del','ul','ol','li','blockquote','pre','code','hr',
        'h1','h2','h3','h4','h5','h6','table','thead','tbody','tr','th','td'],
      ALLOWED_ATTR:[], ALLOW_ARIA_ATTR:false, ALLOW_DATA_ATTR:false
    })
  }
</script>

<div class="hoot">{@html render(text)}</div>
<style>
  .hoot {font:400 18px/1.5 var(--serif); color:var(--ink); overflow-wrap:anywhere; flex:none}
  .hoot :global(p) {color:inherit;line-height:inherit}
  .hoot :global(ul),.hoot :global(ol) {margin:0; padding-inline-start:1.2em}
  .hoot :global(li+li) {margin-top:.45em}
  .hoot :global(li::marker) {color:var(--green)}
  .hoot :global(blockquote) {border-left:2px solid var(--green); margin:0; padding-left:.75em}
  .hoot :global(:is(h1,h2,h3,h4,h5,h6)) {font:600 1.1em/1.3 var(--serif); letter-spacing:-.01em; margin:0}
  .hoot :global(code) {font: .82em/1.5 ui-monospace,monospace; background:#233d3110; border-radius:4px; padding:1px 3px}
  .hoot :global(pre),.hoot :global(table) {display:block; margin:0; overflow:auto}
  .hoot :global(th),.hoot :global(td) {padding:.25em; border-bottom:1px solid var(--line)}
  .hoot :global(> * + *) {margin-top:.7em}
</style>
