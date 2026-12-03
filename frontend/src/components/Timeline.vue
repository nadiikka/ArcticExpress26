<script setup>
import { computed } from 'vue'

const props = defineProps({ revenue: Object, precedents: Array, demo: Boolean })
const W = 1000, H = 240, PAD = 28

const weeks = computed(() => {
  const days = Object.entries(props.revenue || {}).sort(([a], [b]) => a.localeCompare(b))
  const out = []
  for (let i = 0; i < days.length; i += 7) {
    const chunk = days.slice(i, i + 7)
    out.push({ day: chunk[0][0], value: chunk.reduce((s, [, v]) => s + v, 0) })
  }
  return out
})

const t0 = computed(() => (weeks.value.length ? Date.parse(weeks.value[0].day) : 0))
const t1 = computed(() => (weeks.value.length ? Date.parse(weeks.value.at(-1).day) : 1))
const max = computed(() => Math.max(1, ...weeks.value.map((w) => w.value)) * 1.1)
const x = (day) => PAD + ((Date.parse(day) - t0.value) / Math.max(1, t1.value - t0.value)) * (W - PAD * 2)
const y = (v) => H - PAD - (v / max.value) * (H - PAD * 2)

const line = computed(() => weeks.value.map((w, i) => `${i ? 'L' : 'M'}${x(w.day).toFixed(1)} ${y(w.value).toFixed(1)}`).join(' '))
const area = computed(() => weeks.value.length ? `${line.value} L${x(weeks.value.at(-1).day)} ${H - PAD} L${x(weeks.value[0].day)} ${H - PAD}Z` : '')
const pins = computed(() => (props.precedents || []).filter((p) => Date.parse(p.date) >= t0.value)
  .map((p, i) => ({ ...p, px: x(p.date), lift: 18 + (i % 3) * 22 })))
const months = computed(() => {
  const out = []
  const start = new Date(t0.value)
  for (let d = new Date(start.getFullYear(), start.getMonth() + 1, 1); d.getTime() <= t1.value; d.setMonth(d.getMonth() + 3)) {
    out.push({ px: x(d.toISOString().slice(0, 10)), label: d.toLocaleString('en', { month: 'short', year: '2-digit' }) })
  }
  return out
})
const fmt = (v) => '€' + Math.round(v).toLocaleString('en')
</script>

<template>
  <figure class="timeline">
    <svg :viewBox="`0 0 ${W} ${H}`" role="img" aria-label="Your weekly revenue with competitors' pricing moves pinned on it">
      <line v-for="m in months" :key="m.label" :x1="m.px" :x2="m.px" :y1="PAD - 6" :y2="H - PAD" class="grid" />
      <text v-for="m in months" :key="'l' + m.label" :x="m.px" :y="H - 8" class="tick">{{ m.label }}</text>
      <path :d="area" class="area" />
      <path :d="line" class="line" />
      <g v-for="p in pins" :key="p.id" class="pin" :class="p.verdict">
        <line :x1="p.px" :x2="p.px" :y1="PAD + p.lift" :y2="H - PAD" />
        <circle :cx="p.px" :cy="PAD + p.lift" r="11" />
        <text :x="p.px" :y="PAD + p.lift + 4">{{ p.id }}</text>
        <title>{{ p.id }} · {{ p.company }}: {{ p.label }} ({{ p.tier }}) on {{ p.date }}, {{ p.verdict }}</title>
      </g>
      <text :x="W - PAD" :y="y(weeks.at(-1)?.value || 0) - 10" class="last">{{ fmt(weeks.at(-1)?.value || 0) }}/wk</text>
    </svg>
    <figcaption>
      <span><i class="sw rev" />your weekly revenue from CREEM<template v-if="demo"> (demo data)</template></span>
      <span><i class="sw nice" />nice move</span>
      <span><i class="sw naughty" />naughty move</span>
      <span><i class="sw too_recent" />too soon to judge</span>
    </figcaption>
  </figure>
</template>

<style scoped>
.timeline { margin: 0; }
svg { width: 100%; height: auto; display: block; overflow: visible; }
.grid { stroke: #ffffff14; }
.tick { fill: var(--frost); font-family: var(--mono); font-size: 12px; text-anchor: middle; }
.area { fill: #d6a6451c; }
.line { fill: none; stroke: var(--gold); stroke-width: 2.5; stroke-linejoin: round; stroke-dasharray: 3000; stroke-dashoffset: 3000; animation: draw 2.2s var(--ease) forwards .2s; }
@keyframes draw { to { stroke-dashoffset: 0; } }
.pin line { stroke: currentColor; stroke-width: 1.5; stroke-dasharray: 3 4; opacity: .7; }
.pin circle { fill: currentColor; stroke: var(--night); stroke-width: 3; }
.pin text { fill: var(--snow); font-family: var(--mono); font-size: 10px; text-anchor: middle; font-weight: 500; }
.pin { animation: drop .7s var(--ease) both; }
.pin.nice { color: #3f9a74; }
.pin.naughty { color: #d9473c; }
.pin.too_recent { color: #7d8ea3; }
@keyframes drop { from { transform: translateY(-24px); opacity: 0; } }
.last { fill: var(--gold-soft); font-family: var(--mono); font-size: 12px; text-anchor: end; }
figcaption { display: flex; flex-wrap: wrap; gap: 18px; font-size: 14px; color: var(--frost); margin-top: 10px; }
.sw { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; vertical-align: 0; }
.sw.rev { background: var(--gold); border-radius: 2px; height: 3px; width: 16px; vertical-align: 3px; }
.sw.nice { background: #3f9a74; }
.sw.naughty { background: #d9473c; }
.sw.too_recent { background: #7d8ea3; }
</style>
