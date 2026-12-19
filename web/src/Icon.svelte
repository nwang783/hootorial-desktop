<script lang="ts" module>
  const paths = {
    quiz:'M8 4H5v17h14V4h-3M9 2h6v4H9zM8 11l1.5 1.5L12 10m2 1h2M8 16l1.5 1.5L12 15m2 1h2',
    flashcards:'M6 6L4 6a2 2 0 0 0-2 2v11h14v-2M7 4h15v12H7zM11 9h7m-7 3h4',
    diagram:'M4 19h16L12 4zM4 15h4v4M12 4v15',
    animation:'M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM10 8l6 4-6 4z',
    mail:'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM3 7l9 6 9-6',
    search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5',
    compose:'M13 5H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-7M10 14l1-4 8-8 3 3-8 8-4 1Z',
    folder:'M3 7V5a1 1 0 0 1 1-1h5l3 3h8a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z',
    folderOpen:'M3 17V6a2 2 0 0 1 2-2h4l3 3h7a2 2 0 0 1 2 2M4 19l2-8h16l-2 8a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2',
    share:'M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M12 15V3m-5 5 5-5 5 5',
    more:'M5 12h.1M12 12h.1M19 12h.1',
    hand:'M7 12V5a1.5 1.5 0 0 1 3 0v6-8a1.5 1.5 0 0 1 3 0v8-7a1.5 1.5 0 0 1 3 0v8-5a1.5 1.5 0 0 1 3 0v8a7 7 0 0 1-7 7c-3 0-5-2-6-4l-3-5a1.7 1.7 0 0 1 2.6-2.1L7 13Z',
    pause:'M7 5h3v14H7zM14 5h3v14h-3z',
    minus:'M5 12h14',
    audio:'M3 10v4M7.5 6v12M12 3v18m4.5-14v10M21 10v4',
    timer:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2',
    user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21v-1a7 5 0 0 1 7-5h2a7 5 0 0 1 7 5v1',
    trash:'M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7',
    info:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 11v5M12 8v.4',
    layers:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
    sliders:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
    lock:'M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2Zm1 0V7a5 5 0 0 1 10 0v3M12 14v3',
    pencil:'M15 5l4 4M4 16 17 3q2-2 4 0t0 4L8 20l-6 2z',
    micOff:'M9 5a3 3 0 0 1 6 0v6M9 9v3a3 3 0 0 0 5 2M5 11v1a7 7 0 0 0 12 5M19 13v-2M12 19v3M3 3l18 18',
    forward: "M4 12h16m-6-6 6 6-6 6",
    arrow: 'M4 12h16m-7-7 7 7-7 7',
    back: 'M20 12H4m7 7-7-7 7-7',
    up: 'M12 20V4m-7 7 7-7 7 7',
    down: 'm6 9 6 6 6-6',
    left: 'm15 6-6 6 6 6',
    right: 'm9 6 6 6-6 6',
    play: 'M7 5.7c0-1 .8-1.4 1.6-.9l10 6.3c.7.4.7 1.4 0 1.8l-10 6.3c-.8.5-1.6.1-1.6-.9Z',
    close: 'M6 6l12 12M18 6 6 18',
    plus: 'M12 4v16M4 12h16',
    check: 'M4 12l5 5L20 6',
    book: 'M12 6Q8 3 2 5v14q5-2 10 1 5-3 10-1V5q-6-2-10 1v14',
    cam: 'M4 6h10q2 0 2 2v8q0 2-2 2H4q-2 0-2-2V8q0-2 2-2Zm12 4 6-4v12l-6-4',
    float: 'M9 19H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h15a2 2 0 0 1 2 2v4M11 12h11v9H11zM5 6l3 3M5 9h3V6',
    screen: 'M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Zm8 14v3m-4 0h8',
    mic: 'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 11v1a7 7 0 0 0 14 0v-1m-7 8v3',
    muted: 'M11 5 6 9H3v6h3l5 4Zm5 5 5 5m0-5-5 5',
    speaker: 'M11 5 6 9H3v6h3l5 4ZM15 8a6 6 0 0 1 0 8M18 5a10 10 0 0 1 0 14',
    file: 'M6 2h8l5 5v13q0 2-2 2H6q-2 0-2-2V4q0-2 2-2Zm8 0v6h5M8 12h7m-7 4h5',
    upload: 'M12 16V3m-5 5 5-5 5 5M3 15v4q0 2 2 2h14q2 0 2-2v-4',
    paperclip: 'm9 12 7-7a3 3 0 0 1 4 4L9 20a5 5 0 0 1-7-7L13 2m3 6-9 9a1.5 1.5 0 0 1-2-2l4-4',
    pen: 'm4 15 12-12q1-1 2 0l3 3q1 1 0 2L9 20l-6 1Zm10-10 5 5M4 15l5 5',
    expand: 'M8 4H4v4m12-4h4v4M4 16v4h4m12-4v4h-4',
    collapse: 'M4 8h4V4m8 0v4h4M4 16h4v4m8 0v-4h4',
    clear: 'M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7',
    refresh: 'M4 5v6h6M4 11a8 8 0 1 1 1 6',
    history: 'M4 5h16q2 0 2 2v9q0 2-2 2H9l-6 4v-4q-1 0-1-2V7q0-2 2-2Zm3 5h10M7 14h6',
    image: 'M4 3h16q1 0 1 1v16q0 1-1 1H4q-1 0-1-1V4q0-1 1-1Zm-1 14 5-5 4 4 4-5 5 6M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0',
    stop: 'M5 5h14v14H5z',
    logout: 'M11 4H4v16h7m-1-8h11l-5-5m5 5-5 5',
    sidebar: 'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2Zm4 0v16',
    eye:'M2 12q10-16 20 0-10 16-20 0ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    eraser: 'M5 20l-3-3a2 2 0 0 1 0-3L14 2a2 2 0 0 1 3 0l5 5a2 2 0 0 1 0 3L12 20H5ZM7 9l9 7m-4 4h10'
  }
</script>

<script lang="ts">
  let { name, size = 19 }: { name: keyof typeof paths; size?: number } = $props()
</script>

<svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width={name === "more" ? 3.4 : 1.75} stroke-linecap="round" stroke-linejoin="round">
  <path d={paths[name]} fill={name === 'stop' ? 'currentColor' : 'none'}/>
</svg>
