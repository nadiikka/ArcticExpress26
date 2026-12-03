<script setup>
import { reactive } from 'vue'
import { act } from '../api.js'

const props = defineProps({ recs: Array, runId: String, creem: Object })
const emit = defineEmits(['cite', 'move', 'watch', 'started'])
const state = reactive({})

const ACTION = {
  discount: 'Create the discount in CREEM',
  annual_plan: 'Create the annual plan in CREEM',
  new_tier: 'Create the new plan in CREEM',
}

async function start(i) {
  state[i] = { busy: true }
  try {
    state[i] = { done: await act(props.runId, i) }
    emit('started')
  } catch (e) {
    state[i] = { error: e.message }
  }
}
</script>

<template>
  <div class="recs">
    <article v-for="(r, i) in recs" :key="i" class="rec paper rise" :style="{ '--d': i }">
      <div class="rank">{{ i + 1 }}</div>
      <div class="body">
        <h3>{{ r.title }}</h3>
        <p>{{ r.why }}</p>
        <p class="cites"><span class="mono">rests on</span>
          <a v-for="p in r.precedents" :key="p" class="chip move" @click="emit('move', p)">{{ p }}</a></p>
        <dl>
          <div><dt>Expected</dt><dd>{{ r.expected_effect }}</dd></div>
          <div><dt>Risks</dt><dd>{{ r.risks.join(' · ') }}</dd></div>
        </dl>
        <footer>
          <span class="conf mono"><span class="bar"><i :style="{ width: `${Math.round(r.confidence * 100)}%` }" /></span>
            confidence {{ Math.round(r.confidence * 100) }}%</span>
          <span :class="['check', 'mono', r.check_status]">{{ r.check_status === 'supported' ? '✓' : '⚠' }} {{ r.check }}</span>
          <template v-if="ACTION[r.action]">
            <a v-if="state[i]?.done?.checkout_url" class="btn gold" :href="state[i].done.checkout_url">
              Started as {{ state[i].done.id }} · open its checkout{{ state[i].done.code ? ` · code ${state[i].done.code}` : '' }}</a>
            <button v-else class="btn" :disabled="state[i]?.busy || !creem?.creem" @click="start(i)">
              {{ state[i]?.busy ? 'Creating…' : ACTION[r.action] }}</button>
          </template>
          <button v-else-if="r.action === 'watch'" class="btn ghost dark" @click="emit('watch')">Keep watching for me</button>
        </footer>
        <p v-if="state[i]?.error" class="err">{{ state[i].error }}</p>
        <p v-if="ACTION[r.action] && creem?.creem && !state[i]?.done" class="note mono">
          {{ creem.creem_mode === 'live' ? `Live CREEM store: this creates a real ${r.action === 'discount' ? 'discount code' : 'product'}.`
            : 'CREEM test mode: pay its checkout with a test card, nothing is charged.' }}</p>
      </div>
    </article>
  </div>
</template>

<style scoped>
.recs { display: grid; gap: 18px; }
.rec { display: grid; grid-template-columns: 56px 1fr; gap: 6px; padding: 22px 26px 20px 14px; }
.rank { font-family: var(--display); font-size: 44px; line-height: 1; color: var(--gold); text-align: center; }
h3 { font-size: 25px; }
p { margin: 6px 0; }
.cites { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; color: var(--ink-soft); }
dl { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin: 10px 0; }
dt { font-family: var(--mono); font-size: 11px; text-transform: uppercase; letter-spacing: .08em; color: var(--ink-soft); }
dd { margin: 0; font-size: 16px; }
footer { display: flex; gap: 16px; align-items: center; flex-wrap: wrap; margin-top: 8px; }
footer .btn { margin-left: auto; font-size: 16px; padding: 9px 16px; text-decoration: none; }
.btn.ghost.dark { color: var(--night); }
.conf { display: inline-flex; gap: 8px; align-items: center; color: var(--ink-soft); }
.bar { width: 80px; height: 6px; background: #0000001a; border-radius: 3px; overflow: hidden; }
.bar i { display: block; height: 100%; background: var(--pine); }
.check.supported { color: var(--pine); }
.check.partly, .check.weak { color: var(--wax); }
.err { color: var(--wax); }
.note { color: var(--ink-soft); text-align: right; }
@media (max-width: 700px) { dl { grid-template-columns: 1fr; } }
</style>
