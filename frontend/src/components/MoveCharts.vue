<script setup>
// Two charts of the moves: who moved and what followed (stacked bars), and when (columns per quarter).
// Every value is also in the table view; the tooltip only adds to what's on screen.
import { computed, reactive, ref } from 'vue'

const props = defineProps({ moves: Array, companies: Array })

const OUTCOMES = [
  { key: 'good', label: 'Held or grew', test: (o) => ['held', 'grew'].includes(o) },
  { key: 'bad', label: 'Reversed or stalled', test: (o) => ['reversed', 'stalled'].includes(o) },
  { key: 'open', label: 'Unclear or too recent', test: () => true },
]
const bucket = (o) => OUTCOMES.find((b) => b.test(o)).key

// Chart 1: moves per competitor, split by what followed
const W = 560
const LABEL = 150
const ROW = 36
const BAR = 16
const byCompany = computed(() => {
  const rows = props.companies.map((name) => {
    const own = props.moves.filter((m) => m.company === name)
    const counts = Object.fromEntries(OUTCOMES.map((b) => [b.key, 0]))
    own.forEach((m) => { counts[bucket(m.outcome)] += 1 })
    return { name, total: own.length, counts }
  })
  return rows.sort((a, b) => b.total - a.total)
})
const maxTotal = computed(() => Math.max(1, ...byCompany.value.map((r) => r.total)))
const unit = computed(() => (W - LABEL - 40) / maxTotal.value)
const companyH = computed(() => byCompany.value.length * ROW + 8)

function segments(row, i) {
  const y = i * ROW + (ROW - BAR) / 2
  let x = LABEL
  const parts = OUTCOMES.filter((b) => row.counts[b.key] > 0)
  return parts.map((b, j) => {
    const w = row.counts[b.key] * unit.value
    const last = j === parts.length - 1
    const seg = { key: b.key, label: b.label, n: row.counts[b.key], d: rectPath(x, y, Math.max(w - (last ? 0 : 2), 1), BAR, last ? 4 : 0) }
    x += w
    return seg
  })
}
// A bar grows from a square baseline to a 4px rounded data-end
function rectPath(x, y, w, h, r) {
  r = Math.min(r, w / 2, h / 2)
  return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`
}

// Chart 2: moves per quarter, every quarter from the first move to the last
const H = 190
const PAD = { top: 22, bottom: 28, left: 30, right: 8 }
const quarters = computed(() => {
  const keys = props.moves.map((m) => {
    const [y, mo] = m.date.split('-').map(Number)
    return y * 4 + Math.floor(((mo || 1) - 1) / 3)
  })
  if (!keys.length) return []
  const counts = {}
  keys.forEach((k) => { counts[k] = (counts[k] || 0) + 1 })
  const out = []
  for (let k = Math.min(...keys); k <= Math.max(...keys); k++) {
    out.push({ key: k, label: `Q${(k % 4) + 1} ’${String(Math.floor(k / 4)).slice(2)}`, n: counts[k] || 0 })
  }
  return out
})
const maxQ = computed(() => Math.max(1, ...quarters.value.map((q) => q.n)))
const ticks = computed(() => {
  const step = maxQ.value <= 5 ? 1 : maxQ.value <= 10 ? 2 : maxQ.value <= 25 ? 5 : 10
  const top = Math.ceil(maxQ.value / step) * step
  return Array.from({ length: top / step + 1 }, (_, i) => i * step)
})
const yTop = computed(() => ticks.value[ticks.value.length - 1] || 1)
const plotH = H - PAD.top - PAD.bottom
const yOf = (v) => PAD.top + plotH - (v / yTop.value) * plotH
const slot = computed(() => (W - PAD.left - PAD.right) / Math.max(quarters.value.length, 1))
const colW = computed(() => Math.min(24, slot.value * 0.6))
const peak = computed(() => quarters.value.reduce((best, q) => (q.n > best.n ? q : best), { n: -1 }))
function colPath(q, i) {
  const x = PAD.left + i * slot.value + (slot.value - colW.value) / 2
  const h = (q.n / yTop.value) * plotH
  const y = PAD.top + plotH - h
  const r = Math.min(4, colW.value / 2, h)
  return `M${x},${PAD.top + plotH}V${y + r}Q${x},${y} ${x + r},${y}H${x + colW.value - r}Q${x + colW.value},${y} ${x + colW.value},${y + r}V${PAD.top + plotH}Z`
}
// Show every other quarter label when they'd crowd
const labelEvery = computed(() => (quarters.value.length > 10 ? 2 : 1))

// One tooltip for both charts
const tip = reactive({ show: false, x: 0, y: 0, value: '', label: '' })
const wrap = ref(null)
function show(evt, value, label) {
  const box = wrap.value.getBoundingClientRect()
  const p = evt.clientX !== undefined && evt.clientX !== 0 ? evt : evt.target.getBoundingClientRect()
  const cx = p.clientX ?? p.left + p.width / 2
  const cy = p.clientY ?? p.top
  Object.assign(tip, { show: true, x: cx - box.left, y: cy - box.top, value, label })
}
const hide = () => { tip.show = false }

const asTable = ref(false)
</script>

<template>
  <div ref="wrap" class="charts" @pointerleave="hide">
    <div class="paper chart">
      <header>
        <div>
          <h3>Who moved, and what followed</h3>
          <p class="sub">Moves per competitor, by outcome</p>
        </div>
      </header>
      <ul class="legend">
        <li v-for="b in OUTCOMES" :key="b.key"><i :class="['sw', b.key]" />{{ b.label }}</li>
      </ul>
      <svg v-if="!asTable" :viewBox="`0 0 ${W} ${companyH}`" role="img"
           :aria-label="`Moves per competitor: ${byCompany.map((r) => `${r.name} ${r.total}`).join(', ')}`">
        <line :x1="LABEL" :x2="LABEL" y1="0" :y2="companyH - 8" class="axis" />
        <g v-for="(row, i) in byCompany" :key="row.name">
          <text :x="LABEL - 10" :y="i * ROW + ROW / 2" class="name" text-anchor="end" dominant-baseline="middle">{{ row.name }}</text>
          <path v-for="s in segments(row, i)" :key="s.key" :d="s.d" :class="['seg', s.key]" tabindex="0"
                @pointermove="show($event, `${s.n} ${s.n === 1 ? 'move' : 'moves'}`, `${row.name} · ${s.label.toLowerCase()}`)"
                @focus="show($event, `${s.n} ${s.n === 1 ? 'move' : 'moves'}`, `${row.name} · ${s.label.toLowerCase()}`)" @blur="hide" />
          <text :x="LABEL + row.total * unit + 8" :y="i * ROW + ROW / 2" class="val" dominant-baseline="middle">{{ row.total }}</text>
        </g>
      </svg>
      <table v-else>
        <thead><tr><th>Competitor</th><th v-for="b in OUTCOMES" :key="b.key">{{ b.label }}</th><th>All</th></tr></thead>
        <tbody><tr v-for="row in byCompany" :key="row.name"><td>{{ row.name }}</td>
          <td v-for="b in OUTCOMES" :key="b.key">{{ row.counts[b.key] }}</td><td>{{ row.total }}</td></tr></tbody>
      </table>
    </div>

    <div class="paper chart">
      <header>
        <div>
          <h3>When they moved</h3>
          <p class="sub">All competitors’ moves per quarter</p>
        </div>
      </header>
      <svg v-if="!asTable && quarters.length" :viewBox="`0 0 ${W} ${H}`" role="img"
           :aria-label="`Moves per quarter: ${quarters.map((q) => `${q.label} ${q.n}`).join(', ')}`">
        <g v-for="t in ticks" :key="t">
          <line :x1="PAD.left" :x2="W - PAD.right" :y1="yOf(t)" :y2="yOf(t)" :class="t === 0 ? 'axis' : 'grid'" />
          <text :x="PAD.left - 8" :y="yOf(t)" class="tick" text-anchor="end" dominant-baseline="middle">{{ t }}</text>
        </g>
        <g v-for="(q, i) in quarters" :key="q.key">
          <rect :x="PAD.left + i * slot" :y="PAD.top" :width="slot" :height="plotH" class="hit" tabindex="0"
                @pointermove="show($event, `${q.n} ${q.n === 1 ? 'move' : 'moves'}`, q.label)"
                @focus="show($event, `${q.n} ${q.n === 1 ? 'move' : 'moves'}`, q.label)" @blur="hide" />
          <path v-if="q.n" :d="colPath(q, i)" class="col" />
          <text v-if="q.key === peak.key || i === quarters.length - 1" :x="PAD.left + i * slot + slot / 2" :y="yOf(q.n) - 7"
                class="val" text-anchor="middle">{{ q.n }}</text>
          <text v-if="i % labelEvery === 0" :x="PAD.left + i * slot + slot / 2" :y="H - 8" class="tick" text-anchor="middle">{{ q.label }}</text>
        </g>
      </svg>
      <table v-else-if="quarters.length">
        <thead><tr><th>Quarter</th><th>Moves</th></tr></thead>
        <tbody><tr v-for="q in quarters" :key="q.key"><td>{{ q.label }}</td><td>{{ q.n }}</td></tr></tbody>
      </table>
    </div>

    <button class="table-toggle" type="button" @click="asTable = !asTable">{{ asTable ? 'Show as charts' : 'Show as tables' }}</button>

    <div v-if="tip.show" class="tip" :style="{ left: tip.x + 'px', top: tip.y + 'px' }" role="status">
      <b>{{ tip.value }}</b><span>{{ tip.label }}</span>
    </div>
  </div>
</template>

<style scoped>
.charts { position: relative; display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.chart { padding: 18px 20px 14px; min-width: 0; }
header { display: flex; justify-content: space-between; gap: 12px; }
h3 { font-size: 16px; }
.sub { margin: 2px 0 0; color: #666666; font-size: 13px; }
.legend { list-style: none; display: flex; flex-wrap: wrap; gap: 4px 14px; padding: 0; margin: 10px 0 6px; font-size: 13px; color: #666666; }
.legend li { display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
svg { width: 100%; height: auto; display: block; overflow: visible; }
.seg, .col, .hit { outline: none; }
.seg.good, .sw.good { fill: #257de0; background: #257de0; }
.seg.bad, .sw.bad { fill: #f47230; background: #f47230; }
.seg.open, .sw.open { fill: #a8a8a8; background: #a8a8a8; }
.seg:hover, .seg:focus-visible { opacity: .8; }
.col { fill: #4b5563; pointer-events: none; }
.hit { fill: transparent; }
.hit:hover + .col, .hit:focus-visible + .col { fill: #111827; }
.axis { stroke: #c2c2c2; stroke-width: 1; }
.grid { stroke: #e7e7e7; stroke-width: 1; }
.name { font-size: 13px; fill: #191919; font-weight: 500; }
.val { font-size: 12.5px; fill: #191919; font-weight: 600; font-variant-numeric: tabular-nums; }
.tick { font-size: 11.5px; fill: #666666; font-variant-numeric: tabular-nums; }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; margin-top: 6px; }
th, td { text-align: right; padding: 6px 8px; border-top: 1px solid var(--line); font-variant-numeric: tabular-nums; }
th:first-child, td:first-child { text-align: left; }
th { color: #666666; font-weight: 500; }
.table-toggle { grid-column: 1 / -1; justify-self: end; background: none; border: 0; padding: 0; font-size: 13px; color: var(--ink-soft); text-decoration: underline; }
.tip { position: absolute; transform: translate(-50%, calc(-100% - 12px)); pointer-events: none; z-index: 10;
  background: #ffffff; border: 1px solid rgba(11, 11, 11, .1); border-radius: 8px; padding: 6px 10px;
  box-shadow: 0 6px 16px -8px #0003; display: grid; gap: 1px; white-space: nowrap; }
.tip b { font-size: 14px; color: #191919; }
.tip span { font-size: 12.5px; color: #666666; }
@media (max-width: 860px) { .charts { grid-template-columns: 1fr; } }
</style>
