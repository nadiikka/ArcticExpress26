<script setup>
import { onMounted, ref } from 'vue'
import { watch as startWatch, watchFeed } from '../api.js'

const props = defineProps({ runId: String, competitors: Array })
const LABEL = { baseline: 'pricing page baseline saved: changes from here are reported', page: 'pricing page changed', search: 'news' }
const feed = ref(null)
const busy = ref(false)
const error = ref('')

async function load() { feed.value = await watchFeed(props.runId).catch(() => null) }
async function start() {
  busy.value = true
  error.value = ''
  try {
    await startWatch(props.runId)
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
onMounted(load)
</script>

<template>
  <div class="watch paper">
    <div class="pitch">
      <div>
        <h3>Keep Claus watching</h3>
        <p>A report is a snapshot. Claus can keep watch: a Keenable <b>page monitor</b> on each competitor's pricing page
          and a <b>news monitor</b> for their launches, rounds and hiring, checked daily. New moves land here, with
          their sources.</p>
        <p class="mono small">{{ competitors.length * 2 }} monitors · {{ competitors.map((c) => c.name).join(', ') }}</p>
      </div>
      <div class="cta">
        <button v-if="!feed?.watching" class="btn gold" :disabled="busy" @click="start">{{ busy ? 'Setting up…' : 'Start watching' }}</button>
        <a v-if="feed?.checkout_url" class="btn" :href="feed.checkout_url" target="_blank" rel="noopener">Subscribe with CREEM</a>
        <span v-if="feed?.watching" class="on mono">● watching · {{ feed.monitors }} monitors</span>
      </div>
    </div>
    <p v-if="error" class="err">{{ error }}</p>
    <ol v-if="feed?.watching" class="items">
      <li v-for="(i, n) in feed.items" :key="n">
        <span class="mono">{{ i.company }} · {{ LABEL[i.kind] }}<template v-if="i.when"> · {{ i.when.slice(0, 10) }}</template></span>
        <a v-if="i.url" :href="i.url" target="_blank" rel="noopener">{{ i.title }}</a><span v-else class="t">{{ i.title }}</span>
        <p v-if="i.summary">{{ i.summary }}</p>
      </li>
      <li v-if="!feed.items.length" class="empty">Nothing new yet. A new monitor only sees pages crawled after it starts,
        so the first moves show up within hours. <button class="link" @click="load">Check again</button></li>
    </ol>
  </div>
</template>

<style scoped>
.watch { padding: 22px 26px; }
.pitch { display: grid; grid-template-columns: 1fr auto; gap: 20px; align-items: center; }
h3 { font-size: 26px; }
p { margin: 6px 0; }
.small { color: var(--ink-soft); }
.cta { display: grid; gap: 8px; justify-items: end; }
.cta .btn { text-decoration: none; text-align: center; }
.on { color: var(--pine); }
.err { color: var(--wax); }
.items { list-style: none; padding: 0; margin: 14px 0 0; }
.items li { padding: 10px 0; border-top: 1px solid var(--rule); display: grid; gap: 2px; }
.items .mono { color: var(--ink-soft); }
.items a, .items .t { font-family: var(--display); font-size: 17px; }
.empty { color: var(--ink-soft); }
.link { background: none; border: 0; padding: 0; color: var(--wax); text-decoration: underline; }
@media (max-width: 700px) { .pitch { grid-template-columns: 1fr; } .cta { justify-items: start; } }
</style>
