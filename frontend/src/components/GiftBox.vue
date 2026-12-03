<script setup>
import { onBeforeUnmount, ref } from 'vue'
import { demoOpen, giftStats, wrapGift } from '../api.js'

const props = defineProps({ committee: Object, runId: String })
const wrapped = ref(null)
const busy = ref(false)
const error = ref('')
const stats = ref({ opened: 0, revenue: 0 })
let poll

const roles = { cfo: 'CFO elf', growth: 'Growth elf', skeptic: 'Skeptic elf' }

async function wrap() {
  busy.value = true
  error.value = ''
  try {
    wrapped.value = await wrapGift(props.runId)
    clearInterval(poll)
    poll = setInterval(async () => { stats.value = await giftStats(props.runId) }, 3000)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function simulate() {
  stats.value = await demoOpen(props.runId)
}

onBeforeUnmount(() => clearInterval(poll))
</script>

<template>
  <div class="gift">
    <div class="voices">
      <blockquote v-for="(v, i) in committee.voices" :key="v.role" class="voice rise" :style="{ '--d': i }">
        <cite>{{ roles[v.role] }}</cite>
        <p>{{ v.says }}</p>
      </blockquote>
    </div>

    <div class="box-card paper rise" style="--d: 3">
      <div class="box" :class="{ open: wrapped }" aria-hidden="true">
        <span class="lid" /><span class="base" /><span class="ribbon-v" /><span class="ribbon-h" /><span class="bow" />
      </div>
      <div class="text">
        <p class="kicker mono">the gift · {{ committee.gift.kind.replace('_', ' ') }} · chosen by {{ committee.by === 'claude' ? 'Claude' : 'the house rules' }}</p>
        <h3>{{ committee.gift.title }}</h3>
        <p class="claus">“{{ committee.gift.claus_says }}”</p>
        <p class="why">{{ committee.gift.rationale }}</p>
        <p class="refs">
          <a v-for="id in committee.gift.precedents" :key="id" class="chip" :href="'#' + id">{{ id }}</a>
          <span class="conf mono">confidence {{ Math.round(committee.gift.confidence * 100) }}%</span>
        </p>
        <ul class="risks"><li v-for="r in committee.gift.risks" :key="r">{{ r }}</li></ul>

        <div class="actions" v-if="committee.gift.kind !== 'hold'">
          <button class="wrap" :disabled="busy" @click="wrap">{{ wrapped ? 'Wrapped' : busy ? 'Wrapping…' : 'Wrap it in CREEM' }}</button>
          <template v-if="wrapped">
            <a v-if="wrapped.checkout_url" class="open" :href="wrapped.checkout_url" target="_blank" rel="noopener">Open the sandbox checkout</a>
            <button v-else class="ghost" @click="simulate">Simulate a customer opening it</button>
          </template>
        </div>
        <p v-if="wrapped" class="result mono">
          <template v-if="wrapped.code">code {{ wrapped.code }} · </template>
          opened {{ stats.opened }}× · €{{ stats.revenue }}
          <template v-if="wrapped.demo"> · demo: {{ wrapped.note }}</template>
        </p>
        <p v-if="error" class="error">{{ error }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.voices { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 22px; }
.voice { margin: 0; padding: 14px 16px; border-left: 3px solid var(--gold); background: #ffffff08; }
.voice cite { font-style: normal; font-family: var(--mono); font-size: 12px; color: var(--gold); text-transform: lowercase; }
.voice p { margin: 6px 0 0; font-size: 16px; color: var(--paper); }

.box-card { display: grid; grid-template-columns: 170px 1fr; gap: 28px; padding: 32px 34px; }
.text h3 { font-size: 30px; line-height: 1.1; }
.kicker { color: var(--wax); margin: 0 0 8px; text-transform: lowercase; }
.claus { font-style: italic; font-size: 20px; margin: 10px 0; color: var(--pine); }
.why { margin: 0 0 10px; }
.refs { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin: 0; }
.conf { color: var(--ink-soft); margin-left: 6px; }
.risks { margin: 10px 0 0; padding-left: 18px; color: var(--ink-soft); font-size: 15px; }
.actions { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 18px; align-items: center; }
.wrap { background: var(--wax); color: var(--snow); border: 0; padding: 12px 22px; border-radius: 4px; font-family: var(--display); font-size: 18px; box-shadow: 0 4px 0 var(--wax-deep); transition: transform .15s var(--ease), box-shadow .15s; }
.wrap:hover:not(:disabled) { transform: translateY(-2px); box-shadow: 0 6px 0 var(--wax-deep); }
.wrap:active:not(:disabled) { transform: translateY(2px); box-shadow: 0 2px 0 var(--wax-deep); }
.wrap:disabled { opacity: .75; cursor: default; }
.open, .ghost { font-family: var(--body); font-size: 16px; color: var(--pine); background: none; border: 1.5px solid var(--pine); padding: 9px 16px; border-radius: 4px; text-decoration: none; }
.result { color: var(--ink-soft); margin: 12px 0 0; }
.error { color: var(--wax); }

/* The present itself, in CSS. When it's wrapped the lid lifts. */
.box { position: relative; width: 150px; height: 150px; margin-top: 10px; }
.base { position: absolute; left: 12px; right: 12px; bottom: 0; height: 96px; background: var(--pine); border-radius: 3px; }
.lid { position: absolute; left: 4px; right: 4px; top: 30px; height: 28px; background: #2a6e56; border-radius: 3px; transition: transform .7s var(--ease); transform-origin: 20% 100%; }
.ribbon-v { position: absolute; left: 50%; top: 30px; bottom: 0; width: 16px; transform: translateX(-50%); background: var(--wax); transition: transform .7s var(--ease); }
.ribbon-h { position: absolute; left: 12px; right: 12px; bottom: 40px; height: 14px; background: var(--wax); }
.bow { position: absolute; left: 50%; top: 6px; width: 54px; height: 28px; transform: translateX(-50%); transition: transform .7s var(--ease);
  background: radial-gradient(ellipse 13px 12px at 14px 14px, var(--wax) 98%, transparent), radial-gradient(ellipse 13px 12px at 40px 14px, var(--wax) 98%, transparent), radial-gradient(circle 6px at 27px 16px, var(--wax-deep) 98%, transparent); }
.box.open .lid { transform: translateY(-22px) rotate(-14deg); }
.box.open .bow { transform: translate(-80%, -26px) rotate(-14deg); }
.box.open .ribbon-v { transform: translateX(-50%) scaleY(.7); transform-origin: bottom; }

@media (max-width: 760px) { .voices { grid-template-columns: 1fr; } .box-card { grid-template-columns: 1fr; } }
</style>
