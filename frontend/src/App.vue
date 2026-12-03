<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { health, streamRun } from './api.js'
import Rooftops from './components/Rooftops.vue'
import Ledger from './components/Ledger.vue'
import Timeline from './components/Timeline.vue'
import Playbook from './components/Playbook.vue'
import GiftBox from './components/GiftBox.vue'

const STATIONS = [
  { key: 'chimneys', label: 'Chimneys', sub: 'find competitors' },
  { key: 'past', label: 'Past Christmases', sub: 'Time Machine' },
  { key: 'list', label: 'The list', sub: 'naughty or nice' },
  { key: 'twice', label: 'Checking twice', sub: 'live audit' },
  { key: 'sales', label: 'Your stocking', sub: 'CREEM sales' },
  { key: 'gift', label: 'The gift', sub: 'into CREEM' },
]

const form = reactive({
  product: 'An AI note-taker for sales calls',
  niche: 'AI meeting notes',
  price: '€12/mo',
  question: 'A competitor changed prices. What should I do?',
  competitors: '',
  mode: 'demo',
})
const services = ref({})
const running = ref(false)
const error = ref('')
const r = reactive(fresh())

function fresh() {
  return { runId: '', demo: false, current: '', note: "Tell me about your store and I'll do my rounds.", done: {},
    competitors: [], precedents: [], audit: null, revenue: null, salesDemo: false, playbook: [], committee: null, usage: null }
}

const precedents = computed(() => {
  const audit = Object.fromEntries((r.audit?.items || []).map((a) => [a.id, a]))
  const effects = r.revenue?.effects || {}
  return r.precedents.map((p) => ({ ...p, ...(audit[p.id] || {}), revenue_effect_pct: effects[p.id] ?? p.revenue_effect_pct }))
    .sort((a, b) => b.date.localeCompare(a.date))
})
const tally = computed(() => ({
  nice: precedents.value.filter((p) => p.verdict === 'nice').length,
  naughty: precedents.value.filter((p) => p.verdict === 'naughty').length,
}))

function onEvent(e) {
  switch (e.type) {
    case 'start': r.runId = e.run_id; r.demo = e.demo; break
    case 'step':
      if (e.status === 'start') { r.current = e.station; r.note = e.note }
      if (e.status === 'done') { r.done = { ...r.done, [e.station]: e.note }; r.note = e.note }
      break
    case 'competitors': r.competitors = e.items; break
    case 'precedents': r.precedents = e.items; break
    case 'audit': r.audit = e; break
    case 'sales': r.revenue = e; r.salesDemo = e.demo; break
    case 'playbook': r.playbook = e.rows; break
    case 'committee': r.committee = e; r.note = e.gift.claus_says; break
    case 'usage': r.usage = e; break
    case 'error': error.value = e.message; break
  }
}

async function send() {
  error.value = ''
  if (!form.product.trim() || !form.niche.trim()) { error.value = 'Tell Claus what you sell and in which niche.'; return }
  Object.assign(r, fresh())
  running.value = true
  r.note = 'Ho ho, off I go!'
  try {
    await streamRun({ ...form, competitors: form.competitors.split(',').map((s) => s.trim()).filter(Boolean) }, onEvent)
  } catch (e) {
    error.value = e.message
  } finally {
    running.value = false
  }
}

const usageLine = computed(() => {
  const u = r.usage
  if (!u) return ''
  const kn = u.keenable || {}
  if (u.demo) return `demo market · no API calls · ${u.snapshots} snapshots · ${u.precedents} precedents · ${u.caught} caught twice · ${u.seconds}s`
  const parts = [
    `${kn.search || 0} Keenable searches`,
    `${(kn.time_machine_versions || 0) + (kn.time_machine_fetch || 0)} Time Machine calls`,
    `${kn.fetch || 0} live fetch`,
    `${Object.values(u.creem || {}).reduce((a, b) => a + b, 0)} CREEM calls`,
    `${u.claude || 0} Claude calls`,
    `${u.snapshots} snapshots`, `${u.precedents} precedents`, `${u.caught} caught twice`, `${u.seconds}s`,
  ]
  return parts.join(' · ')
})

onMounted(async () => {
  services.value = await health()
  if (services.value.keenable) form.mode = 'live'
})
</script>

<template>
  <div class="snow" aria-hidden="true" />
  <header class="hero">
    <p class="kicker rise mono" style="--d: 0">Keenable × CREEM · a pricing elf for small software shops</p>
    <h1 class="rise" style="--d: 1">Little <span>Claus</span></h1>
    <p class="lede rise" style="--d: 2">He knows which pricing moves were <em class="nice">nice</em> and which were <em class="naughty">naughty</em> this year,
      checks it twice, and leaves the answer in your store.</p>
  </header>

  <section class="rise" style="--d: 3">
    <Rooftops :stations="STATIONS" :current="r.current" :done="r.done" :note="r.note" />
  </section>

  <main>
    <form class="brief paper rise" style="--d: 4" @submit.prevent="send">
      <h2>Dear Claus,</h2>
      <p class="letter">I sell <input v-model="form.product" aria-label="What you sell" class="w-xl" />
        in <input v-model="form.niche" aria-label="Niche" class="w-md" />, at <input v-model="form.price" aria-label="Your price" class="w-sm" />.
        My question: <input v-model="form.question" aria-label="Your question" class="w-xl" />
        Keep an eye on <input v-model="form.competitors" aria-label="Competitors" placeholder="Recapo, https://…/pricing" class="w-lg" />.</p>
      <div class="row">
        <label class="mode"><input type="radio" value="demo" v-model="form.mode" /> demo market</label>
        <label class="mode" :class="{ off: !services.keenable }"><input type="radio" value="live" v-model="form.mode" :disabled="!services.keenable" /> live web
          <small v-if="!services.keenable">(add KEENABLE_API_KEY)</small></label>
        <span class="svc mono">Keenable {{ services.keenable ? 'on' : 'off' }} · CREEM {{ services.creem ? services.creem_mode : 'off' }} · Claude {{ services.claude ? 'on' : 'off' }}</span>
        <button class="send" :disabled="running">{{ running ? 'Claus is out…' : 'Send Claus out' }}</button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
    </form>

    <section v-if="r.revenue" class="block">
      <header class="block-head rise"><h2>Your year, with their moves pinned on it</h2>
        <p>Weekly revenue from your CREEM store. Each pin is a competitor's pricing change found with Keenable Time Machine.</p></header>
      <Timeline class="rise" style="--d: 1" :revenue="r.revenue.revenue" :precedents="precedents" :demo="r.salesDemo" />
    </section>

    <section v-if="precedents.length" class="block">
      <header class="block-head rise"><h2>The list <span class="tally mono">{{ tally.nice }} nice · {{ tally.naughty }} naughty</span></h2>
        <p>A move is nice if it held for 60 days, naughty if it was rolled back. Then Claus checks each verdict twice against today's live page.</p></header>
      <div class="paper sheet"><Ledger :items="precedents" /></div>
    </section>

    <section v-if="r.playbook.length" class="block">
      <header class="block-head rise"><h2>What tends to hold</h2>
        <p>Every kind of move, how often it survived, and an honest 80% range for small samples.</p></header>
      <Playbook :rows="r.playbook" />
    </section>

    <section v-if="r.committee" class="block">
      <header class="block-head rise"><h2>What's in your stocking</h2></header>
      <GiftBox :committee="r.committee" :run-id="r.runId" />
    </section>

    <p v-if="usageLine" class="usage mono rise">{{ usageLine }}</p>
  </main>

  <footer class="mono">Little Claus shows precedents, not prophecies. Every verdict links to the snapshot it came from.</footer>
</template>

<style scoped>
.hero { max-width: 1100px; margin: 0 auto; padding: 56px 28px 0; }
.kicker { color: var(--frost); margin: 0 0 6px; }
h1 { font-size: clamp(64px, 11vw, 148px); line-height: .9; color: var(--paper); letter-spacing: -.02em; }
h1 span { color: var(--gold); font-style: italic; }
.lede { max-width: 640px; font-size: 22px; color: #d8e3ee; margin: 18px 0 0; }
.lede em { font-style: normal; font-family: var(--display); }
.lede .nice { color: #7fd1a8; }
.lede .naughty { color: #ff8a7a; }

main { max-width: 1100px; margin: 0 auto; padding: 0 28px 40px; }

.brief { margin-top: 26px; padding: 30px 34px 26px; }
.brief h2 { font-size: 30px; }
.letter { font-size: 20px; line-height: 2.05; margin: 10px 0 18px; }
.letter input { font: inherit; font-style: italic; color: var(--wax-deep); background: transparent; border: 0; border-bottom: 1.5px dashed #a08a5e; padding: 0 4px; outline: none; transition: border-color .2s; }
.letter input:focus { border-bottom-color: var(--wax); }
.w-sm { width: 110px; } .w-md { width: 200px; } .w-lg { width: 300px; } .w-xl { width: 380px; max-width: 100%; }
.row { display: flex; align-items: center; gap: 18px; flex-wrap: wrap; }
.mode { font-size: 16px; display: inline-flex; gap: 6px; align-items: center; }
.mode.off { color: var(--ink-soft); }
.mode small { font-size: 12px; }
.svc { color: var(--ink-soft); }
.send { margin-left: auto; background: var(--night); color: var(--gold-soft); border: 0; padding: 13px 26px; border-radius: 4px; font-family: var(--display); font-size: 19px; transition: transform .2s var(--ease), background .2s; }
.send:hover:not(:disabled) { transform: translateY(-2px); background: var(--night-3); }
.send:disabled { opacity: .7; cursor: default; }
.error { color: var(--wax); margin: 10px 0 0; }

.block { margin-top: 64px; }
.block-head { margin-bottom: 18px; }
.block-head h2 { font-size: 36px; color: var(--paper); }
.block-head p { color: var(--frost); margin: 6px 0 0; max-width: 680px; }
.tally { font-size: 15px; color: var(--gold); margin-left: 12px; vertical-align: middle; }
.sheet { padding: 12px 30px 18px; }

.usage { margin-top: 40px; color: var(--frost); border-top: 1px solid #ffffff1a; padding-top: 14px; }
footer { text-align: center; color: #7d8ea3; padding: 20px 0 40px; }
</style>
