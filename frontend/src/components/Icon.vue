<script setup>
defineProps({
  name: { type: String, default: 'arrow' },
  size: { type: [Number, String], default: 20 },
})
const paths = {
  brand:
    'M12 3a9 9 0 0 1 9 9M12 21a9 9 0 0 1-9-9M4.2 7.5A9 9 0 0 1 16.5 4.2M19.8 16.5a9 9 0 0 1-12.3 3.3M7.5 4.2l4.5 7.8m4.5-7.8L12 12m9 0h-9m4.5 7.8L12 12m-4.5 7.8L12 12m-9 0h9',
  search: 'm21 21-4.5-4.5M19 10.5a8.5 8.5 0 1 1-17 0 8.5 8.5 0 0 1 17 0',
  arrow: 'M5 12h14m-6-6 6 6-6 6',
  chevron: 'm9 5 7 7-7 7',
  back: 'M19 12H5m6-6-6 6 6 6',
  external: 'M14 3h7v7m0-7L10 14M10 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5',
  plus: 'M12 5v14m-7-7h14',
  close: 'm6 6 12 12M6 18 18 6',
  menu: 'M4 7h16M4 12h16M4 17h16',
  rss: 'M4 11a9 9 0 0 1 9 9M4 4a16 16 0 0 1 16 16M4 19h.01',
  web: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M3 12h18M12 3c4 4 4 14 0 18-4-4-4-14 0-18',
  dynamic: 'm13 2-9 12h7l-1 8 10-13h-7l1-7',
  api: 'm8 6-6 6 6 6m8-12 6 6-6 6M14 3l-4 18',
  topic: 'M20 13 13 20a2 2 0 0 1-3 0l-8-8V3h9l9 7a2 2 0 0 1 0 3M7 7h.01',
  sparkle: 'm12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2',
  check: 'm5 12 4 4L19 6',
  trash: 'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
  alert: 'M12 8v5m0 4h.01M10 3 1 19a1 1 0 0 0 1 2h20a1 1 0 0 0 1-2L14 3a2 2 0 0 0-4 0',
  inbox: 'M4 4h16l2 12v4H2v-4L4 4M2 15h6l2 3h4l2-3h6',
  play: 'm9 5 11 7-11 7V5',
}
</script>
<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="name === 'brand' ? 1.8 : 1.65"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path :d="paths[name] || paths.arrow" />
  </svg>
</template>
