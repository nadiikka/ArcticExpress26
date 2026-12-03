<script setup>
// The market as swim lanes: one lane per competitor, one dot per move, ringed by its outcome.
import { computed } from 'vue'

const props = defineProps({ moves: Array, companies: Array, today: String, selected: String })
const emit = defineEmits(['select'])

const W = 1000, LEFT = 150, LANE = 46, TOP = 30
const day = (s) => new Date((s.length === 7 ? `${s}-15` : s.slice(0, 10)) + 'T00:00:00Z').getTime()
const span = computed(() => {
  const end = day(props.today)
  const starts = props.moves.map((m) => day(m.date))
  const start = Math.min(end - 400 * 864e5, ...starts)
  return { start, end }
})
const x = (s) => LEFT + ((day(s) - span.value.start) / (span.value.end - span.value.start || 1)) * (W - LEFT - 20)
const height = computed(() => TOP + props.companies.length * LANE + 10)
const ticks = computed(() => {
  const out = []
  const d = new Date(span.value.start)
  d.setUTCDate(1)
  d.setUTCMonth(d.getUTCMonth() + 1)
  while (d.getTime() <= span.value.end) {
    if (d.getUTCMonth() % 3 === 0) {
      const iso = d.toISOString().slice(0, 10)
      out.push({ x: x(iso), label: d.toLocaleDateString('en', { month: 'short', year: '2-digit', timeZone: 'UTC' }) })
    }
    d.setUTCMonth(d.getUTCMonth() + 1)
  }
  return out
})
const dots = computed(() => {
  const lanes = Object.fromEntries(props.companies.map((c, i) => [c, i]))
  const placed = []
  return props.moves.filter((m) => m.company in lanes).map((m) => {
    const cx = x(m.date)
    const lane = lanes[m.company]
    // nudge dots that would overlap in the same lane
    const near = placed.filter((p) => p.lane === lane && Math.abs(p.cx - cx) < 14).length
    placed.push({ lane, cx })
    return { ...m, cx, cy: TOP + lane * LANE + LANE / 2 + (near % 2 ? -9 : near ? 9 : 0) }
  })
})
const ring = (o) => ({ held: '#257de0', grew: '#257de0', reversed: '#f47230', stalled: '#f47230' }[o] || '#a8a8a8')
</script>

<template>
  <svg class="timeline" :viewBox="`0 0 ${W} ${height}`" role="img" aria-label="Competitors' moves over time">
    <g v-for="t in ticks" :key="t.x">
      <line :x1="t.x" :x2="t.x" :y1="TOP - 8" :y2="height - 6" class="tick" />
      <text :x="t.x" :y="TOP - 14" class="tick-label" text-anchor="middle">{{ t.label }}</text>
    </g>
    <g v-for="(c, i) in companies" :key="c">
      <line :x1="LEFT" :x2="W - 10" :y1="TOP + i * LANE + LANE / 2" :y2="TOP + i * LANE + LANE / 2" class="lane" />
      <text x="0" :y="TOP + i * LANE + LANE / 2 + 5" class="lane-label">{{ c }}</text>
    </g>
    <g v-for="m in dots" :key="m.id" class="dot" :class="{ on: selected === m.id }" tabindex="0"
       @click="emit('select', m.id)" @keydown.enter="emit('select', m.id)">
      <title>{{ m.id }} · {{ m.date }} · {{ m.title }} ({{ m.outcome_label }})</title>
      <circle :cx="m.cx" :cy="m.cy" r="11" fill="none" :stroke="ring(m.outcome)" stroke-width="2.5"
              :stroke-dasharray="['unclear', 'too_recent'].includes(m.outcome) ? '3 3' : 'none'" />
      <circle :cx="m.cx" :cy="m.cy" r="6.5" :fill="`var(--k-${m.kind})`" />
    </g>
  </svg>
</template>

<style scoped>
.timeline { width: 100%; height: auto; display: block; overflow: visible; }
.tick { stroke: #0000001a; stroke-dasharray: 2 4; }
.tick-label { font-family: var(--mono); font-size: 12px; fill: var(--ink-soft); }
.lane { stroke: #00000024; }
.lane-label { font-family: var(--body); font-weight: 600; font-size: 14px; fill: var(--ink); }
.dot { cursor: pointer; transition: transform .2s var(--ease); transform-box: fill-box; transform-origin: center; outline: none; }
.dot:hover, .dot:focus-visible, .dot.on { transform: scale(1.35); }
.dot.on circle:first-child { stroke-width: 3.5; }
</style>
