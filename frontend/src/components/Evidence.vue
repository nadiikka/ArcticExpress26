<script setup>
import { computed, ref } from 'vue'

const props = defineProps({ items: Array, used: Object })
const onlyUsed = ref(true)
const SOURCE = { search: 'Keenable Search', fetch: 'Keenable Fetch', history: 'point-in-time search', live: 'live fetch, today' }
const shown = computed(() => props.items.filter((e) => !onlyUsed.value || props.used.has(e.id)))
const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, '') } catch { return u } }
</script>

<template>
  <div class="evidence paper">
    <label class="toggle mono"><input v-model="onlyUsed" type="checkbox" /> only sources cited in this report
      ({{ used.size }} of {{ items.length }})</label>
    <ol>
      <li v-for="e in shown" :id="`ev-${e.id}`" :key="e.id">
        <span class="id mono">{{ e.id }}</span>
        <div>
          <a :href="e.url" target="_blank" rel="noopener" class="title">{{ e.title }}</a>
          <p class="meta mono">{{ host(e.url) }}<template v-if="e.published_at"> · {{ e.published_at.slice(0, 10) }}</template>
            · {{ SOURCE[e.source] || e.source }}<template v-if="e.company"> · about {{ e.company }}</template></p>
          <p class="snip">{{ e.snippet.replace(/[#*!\[\]]/g, '').slice(0, 280) }}…</p>
        </div>
      </li>
    </ol>
  </div>
</template>

<style scoped>
.evidence { padding: 18px 26px; }
.toggle { display: inline-flex; gap: 8px; align-items: center; color: var(--ink-soft); }
ol { list-style: none; padding: 0; margin: 8px 0 0; }
li { display: grid; grid-template-columns: 52px 1fr; gap: 8px; padding: 10px 6px; border-top: 1px solid var(--rule); border-radius: 4px; }
.id { color: #6b4d12; font-weight: 500; padding-top: 3px; }
.title { font-family: var(--display); font-size: 17px; text-decoration: none; }
.title:hover { text-decoration: underline; }
.meta { color: var(--ink-soft); margin: 2px 0; }
.snip { margin: 2px 0 0; font-size: 15px; color: #3d342b; }
</style>
