<script setup>
defineProps({ rows: Array })
const emit = defineEmits(['move'])
</script>

<template>
  <div class="playbook paper">
    <p class="sub">Every kind of move your competitors made, how often it was followed by holding or growth, and an
      honest 80% range: with a handful of cases, the range is wide.</p>
    <div v-for="r in rows" :key="r.kind" class="row">
      <div class="label"><i class="kind-dot" :style="{ '--c': `var(--k-${r.kind})` }" /> {{ r.label }}</div>
      <div class="track" :title="`80% range ${Math.round(r.range[0] * 100)}–${Math.round(r.range[1] * 100)}%`">
        <span class="range" :style="{ left: `${r.range[0] * 100}%`, width: `${(r.range[1] - r.range[0]) * 100}%`, '--c': `var(--k-${r.kind})` }" />
        <span class="point" :style="{ left: `${r.rate * 100}%` }" />
      </div>
      <div class="num mono">{{ r.worked }} of {{ r.tried }} worked</div>
      <div class="ids"><a v-for="m in r.moves" :key="m" class="chip move" @click="emit('move', m)">{{ m }}</a></div>
    </div>
    <p v-if="!rows.length" class="sub">Too few moves have an outcome yet to compare.</p>
    <div class="scale mono"><span>0%</span><span>50%</span><span>100%</span></div>
  </div>
</template>

<style scoped>
.playbook { padding: 20px 26px; }
.sub { color: var(--ink-soft); margin: 0 0 12px; font-size: 16px; }
.row { display: grid; grid-template-columns: 180px 1fr 130px; gap: 6px 16px; align-items: center; padding: 10px 0; border-top: 1px solid var(--rule); }
.label { font-family: var(--display); font-size: 18px; display: flex; gap: 8px; align-items: center; }
.track { position: relative; height: 16px; background: #0000000f; border-radius: 8px; }
.range { position: absolute; top: 3px; bottom: 3px; background: color-mix(in srgb, var(--c) 45%, transparent); border-radius: 6px; }
.point { position: absolute; top: -3px; width: 3px; height: 22px; background: var(--ink); transform: translateX(-1px); }
.num { color: var(--ink-soft); text-align: right; }
.ids { grid-column: 2 / 4; display: flex; gap: 4px; flex-wrap: wrap; }
.scale { display: grid; grid-template-columns: 180px 1fr 130px; column-gap: 16px; color: var(--ink-soft); }
.scale span:nth-child(1) { grid-column: 2; justify-self: start; }
.scale span:nth-child(2) { grid-column: 2; justify-self: center; }
.scale span:nth-child(3) { grid-column: 2; justify-self: end; }
.scale span { grid-row: 1; }
@media (max-width: 700px) { .row { grid-template-columns: 1fr; } .ids { grid-column: 1; } }
</style>
