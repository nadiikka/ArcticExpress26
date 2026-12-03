<script setup>
defineProps({ items: Array })

const money = (v) => (v === null || v === undefined ? '—' : v === 0 ? 'free' : `${v}/mo`)
const stampText = { nice: 'Nice', naughty: 'Naughty', too_recent: 'Too soon' }
</script>

<template>
  <ol class="ledger">
    <li v-for="(p, i) in items" :key="p.id" :id="p.id" class="entry rise" :style="{ '--d': i }">
      <span class="pid mono">{{ p.id }}</span>
      <div class="what">
        <h3>{{ p.company }} <em>{{ p.label.toLowerCase() }}</em></h3>
        <p class="move">
          <span class="tier">{{ p.tier }}</span>
          <span class="mono">{{ money(p.before) }}</span>
          <span class="arrow">→</span>
          <span class="mono">{{ money(p.after) }}</span>
          <span class="when">on {{ p.date }}</span>
        </p>
        <p class="why">{{ p.verdict_reason }}<template v-if="p.revenue_effect_pct !== null && p.revenue_effect_pct !== undefined">
          · your sales <b :class="p.revenue_effect_pct >= 0 ? 'up' : 'down'">{{ p.revenue_effect_pct > 0 ? '+' : '' }}{{ p.revenue_effect_pct }}%</b> in the two weeks after</template></p>
        <p v-if="p.audit" class="audit" :class="{ caught: p.audit.startsWith('caught') }">✓✓ {{ p.audit }}</p>
        <a class="chip" :href="p.source_url" target="_blank" rel="noopener">snapshot {{ p.before_date }} → {{ p.date }}</a>
      </div>
      <span class="stamp" :class="p.verdict">{{ stampText[p.verdict] }}</span>
    </li>
  </ol>
</template>

<style scoped>
.ledger { list-style: none; margin: 0; padding: 0; }
.entry { display: grid; grid-template-columns: 54px 1fr auto; gap: 14px; align-items: start; padding: 18px 4px 16px; border-bottom: 1px dashed #b9a57d; }
.pid { color: var(--wax); padding-top: 4px; }
h3 { font-size: 21px; line-height: 1.2; }
h3 em { font-family: var(--body); font-style: italic; font-size: 18px; color: var(--ink-soft); }
.move { margin: 4px 0 0; display: flex; flex-wrap: wrap; gap: 8px; align-items: baseline; }
.tier { font-weight: 500; }
.arrow { color: var(--gold); font-weight: 500; }
.when { color: var(--ink-soft); font-size: 15px; font-style: italic; }
.why { margin: 2px 0 6px; font-size: 15px; color: var(--ink-soft); }
.why b { font-family: var(--mono); font-weight: 500; font-size: 13px; }
.why b.up { color: var(--pine); }
.why b.down { color: var(--wax); }
.audit { margin: 0 0 8px; font-size: 14px; color: var(--pine); }
.audit.caught { color: var(--wax-deep); background: #f6d9cf; display: inline-block; padding: 1px 8px; border-radius: 3px; animation: flash 1.4s ease-out 2; }
.stamp { margin-top: 8px; }
@keyframes flash { 50% { background: #efb7a6; } }
</style>
