<script setup>
// Claus, the founder's agent. While a run is going he reports what he's doing; once the
// report is ready he answers questions from its evidence and proposes actions, which run
// only after the founder confirms them.
import { computed, nextTick, ref, watch } from 'vue'
import { agentDo, askClaus } from '../api.js'
import Claus from './Claus.vue'

const props = defineProps({ status: String, busy: Boolean, runId: String, ready: Boolean, company: String,
  competitors: { type: Array, default: () => [] }, creem: Object })
const emit = defineEmits(['cite', 'move', 'watched'])

const open = ref(false)
const log = ref([]) // { who: 'claus' | 'founder' | 'status', text, cites?, action?, actionState? }
const input = ref('')
const thinking = ref(false)
const scroller = ref(null)

const ACTION_LABEL = { watch: 'Start watching', discount: 'Create the discount in CREEM',
  annual_plan: 'Create the annual plan in CREEM', new_tier: 'Create the plan in CREEM' }

const suggestions = computed(() => {
  const c = props.competitors[0]?.name || 'them'
  return ['Why your first recommendation?', `What did ${c} do with prices?`, `Watch ${c} for me`,
    'What should I not do?']
})

watch(() => props.status, (text) => {
  if (!text) return
  const last = log.value[log.value.length - 1]
  if (last?.text === text) return
  log.value.push({ who: 'status', text })
  scroll()
})
watch(() => props.runId, () => { log.value = []; open.value = false })
watch(() => props.ready, (ready) => {
  if (!ready) return
  log.value.push({ who: 'claus', text: `The report is ready. Ask me anything about it: I'll answer from its sources. I can also set things up for you, like watching a competitor or a discount in your CREEM store.` })
  open.value = true
  scroll()
})

async function scroll() {
  await nextTick()
  if (scroller.value) scroller.value.scrollTop = scroller.value.scrollHeight
}

async function send(text) {
  const message = (text ?? input.value).trim()
  if (!message || thinking.value || !props.ready) return
  input.value = ''
  const history = log.value.filter((m) => m.who !== 'status').map((m) => ({ role: m.who, text: m.text }))
  log.value.push({ who: 'founder', text: message })
  thinking.value = true
  scroll()
  try {
    const reply = await askClaus(props.runId, message, history)
    log.value.push({ who: 'claus', text: reply.answer, action: reply.action.type !== 'none' ? reply.action : null, actionState: 'pending' })
  } catch (e) {
    log.value.push({ who: 'claus', text: e.message })
  } finally {
    thinking.value = false
    scroll()
  }
}

async function confirm(msg) {
  msg.actionState = 'running'
  try {
    msg.result = await agentDo(props.runId, msg.action)
    msg.actionState = 'done'
    if (msg.action.type === 'watch') emit('watched')
  } catch (e) {
    msg.actionState = 'failed'
    msg.error = e.message
  }
  scroll()
}

// "M12" and "E61" in Claus's answers become clickable chips
const parts = (text) => text.split(/(\b[ME]\d{1,4}\b)/g).map((p) => ({ p, id: /^[ME]\d+$/.test(p) }))
function click(id) { id.startsWith('M') ? emit('move', id) : emit('cite', id) }
const lastStatus = computed(() => [...log.value].reverse().find((m) => m.who !== 'founder')?.text || props.status)
</script>

<template>
  <aside class="agent" :class="{ open }">
    <transition name="panel">
      <section v-if="open" class="panel" aria-label="Claus, your market agent">
        <header>
          <div><b>Claus</b> <span class="mono">your market agent{{ company ? ` · ${company}` : '' }}</span></div>
          <button class="x" aria-label="Close" @click="open = false">×</button>
        </header>
        <div ref="scroller" class="log">
          <template v-for="(m, i) in log" :key="i">
            <p v-if="m.who === 'status'" class="status mono">› {{ m.text }}</p>
            <div v-else :class="['msg', m.who]">
              <p><template v-for="(x, j) in parts(m.text)" :key="j"><a v-if="x.id" class="chip" :class="{ move: x.p[0] === 'M' }" @click="click(x.p)">{{ x.p }}</a><template v-else>{{ x.p }}</template></template></p>
              <div v-if="m.action" class="action">
                <p class="mono kind">proposed action</p>
                <b>{{ m.action.title }}</b>
                <p class="why">{{ m.action.why }}</p>
                <p v-if="m.action.unavailable" class="warn mono">{{ m.action.unavailable }}</p>
                <p v-else-if="m.action.type !== 'watch' && creem?.creem_mode === 'live' && m.actionState === 'pending'" class="warn mono">
                  Live CREEM store: this creates a real {{ m.action.type === 'discount' ? 'discount code' : 'product' }}.</p>
                <div v-if="m.actionState === 'pending' && !m.action.unavailable" class="btns">
                  <button class="btn gold small" @click="confirm(m)">{{ ACTION_LABEL[m.action.type] }}</button>
                  <button class="btn ghost small" @click="m.actionState = 'declined'">Not now</button>
                </div>
                <p v-else-if="m.actionState === 'running'" class="mono">Working on it…</p>
                <p v-else-if="m.actionState === 'declined'" class="mono muted">Not done.</p>
                <p v-else-if="m.actionState === 'failed'" class="warn">{{ m.error }}</p>
                <div v-else-if="m.actionState === 'done'" class="done">
                  <template v-if="m.result.type === 'watch'">✓ Watching {{ m.result.added.length ? m.result.added.join(', ') : 'already' }} ·
                    {{ m.result.monitors }} monitors. Findings show up in Keep watching.</template>
                  <template v-else>✓ Created<template v-if="m.result.code"> code <b>{{ m.result.code }}</b></template>.
                    <a v-if="m.result.checkout_url" :href="m.result.checkout_url" target="_blank" rel="noopener">Open the checkout</a></template>
                </div>
              </div>
            </div>
          </template>
          <p v-if="thinking" class="msg claus typing"><i /><i /><i /></p>
        </div>
        <div v-if="ready && log.filter((m) => m.who === 'founder').length === 0" class="sugg">
          <button v-for="s in suggestions" :key="s" @click="send(s)">{{ s }}</button>
        </div>
        <form class="ask" @submit.prevent="send()">
          <input v-model="input" :disabled="!ready || thinking" :placeholder="ready ? 'Ask Claus about your market…' : 'Claus is still reading…'" />
          <button class="btn gold small" :disabled="!ready || thinking || !input.trim()">Ask</button>
        </form>
      </section>
    </transition>
    <button v-if="!open" class="pill" @click="open = true">
      <span class="txt">{{ lastStatus }}</span>
      <span v-if="busy" class="dots" aria-hidden="true"><i /><i /><i /></span>
    </button>
    <button class="me" :aria-label="open ? 'Claus' : 'Open Claus'" @click="open = !open"><Claus :walking="busy" /></button>
  </aside>
</template>

<style scoped>
.agent { position: fixed; right: 18px; bottom: 12px; z-index: 50; display: flex; align-items: flex-end; gap: 8px; }
.me { background: none; border: 0; padding: 0; filter: drop-shadow(0 10px 14px #0008); }
.pill { max-width: 340px; margin-bottom: 56px; display: inline-flex; gap: 8px; align-items: center; background: var(--paper);
  color: var(--ink); border: 0; border-radius: 14px 14px 4px 14px; padding: 9px 14px; font-size: 15px; text-align: left;
  box-shadow: 0 16px 34px -16px #000c; }
.pill .txt { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.panel { width: min(420px, calc(100vw - 110px)); height: min(600px, calc(100vh - 40px)); display: flex; flex-direction: column;
  background: var(--paper); color: var(--ink); border-radius: 16px 16px 4px 16px; box-shadow: 0 30px 60px -20px #000d; overflow: hidden; }
header { display: flex; justify-content: space-between; align-items: center; padding: 12px 16px; background: var(--night); color: var(--paper); }
header b { font-family: var(--display); font-weight: 400; font-size: 20px; }
header .mono { color: var(--frost); }
.x { background: none; border: 0; color: var(--frost); font-size: 22px; line-height: 1; }
.log { flex: 1; overflow-y: auto; padding: 12px 14px; display: flex; flex-direction: column; gap: 8px; }
.status { margin: 0; color: var(--ink-soft); font-size: 12px; }
.msg { max-width: 92%; padding: 9px 12px; border-radius: 12px; font-size: 15.5px; line-height: 1.45; }
.msg p { margin: 0; }
.msg.claus { background: #fff; align-self: flex-start; border-bottom-left-radius: 4px; }
.msg.founder { background: var(--night-3); color: var(--paper); align-self: flex-end; border-bottom-right-radius: 4px; }
.msg .chip { margin: 0 1px; font-size: 11px; }
.action { margin-top: 8px; padding: 10px 12px; border: 1px dashed #c9b27a; border-radius: 10px; background: #fffaf0; }
.action .kind { color: var(--ink-soft); font-size: 11px; text-transform: uppercase; letter-spacing: .08em; }
.action .why { font-size: 14px; color: var(--ink-soft); margin-top: 2px; }
.btns { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
.btn.small { font-size: 14px; padding: 6px 12px; }
.btn.ghost { color: var(--ink); }
.warn { color: var(--wax); font-size: 12px; margin-top: 4px; }
.muted { color: var(--ink-soft); }
.done { margin-top: 6px; color: var(--pine); font-size: 14px; }
.typing { display: inline-flex; gap: 4px; }
.typing i, .dots i { width: 6px; height: 6px; border-radius: 50%; background: var(--wax); animation: dot 1s infinite alternate; }
.typing i:nth-child(2), .dots i:nth-child(2) { animation-delay: .2s; }
.typing i:nth-child(3), .dots i:nth-child(3) { animation-delay: .4s; }
.dots { display: inline-flex; gap: 3px; flex: none; }
@keyframes dot { from { opacity: .25; } to { opacity: 1; } }
.sugg { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 14px 8px; }
.sugg button { background: #fff; border: 1px solid var(--rule); border-radius: 99px; padding: 3px 10px; font-size: 13.5px; color: var(--ink); }
.sugg button:hover { border-color: var(--gold); }
.ask { display: flex; gap: 8px; padding: 10px 12px; border-top: 1px solid var(--rule); }
.ask input { flex: 1; font: inherit; font-size: 15px; padding: 7px 10px; border: 1px solid var(--rule); border-radius: 8px; background: #fff; }
.panel-enter-active, .panel-leave-active { transition: all .3s var(--ease); transform-origin: bottom right; }
.panel-enter-from, .panel-leave-to { opacity: 0; transform: scale(.92) translateY(10px); }
@media (max-width: 640px) { .pill { max-width: 200px; font-size: 13px; } }
</style>
