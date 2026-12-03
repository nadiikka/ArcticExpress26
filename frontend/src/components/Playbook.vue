<script setup>
defineProps({ rows: Array })
const pct = (v) => Math.round(v * 100)
</script>

<template>
  <div class="book">
    <div v-for="(r, i) in rows" :key="r.kind" class="row rise" :style="{ '--d': i }">
      <div class="name">{{ r.label }}</div>
      <div class="count mono">held {{ r.held }} of {{ r.tried }}</div>
      <div class="bar" :title="`80% range ${pct(r.range[0])}–${pct(r.range[1])}%`">
        <span class="range" :style="{ left: pct(r.range[0]) + '%', width: pct(r.range[1] - r.range[0]) + '%' }" />
        <span class="dot" :style="{ left: pct(r.rate) + '%' }" />
      </div>
      <div class="rng mono">{{ pct(r.range[0]) }}–{{ pct(r.range[1]) }}%</div>
      <div class="refs">
        <a v-for="id in r.precedents" :key="id" class="chip" :href="'#' + id">{{ id }}</a>
      </div>
    </div>
  </div>
</template>

<style scoped>
.row { display: grid; grid-template-columns: 1.3fr .8fr 1.6fr .7fr 1.2fr; gap: 14px; align-items: center; padding: 12px 0; border-bottom: 1px solid #ffffff14; }
.name { font-family: var(--display); font-size: 18px; color: var(--paper); }
.count, .rng { color: var(--frost); }
.bar { position: relative; height: 10px; background: #ffffff12; border-radius: 999px; }
.range { position: absolute; top: 0; bottom: 0; background: #d6a64555; border-radius: 999px; }
.dot { position: absolute; top: 50%; width: 14px; height: 14px; border-radius: 50%; background: var(--gold); transform: translate(-50%, -50%); box-shadow: 0 0 0 3px var(--night); }
.refs { display: flex; gap: 6px; flex-wrap: wrap; }
@media (max-width: 760px) { .row { grid-template-columns: 1fr 1fr; } .bar { grid-column: 1 / -1; } }
</style>
