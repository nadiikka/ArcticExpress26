<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { findCompetitor, getRun, health, readSite, replay, runAnalysis } from './api.js'
import Evidence from './components/Evidence.vue'
import MoveCard from './components/MoveCard.vue'
import MoveCharts from './components/MoveCharts.vue'
import MyMoves from './components/MyMoves.vue'
import Playbook from './components/Playbook.vue'
import Recommendations from './components/Recommendations.vue'
import Rooftops from './components/Rooftops.vue'
import Scenarios from './components/Scenarios.vue'
import Timeline from './components/Timeline.vue'
import Watch from './components/Watch.vue'

const services = ref({})
const phase = ref('start') // start | reading | confirm | running | report
const url = ref('')
const error = ref('')
const draft = ref(null)
const competitors = ref([])
const newComp = ref('')
const adding = ref(false)
const addError = ref('')
const question = ref('')
const backtest = reactive({ on: false, date: '2025-12-01' })
const claus = ref('') // what Claus says over the progress bar
const tab = ref('overview')
const selected = ref('')
const kindFilter = ref('')
const r = reactive(fresh())
const returnCheckout = ref('') // back from a CREEM checkout for Watch
const movesKey = ref(0)

// While the site is read (one request, no stream), Claus walks these roofs on a timer
const READING = [
  { key: 'site', label: 'Your site', sub: 'Keenable reads your homepage and pricing' },
  { key: 'profile', label: 'Your profile', sub: 'Claude writes down what you sell' },
  { key: 'search', label: 'Your market', sub: 'Keenable searches for competitors' },
  { key: 'pick', label: 'Competitors', sub: 'Claude picks the closest ones' },
]
const READING_SAYS = ['Knock knock! Reading your website…', 'Writing down what you sell, and to whom…',
  'Searching the web for your competitors…', 'Picking the closest ones. Nearly there…']
const READING_AT = [0, 6000, 14000, 24000]
const readAt = ref(0)
const readDone = computed(() => Object.fromEntries(READING.slice(0, readAt.value).map((s) => [s.key, 'done'])))
let readTimers = []

const QUESTIONS = ['What should I do next?', 'Should I change my pricing?', 'How do I grow faster than them?',
  'A competitor just made a move. How do I answer?']

function fresh() {
  return { runId: '', replay: false, profile: null, url: '', competitors: [], today: '', asOf: null, stations: [],
    steps: {}, current: '', moves: [], corrected: [], prices: [], sales: null, playbook: [],
    analysis: null, hindsight: null, evidence: [], done: false }
}

onMounted(async () => {
  services.value = await health()
  // Back from a CREEM checkout: reopen that report where the founder left it
  const q = new URLSearchParams(window.location.search)
  const runId = q.get('run')
  if (!runId) return
  history.replaceState(null, '', '/')
  const data = await getRun(runId)
  if (!data) return
  Object.assign(r, fresh())
  data.events.forEach(onEvent)
  r.done = true
  phase.value = 'report'
  if (q.get('paid') === 'watch' && q.get('checkout_id')) { returnCheckout.value = q.get('checkout_id'); tab.value = 'watch' }
})

async function read() {
  error.value = ''
  if (!url.value.trim()) return
  phase.value = 'reading'
  readAt.value = 0
  readTimers = READING_AT.slice(1).map((ms, i) => setTimeout(() => { readAt.value = i + 1 }, ms))
  try {
    draft.value = await readSite(url.value.trim())
    competitors.value = draft.value.competitors.map((c) => ({ ...c }))
    phase.value = 'confirm'
  } catch (e) {
    phase.value = 'start'
    error.value = e.message
  } finally {
    readTimers.forEach(clearTimeout)
  }
}

// A typed competitor is looked up with Keenable, never guessed as name.com
async function addCompetitor() {
  const v = newComp.value.trim()
  if (!v || adding.value) return
  adding.value = true
  addError.value = ''
  try {
    const found = await findCompetitor(draft.value.draft_id, v)
    if (competitors.value.some((c) => c.url === found.url)) addError.value = `${found.name} is already on the list.`
    else { competitors.value.push(found); newComp.value = '' }
  } catch (e) {
    addError.value = e.message
  } finally {
    adding.value = false
  }
}

function onEvent(e) {
  switch (e.type) {
    case 'start':
      Object.assign(r, { runId: e.run_id, replay: !!e.replay, profile: e.profile, url: e.url, competitors: e.competitors,
        today: e.today, asOf: e.as_of, stations: e.stations })
      break
    case 'step':
      // Stations can run at the same time: a 'progress' or 'warn' step keeps the station's status
      r.steps = { ...r.steps, [e.station]: { status: ['warn', 'progress'].includes(e.status) ? (r.steps[e.station]?.status || 'start') : e.status, note: e.note } }
      // Claus stands at the first station still at work
      r.current = r.stations.map((s) => s.key).find((k) => r.steps[k]?.status === 'start') || e.station
      if (e.claus) claus.value = e.claus
      break
    case 'prices': r.prices = e.items; break
    case 'moves': r.moves = e.items; r.corrected = e.corrected; break
    case 'sales': r.sales = e; break
    case 'playbook': r.playbook = e.rows; break
    case 'analysis': r.analysis = e; claus.value = e.claus_says; break
    case 'hindsight': r.hindsight = e; claus.value = `Graded against what really happened: ${e.score}`; break
    case 'evidence': r.evidence = e.items; break
    case 'done': r.done = true; break
    case 'error': error.value = e.message; break
  }
}

async function go() {
  error.value = ''
  Object.assign(r, fresh())
  phase.value = 'running'
  tab.value = 'overview'
  claus.value = "Off I go. This takes a minute or two: I'm reading two years of your market."
  try {
    await runAnalysis({ draft_id: draft.value.draft_id, competitors: competitors.value, question: question.value,
      as_of: backtest.on ? backtest.date : null }, onEvent)
  } catch (e) {
    error.value = e.message
  }
  phase.value = 'report'
}

async function watchRecorded(rec) {
  error.value = ''
  Object.assign(r, fresh())
  phase.value = 'running'
  tab.value = 'overview'
  claus.value = `Replaying a real live run for ${rec.company}, sped up.`
  try { await replay(rec.run_id, onEvent) } catch (e) { error.value = e.message }
  phase.value = 'report'
}

function restart() {
  phase.value = 'start'
  Object.assign(r, fresh())
}

// Navigation between claims and their sources
async function cite(id) {
  tab.value = 'evidence'
  await nextTick()
  flash(`ev-${id}`)
}
async function showMove(id) {
  tab.value = 'moves'
  kindFilter.value = ''
  selected.value = id
  await nextTick()
  flash(`move-${id}`)
}
function flash(elId) {
  const el = document.getElementById(elId)
  if (!el) return
  el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  el.classList.remove('flash')
  void el.offsetWidth
  el.classList.add('flash')
}

const companies = computed(() => r.competitors.map((c) => c.name))
const shownMoves = computed(() => [...r.moves].reverse().filter((m) => !kindFilter.value || m.kind === kindFilter.value))
const kinds = computed(() => [...new Map(r.moves.map((m) => [m.kind, m.kind_label])).entries()])
const usedEvidence = computed(() => {
  const s = new Set()
  r.moves.forEach((m) => [...m.evidence, ...m.outcome_evidence].forEach((e) => s.add(e)))
  r.analysis?.drivers.forEach((d) => d.cites.forEach((c) => s.add(c)))
  r.hindsight?.calls.forEach((c) => (c.why.match(/E\d+/g) || []).forEach((e) => s.add(e)))
  return s
})
const stats = computed(() => {
  const judged = r.moves.filter((m) => ['held', 'grew', 'reversed', 'stalled'].includes(m.outcome))
  return {
    moves: r.moves.length,
    judged: judged.length,
    worked: judged.filter((m) => ['held', 'grew'].includes(m.outcome)).length,
    sourced: r.moves.filter((m) => m.check_status === 'sourced').length,
  }
})
const TABS = computed(() => [
  ['overview', 'What to do'], ['moves', `Moves${r.moves.length ? ` · ${r.moves.length}` : ''}`],
  ['scenarios', 'Scenarios'], ['playbook', 'What worked'], ...(r.hindsight ? [['hindsight', 'Hindsight']] : []),
  ['evidence', `Sources${r.evidence.length ? ` · ${usedEvidence.value.size}` : ''}`], ['watch', 'Keep watching'],
])
const doneNotes = computed(() => Object.fromEntries(Object.entries(r.steps).filter(([, v]) => v.status === 'done').map(([k, v]) => [k, v.note])))
</script>

<template>
  <header class="top">
    <a class="brand" href="/" @click.prevent="restart"><span class="logo">P</span>Precedent</a>
  </header>

  <!-- 1. Start: one sentence, one input -->
  <section v-if="phase === 'start' || phase === 'reading'" class="hero">
    <h1 class="rise">What your market did, <span>and what happened next.</span></h1>
    <p class="lede rise" style="--d: 1">Paste your website. Precedent reads two years of your competitors' moves, checks what
      followed each one, and gives you three sourced moves to make next.</p>
    <form class="url rise" style="--d: 2" @submit.prevent="read">
      <input v-model="url" placeholder="yourcompany.com" aria-label="Your website" :disabled="phase === 'reading' || !services.live" />
      <button class="btn" :class="{ busy: phase === 'reading' }" :disabled="phase === 'reading' || !services.live">
        <template v-if="phase === 'reading'">Reading<span class="dots"><i>.</i><i>.</i><i>.</i></span></template>
        <template v-else>Read my market</template>
      </button>
    </form>
    <p v-if="error" class="err" role="alert">{{ error }}</p>
    <p v-if="!services.live" class="hint rise" style="--d: 3">Live analysis isn't switched on here yet. Try a recorded run below.</p>
    <Rooftops v-if="phase === 'reading'" class="reading-roofs" :stations="READING" :current="READING[readAt].key"
              :done="readDone" :note="READING_SAYS[readAt]" />
    <div v-else-if="services.recordings?.length" class="recorded rise" style="--d: 3">
      <span>Or open a recorded run:</span>
      <button v-for="rec in services.recordings" :key="rec.run_id" class="rec-btn" @click="watchRecorded(rec)">
        {{ rec.title }}</button>
    </div>
    <ol v-if="phase === 'start'" class="how rise" style="--d: 4">
      <li><b>Search</b>Keenable finds your competitors and two years of their news.</li>
      <li><b>Back in time</b>Keenable Time Machine reads their old pricing pages.</li>
      <li><b>What followed</b>Each move's outcome, from sources dated after it.</li>
      <li><b>Checked</b>Every source must name the company; live pages fix stale ones.</li>
      <li><b>Act</b>Start a move in your CREEM store, then keep watching.</li>
    </ol>
  </section>

  <!-- 2. Confirm what was found -->
  <section v-else-if="phase === 'confirm'" class="confirm">
    <div class="paper card rise">
      <p class="mono muted">Read from {{ draft.url }}</p>
      <h2>{{ draft.profile.name }}</h2>
      <p class="one">{{ draft.profile.one_liner }}</p>
      <dl class="facts">
        <div><dt>Category</dt><dd>{{ draft.profile.category }}</dd></div>
        <div><dt>Customers</dt><dd>{{ draft.profile.customers }}</dd></div>
        <div><dt>Model</dt><dd>{{ draft.profile.business_model }}</dd></div>
        <div><dt>Stage · region</dt><dd>{{ draft.profile.stage }} · {{ draft.profile.region }}</dd></div>
        <div v-if="draft.profile.pricing.length"><dt>Your pricing</dt><dd>
          {{ draft.profile.pricing.map((t) => `${t.name} ${t.monthly_price ?? 'custom'}`).join(' · ') }} {{ draft.profile.currency }}</dd></div>
      </dl>

      <h3>Competitors</h3>
      <ul class="comps">
        <li v-for="(c, i) in competitors" :key="c.url">
          <div><b>{{ c.name }}</b> <span class="mono muted">{{ c.url.replace('https://', '') }}</span>
            <p>{{ c.why }}</p></div>
          <button class="rm" :aria-label="`Remove ${c.name}`" @click="competitors.splice(i, 1)">×</button>
        </li>
      </ul>
      <form v-if="competitors.length < 6" class="add" @submit.prevent="addCompetitor">
        <input v-model="newComp" placeholder="add a competitor: name or website" :disabled="adding" />
        <button class="btn ghost dark" :disabled="adding || !newComp.trim()"><template v-if="adding">Looking it up<span class="dots"><i>.</i><i>.</i><i>.</i></span></template><template v-else>Add</template></button>
      </form>
      <p v-if="addError" class="add-err">{{ addError }}</p>

      <h3>Your question <span class="mono muted">optional</span></h3>
      <div class="qs">
        <button v-for="q in QUESTIONS" :key="q" type="button" :class="['q', { on: question === q }]" @click="question = question === q ? '' : q">{{ q }}</button>
      </div>
      <input v-model="question" class="qin" placeholder="…or ask your own" />

      <label class="bt">
        <input v-model="backtest.on" type="checkbox" />
        <span><b>Backtest.</b> Run the analysis as if today were
          <input v-model="backtest.date" type="date" :disabled="!backtest.on" max="2026-10-01" />, using only what the web
          knew then. Then Precedent grades the forecast against what actually happened.</span>
      </label>

      <div class="go">
        <button class="btn ghost dark" @click="restart">Start over</button>
        <button class="btn gold" :disabled="!competitors.length" @click="go">Read {{ competitors.length }} competitors</button>
      </div>
    </div>
  </section>

  <!-- 3. Running and the report -->
  <section v-else class="report">
    <div class="head">
      <div>
        <p class="muted-l">{{ r.url }} <template v-if="r.asOf">· backtest as of {{ r.asOf }}</template>
          <template v-if="r.replay"> · recorded live run</template></p>
        <h1>{{ r.profile?.name }} <span>vs {{ companies.join(', ') }}</span></h1>
      </div>
      <button class="btn ghost" @click="restart">New analysis</button>
    </div>

    <Rooftops v-if="r.stations.length && !r.done" :stations="r.stations" :current="r.current" :done="doneNotes" :note="claus" />
    <p v-if="error" class="err">{{ error }}</p>

    <div v-if="r.moves.length" class="stats rise">
      <div><b>{{ stats.moves }}</b><span>moves found</span></div>
      <div><b>{{ stats.judged }}</b><span>with a known outcome</span></div>
      <div><b>{{ stats.worked }}</b><span>held or led to growth</span></div>
      <div><b>{{ stats.sourced }}/{{ stats.moves }}</b><span>passed the source check</span></div>
      <div v-if="r.corrected.length"><b>{{ r.corrected.length }}</b><span>corrected by live pages</span></div>
    </div>

    <nav v-if="r.moves.length" class="tabs">
      <button v-for="[k, label] in TABS" :key="k" :class="{ on: tab === k }" @click="tab = k">{{ label }}</button>
    </nav>

    <div v-if="tab === 'overview' && r.moves.length" class="pane">
      <div v-if="r.analysis" class="summary paper rise">
        <p class="label">In short</p>
        <p class="claus-says">{{ r.analysis.claus_says }}</p>
        <p class="more">{{ r.analysis.market_summary }}</p>
      </div>
      <template v-if="r.analysis">
        <h2 class="sec">Three moves for {{ r.profile?.name }}</h2>
        <Recommendations :recs="r.analysis.recommendations" :run-id="r.runId" :creem="services"
                         @cite="cite" @move="showMove" @watch="tab = 'watch'" @started="movesKey++" />
      </template>
      <p v-else-if="!r.done" class="wait">Scenarios and recommendations come last…</p>
      <MyMoves v-if="r.done" :key="movesKey" :run-id="r.runId" />
      <h2 class="sec">What competitors did</h2>
      <MoveCharts :moves="r.moves" :companies="companies" />
      <div class="paper tl rise">
        <Timeline :moves="r.moves" :companies="companies" :today="r.today" :selected="selected" @select="showMove" />
        <div class="legend">
          <span v-for="[k, label] in kinds" :key="k"><i class="kind-dot" :style="{ '--c': `var(--k-${k})` }" /> {{ label }}</span>
          <span class="ring good">held or grew</span><span class="ring bad">reversed or stalled</span><span class="ring open">unclear or too recent</span>
        </div>
      </div>
      <div v-if="r.sales" class="sales">
        <template v-if="!r.sales.connected">Your sales: {{ r.sales.note }}.</template>
        <template v-else-if="r.sales.empty">Your CREEM store has no sales yet, so revenue effects aren't shown. Once it does, every move gets "your revenue in the 14 days after".</template>
        <template v-else>Your CREEM sales: {{ r.sales.last_30_days }} in the last 30 days, vs {{ r.sales.previous_30_days }} the 30 before.</template>
        <template v-if="r.sales.plans?.length"><br />Your plans in CREEM, used in the analysis:
          {{ r.sales.plans.map((p) => `${p.name} ${p.price} ${p.currency}${p.billing === 'every-month' ? '/mo' : p.billing === 'every-year' ? '/yr' : ''}`).join(' · ') }}</template>
      </div>
    </div>

    <div v-else-if="tab === 'moves'" class="pane">
      <div class="paper tl"><Timeline :moves="r.moves" :companies="companies" :today="r.today" :selected="selected" @select="showMove" /></div>
      <div class="filters">
        <button :class="{ on: !kindFilter }" @click="kindFilter = ''">all</button>
        <button v-for="[k, label] in kinds" :key="k" :class="{ on: kindFilter === k }" @click="kindFilter = k">
          <i class="kind-dot" :style="{ '--c': `var(--k-${k})` }" /> {{ label }}</button>
      </div>
      <div class="paper list"><MoveCard v-for="m in shownMoves" :key="m.id" :move="m" @cite="cite" /></div>
    </div>

    <div v-else-if="tab === 'scenarios' && r.analysis" class="pane">
      <Scenarios :analysis="r.analysis" :hindsight="r.hindsight" @cite="cite" @move="showMove" />
    </div>

    <div v-else-if="tab === 'playbook'" class="pane"><Playbook :rows="r.playbook" @move="showMove" /></div>

    <div v-else-if="tab === 'hindsight' && r.hindsight" class="pane">
      <div class="paper hs">
        <p class="mono muted">Forecast made as of {{ r.asOf }}, graded against what was published after it</p>
        <h2>{{ r.hindsight.score }}</h2>
        <p>{{ r.hindsight.what_happened }}</p>
        <ul>
          <li v-for="c in r.hindsight.calls" :key="c.recommendation">
            <span :class="['verdict', c.verdict]">{{ c.verdict.replace(/_/g, ' ') }}</span>
            <b>{{ r.analysis?.recommendations[c.recommendation]?.title }}</b> {{ c.why }}
          </li>
        </ul>
      </div>
    </div>

    <div v-else-if="tab === 'evidence'" class="pane"><Evidence :items="r.evidence" :used="usedEvidence" /></div>

    <div v-else-if="tab === 'watch'" class="pane">
      <Watch v-if="r.done && r.runId" :run-id="r.runId" :competitors="r.competitors" :checkout-id="returnCheckout" @verified="returnCheckout = ''" />
      <p v-else class="mono">Watch opens when the report is finished: paying now would leave this page and stop the run.</p>
    </div>

  </section>

  <footer>Precedent shows precedents, not prophecies. Every claim links to its source.</footer>
</template>

<style scoped>
.top { max-width: 1120px; margin: 0 auto; padding: 18px 24px; display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.brand { display: inline-flex; align-items: center; gap: 8px; font-weight: 600; font-size: 16px; text-decoration: none; color: var(--ink); }
.logo { display: inline-grid; place-items: center; width: 26px; height: 26px; border-radius: 7px; background: var(--night); color: #fff; font-size: 14px; }

.hero { max-width: 760px; margin: 0 auto; padding: 72px 24px 48px; text-align: center; }
.hero h1 { font-size: clamp(34px, 5vw, 52px); line-height: 1.1; letter-spacing: -.03em; }
.hero h1 span { color: var(--ink-soft); }
.lede { font-size: 18px; color: #4b5563; margin: 16px auto 0; max-width: 600px; }
.url { display: flex; gap: 8px; margin: 28px auto 0; max-width: 600px; padding: 6px; background: var(--surface);
  border: 1px solid var(--line); border-radius: 12px; box-shadow: 0 1px 2px #0000000d, 0 8px 24px -12px #0000001f; }
.url:focus-within { border-color: #9ca3af; }
.url input { flex: 1; min-width: 0; font: inherit; font-size: 17px; padding: 10px 12px; border: 0; background: transparent; color: var(--ink); outline: none; }
.hint { color: var(--ink-soft); font-size: 14px; }
.err { color: var(--wax); background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 10px 14px; max-width: 600px; margin: 14px auto 0; text-align: left; font-size: 15px; }
.btn.busy { position: relative; overflow: hidden; opacity: 1; cursor: progress; }
.btn.busy::after { content: ''; position: absolute; inset: 0; background: linear-gradient(100deg, transparent 20%, #ffffff40 50%, transparent 80%);
  transform: translateX(-100%); animation: shimmer 1.4s ease-in-out infinite; }
@keyframes shimmer { to { transform: translateX(100%); } }
.dots i { font-style: normal; animation: dot 1.2s infinite; opacity: .2; }
.dots i:nth-child(2) { animation-delay: .2s; }
.dots i:nth-child(3) { animation-delay: .4s; }
@keyframes dot { 30% { opacity: 1; } 60%, 100% { opacity: .2; } }
.reading-roofs { margin: 36px auto 0; max-width: 720px; text-align: left; animation: fade-in .4s ease-out; }
@keyframes fade-in { from { opacity: 0; transform: translateY(6px); } }
.recorded { margin-top: 18px; display: flex; gap: 8px; align-items: center; justify-content: center; flex-wrap: wrap; color: var(--ink-soft); font-size: 14px; }
.rec-btn { background: var(--surface); border: 1px solid var(--line); color: var(--ink); border-radius: 99px; padding: 4px 12px; font-size: 14px; }
.rec-btn:hover { border-color: #9ca3af; }
.how { list-style: none; padding: 0; margin: 64px 0 0; display: grid; grid-template-columns: repeat(5, 1fr); gap: 16px; text-align: left; counter-reset: s; }
.how li { counter-increment: s; font-size: 14px; color: var(--ink-soft); line-height: 1.45; }
.how li::before { content: counter(s); display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: 50%; background: #e5e7eb; color: var(--ink); font-size: 12px; font-weight: 600; margin-bottom: 8px; }
.how b { display: block; color: var(--ink); font-weight: 600; margin-bottom: 2px; }

.confirm { max-width: 760px; margin: 24px auto 80px; padding: 0 24px; }
.card { padding: 28px 32px; }
.card h2 { font-size: 28px; }
.card h3 { font-size: 17px; margin-top: 26px; }
.muted { color: var(--ink-soft); }
.one { font-size: 17px; margin: 4px 0 14px; color: #374151; }
.facts { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 24px; margin: 0; }
.facts dt { font-size: 12px; font-weight: 500; color: var(--ink-soft); }
.facts dd { margin: 0; font-size: 15px; }
.comps { list-style: none; padding: 0; margin: 8px 0; }
.comps li { display: flex; justify-content: space-between; gap: 10px; padding: 10px 0; border-top: 1px solid var(--rule); }
.comps p { margin: 0; font-size: 14px; color: var(--ink-soft); }
.rm { background: none; border: 0; font-size: 20px; color: var(--ink-soft); align-self: center; }
.rm:hover { color: var(--wax); }
.add { display: flex; gap: 8px; }
.add input, .qin { flex: 1; font: inherit; font-size: 15px; padding: 8px 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }
.qin { width: 100%; margin-top: 8px; }
.qs { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.q { background: var(--surface); border: 1px solid var(--line); border-radius: 99px; padding: 4px 12px; font-size: 14px; color: var(--ink); }
.q.on { background: var(--night); color: #fff; border-color: var(--night); }
.bt { display: flex; gap: 10px; align-items: flex-start; margin-top: 22px; padding: 12px 14px; background: #f9fafb; border: 1px solid var(--line); border-radius: 8px; font-size: 14px; }
.bt input[type='checkbox'] { margin-top: 4px; }
.bt input[type='date'] { font: inherit; font-size: 13px; }
.go { display: flex; justify-content: space-between; margin-top: 24px; }

.report { max-width: 1120px; margin: 0 auto; padding: 16px 24px 60px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; }
.head .btn { white-space: nowrap; flex: none; }
.head h1 { font-size: clamp(26px, 3.4vw, 34px); letter-spacing: -.02em; }
.head h1 span { font-weight: 400; font-size: .55em; color: var(--ink-soft); }
.muted-l { color: var(--ink-soft); margin: 0 0 4px; font-size: 14px; }

.add-err { color: var(--wax); margin: 6px 0 0; font-size: 14px; }

.stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin: 24px 0 0; }
.stats div { display: grid; gap: 2px; padding: 14px 16px; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; }
.stats b { font-size: 26px; font-weight: 600; line-height: 1.1; font-variant-numeric: tabular-nums; }
.stats span { color: var(--ink-soft); font-size: 13px; }

.tabs { display: flex; gap: 2px; margin: 24px 0 20px; border-bottom: 1px solid var(--line); flex-wrap: wrap; position: sticky; top: 0; background: var(--bg); z-index: 5; }
.tabs button { background: none; border: 0; color: var(--ink-soft); padding: 10px 12px; font-size: 15px; font-weight: 500; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.tabs button:hover { color: var(--ink); }
.tabs button.on { color: var(--ink); border-bottom-color: var(--night); }

.pane { display: grid; gap: 16px; }
.summary { padding: 20px 24px; }
.label { font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: .06em; color: var(--ink-soft); margin: 0 0 6px; }
.claus-says { font-size: 20px; font-weight: 600; line-height: 1.4; margin: 0 0 8px; }
.more { color: #4b5563; margin: 0; }
.tl { padding: 16px 20px 12px; }
.legend { display: flex; gap: 14px; flex-wrap: wrap; color: var(--ink-soft); margin-top: 6px; font-size: 13px; }
.legend span { display: inline-flex; gap: 5px; align-items: center; }
.ring::before { content: ''; width: 9px; height: 9px; border-radius: 50%; border: 2px solid; }
.ring.good::before { border-color: #257de0; } .ring.bad::before { border-color: #f47230; } .ring.open::before { border-color: #a8a8a8; border-style: dashed; }
.sec { font-size: 20px; margin-top: 12px; }
.wait { color: var(--ink-soft); }
.sales { color: var(--ink-soft); font-size: 14px; }
.filters { display: flex; gap: 6px; flex-wrap: wrap; }
.filters button { background: var(--surface); border: 1px solid var(--line); color: var(--ink); border-radius: 99px; padding: 3px 12px; font-size: 13px; display: inline-flex; gap: 6px; align-items: center; }
.filters button.on { background: var(--night); color: #fff; border-color: var(--night); }
.list { padding: 4px 22px 12px; }
.hs { padding: 24px 28px; }
.hs h2 { font-size: 22px; margin: 6px 0; }
.hs ul { list-style: none; padding: 0; }
.hs li { padding: 10px 0; border-top: 1px solid var(--rule); }
.verdict { font-size: 12px; font-weight: 500; padding: 1px 8px; border-radius: 99px; margin-right: 8px; background: #f3f4f6; }
.verdict.paid_off { background: var(--pine-soft); color: var(--pine); }
.verdict.would_have_hurt { background: #fee2e2; color: var(--wax); }
footer { text-align: center; color: var(--ink-soft); padding: 24px 0 40px; font-size: 13px; }
@media (max-width: 900px) { .how { grid-template-columns: 1fr 1fr; } .facts { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .url { flex-direction: column; } }
</style>
