<script setup>
defineProps({ move: Object })
const emit = defineEmits(['cite'])
const tone = (o) => ({ held: 'good', grew: 'good', reversed: 'bad', stalled: 'bad' }[o] || 'open')
</script>

<template>
  <article :id="`move-${move.id}`" class="move">
    <header>
      <span class="id mono">{{ move.id }}</span>
      <span class="kind mono"><i class="kind-dot" :style="{ '--c': `var(--k-${move.kind})` }" />{{ move.kind_label }}</span>
      <span class="when mono">{{ move.date }}</span>
      <span class="co">{{ move.company }}</span>
    </header>
    <h3>{{ move.title }}</h3>
    <p class="detail">{{ move.detail }}
      <a v-for="e in move.evidence" :key="e" class="chip" @click="emit('cite', e)">{{ e }}</a></p>
    <p class="next" :class="tone(move.outcome)">
      <b>What followed:</b> {{ move.outcome_label }}<template v-if="move.outcome_note">. {{ move.outcome_note }}</template>
      <a v-for="e in move.outcome_evidence" :key="e" class="chip" @click="emit('cite', e)">{{ e }}</a>
    </p>
    <p class="meta mono">
      <span :class="['check', move.check_status]">{{ move.check_status === 'sourced' ? '✓' : '⚠' }} {{ move.check }}</span>
      <span v-if="move.revenue_effect_pct != null"> · your revenue {{ move.revenue_effect_pct > 0 ? '+' : '' }}{{ move.revenue_effect_pct }}% in the 14 days after</span>
    </p>
  </article>
</template>

<style scoped>
.move { padding: 16px 0; border-top: 1px solid var(--rule); }
header { display: flex; gap: 12px; align-items: baseline; flex-wrap: wrap; }
.id { color: #23476b; font-weight: 500; }
.kind { display: inline-flex; gap: 6px; align-items: center; color: var(--ink-soft); }
.when { color: var(--ink-soft); }
.co { font-weight: 600; font-size: 14px; margin-left: auto; }
h3 { font-size: 17px; margin: 4px 0 2px; }
.detail { margin: 0; }
.detail .chip, .next .chip { margin-left: 4px; }
.next { margin: 6px 0 0; padding: 6px 10px; border-left: 3px solid; background: #f9fafb; border-radius: 0 6px 6px 0; }
.next.good { border-color: var(--pine); }
.next.bad { border-color: var(--wax); }
.next.open { border-color: #b5a891; }
.meta { margin: 6px 0 0; color: var(--ink-soft); }
.check.sourced { color: var(--pine); }
.check.weak { color: var(--wax); }
</style>
