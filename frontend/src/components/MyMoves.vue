<script setup>
// The founder's own moves, started in CREEM from this report, and how each is doing:
// checkout paid, discount redeemed, orders and revenue since it started.
import { onMounted, ref } from 'vue'
import { myMoves } from '../api.js'

const props = defineProps({ runId: String })
const items = ref([])
const busy = ref(false)
const KIND = { discount: 'discount', annual_plan: 'annual plan', new_tier: 'new plan' }

async function load() {
  busy.value = true
  items.value = (await myMoves(props.runId).catch(() => ({ items: [] }))).items
  busy.value = false
}
onMounted(load)
defineExpose({ load })
</script>

<template>
  <div v-if="items.length" class="mine paper rise">
    <div class="top">
      <h3>Your moves <span class="mono">tracked in CREEM</span></h3>
      <button class="link mono" :disabled="busy" @click="load">{{ busy ? 'checking…' : 'check again' }}</button>
    </div>
    <ul>
      <li v-for="m in items" :key="m.id">
        <span class="id mono">{{ m.id }}</span>
        <div>
          <b>{{ m.title }}</b>
          <p class="mono">{{ KIND[m.kind] }} · started {{ m.created }}<template v-if="m.code"> · code {{ m.code }}</template></p>
        </div>
        <div class="nums mono">
          <span :class="{ ok: m.paid }">{{ m.paid ? '✓ checkout paid' : 'checkout open' }}</span>
          <span v-if="m.redeemed !== null">redeemed {{ m.redeemed }}×</span>
          <span>{{ m.orders }} orders · {{ m.revenue }}</span>
          <a v-if="!m.paid && m.checkout_url" :href="m.checkout_url">pay with a test card</a>
        </div>
      </li>
    </ul>
    <p class="note">Tracked like your competitors' moves: what you did, and what followed. Numbers come straight from your CREEM store.</p>
  </div>
</template>

<style scoped>
.mine { padding: 18px 24px; }
.top { display: flex; justify-content: space-between; align-items: baseline; }
h3 { font-size: 24px; }
h3 .mono { font-size: 12px; color: var(--ink-soft); }
ul { list-style: none; padding: 0; margin: 8px 0 0; }
li { display: grid; grid-template-columns: 40px 1fr auto; gap: 12px; align-items: center; padding: 10px 0; border-top: 1px solid var(--rule); }
.id { color: var(--gold); font-size: 15px; }
li p { margin: 2px 0 0; color: var(--ink-soft); font-size: 12px; }
.nums { display: grid; gap: 2px; justify-items: end; font-size: 12.5px; color: var(--ink-soft); }
.nums .ok { color: var(--pine); }
.note { color: var(--ink-soft); font-size: 14px; margin: 8px 0 0; }
.link { background: none; border: 0; color: var(--wax); text-decoration: underline; padding: 0; }
@media (max-width: 700px) { li { grid-template-columns: 1fr; } .nums { justify-items: start; } }
</style>
