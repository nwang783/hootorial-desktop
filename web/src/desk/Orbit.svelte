<script lang="ts">
  let { motion = false }: {motion?: boolean} = $props()
</script>

<svg class:motion aria-hidden="true" viewBox="-50 -50 100 100" fill="none">
  {#if !motion}<circle r="39" stroke="currentColor" stroke-width=".8" opacity=".34"/>{/if}
  {#each [0,60,120] as angle, i}
    <g transform={'rotate(' + angle + ')'}>
      <g class="plane" style:animation-delay={-i*2+'s'}>
        <ellipse rx="41" ry="41" stroke={i===1 && motion?'#a07439':'currentColor'}
          stroke-width={motion ? 1.1 : .65} vector-effect="non-scaling-stroke" opacity=".85"/>
      </g>
    </g>
  {/each}
  {#if motion}
    <circle r="7" fill="#b57e37"/>
    <circle r="3" cx="-1" cy="-2" fill="#e5c585"/>
  {:else}
    <path fill="#a67430" d="M0-13Q1-1 13 0Q1 1 0 13Q-1 1-13 0Q-1-1 0-13Z"/>
  {/if}
</svg>
<style>
  svg {display:block; width:100%; height:100%; overflow:visible}
  .plane {transform-origin:center; transform-box:fill-box; transform:scaleX(.39)}
  @media (prefers-reduced-motion:no-preference) {
    .motion .plane {animation:precess 6s linear infinite}
  }
  /* Each circle tilts through edge-on, offset by a third of a revolution. */
  @keyframes precess {
    0%,100% {transform:rotate(-18deg) scaleX(.47)}
    12.5% {transform:rotate(-13deg) scaleX(.64)}
    25% {transform:rotate(0deg) scaleX(.47)}
    37.5% {transform:rotate(13deg) scaleX(.04)}
    50% {transform:rotate(18deg) scaleX(-.43)}
    62.5% {transform:rotate(13deg) scaleX(-.64)}
    75% {transform:rotate(0deg) scaleX(-.43)}
    87.5% {transform:rotate(-13deg) scaleX(.04)}
  }
</style>
