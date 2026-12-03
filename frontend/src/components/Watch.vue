<script setup>
// Watch is Precedent's paid plan: pay through CREEM, then Keenable monitors start on every competitor.
import { onMounted, ref } from 'vue'
import { briefing, portal, verifyWatch, watch as startWatch, watchFeed } from '../api.js'

const props = defineProps({ runId: String, competitors: Array, checkoutId: String })
const emit = defineEmits(['verified'])
const LABEL = { baseline: 'pricing page baseline saved: changes from here are reported', page: 'pricing page changed', search: 'news' }
const feed = ref(null)
const brief = ref(null)
const briefing_busy = ref(false)
const busy = ref('')
const error = ref('')

async function load() {
  feed.value = await watchFeed(props.runId).catch(() => null)
  if (feed.value?.watching) {
    briefing_busy.value = true
    brief.value = (await briefing(props.runId).catch(() => ({}))).briefing || null
    briefing_busy.value = false
  }
}
async function start() {
  busy.value = 'pay'
  error.value = ''
  try {
    const res = await startWatch(props.runId)
    if (res.pay_url) { window.location.href = res.pay_url; return }
    await load()
  } catch (e) {
    error.value = e.message
  }
  busy.value = ''
}
async function manage() {
  const res = await portal(props.runId).catch(() => ({}))
  if (res.url) window.open(res.url, '_blank', 'noopener')
  else error.value = 'CREEM has no portal link for this subscription yet.'
}
onMounted(async () => {
  if (props.checkoutId) {
    busy.value = 'verify'
    try { await verifyWatch(props.runId, props.checkoutId) } catch (e) { error.value = e.message }
    emit('verified')
    busy.value = ''
  }
  await load()
})
</script>

<template>
  <div class="watch paper">
    <div class="pitch">
      <div>
        <h3>Keep watching <span v-if="feed && !feed.watching" class="price mono">{{ feed.price }}</span></h3>
        <p>A report is a snapshot. Watch keeps it current: a Keenable <b>page monitor</b> on each competitor's pricing page
          and a <b>news monitor</b> for their launches, rounds and hiring, checked daily. When something changes, you get a
          briefing that ties it to this report's moves and recommendations.</p>
        <p class="mono small">{{ competitors.length * 2 }} monitors · {{ competitors.map((c) => c.name).join(', ') }}</p>
      </div>
      <div class="cta">
        <p v-if="busy === 'verify'" class="mono">Checking your payment with CREEM…</p>
        <button v-else-if="!feed?.watching" class="btn gold" :disabled="!!busy" @click="start">
          {{ busy ? 'Opening CREEM…' : feed?.paid ? 'Start watching' : `Subscribe with CREEM · ${feed?.price || ''}` }}</button>
        <template v-else>
          <span class="on mono">● watching · {{ feed.monitors }} monitors<template v-if="feed.paid"> · paid via CREEM</template></span>
          <button v-if="feed.subscribed" class="link mono" @click="manage">manage subscription</button>
        </template>
      </div>
    </div>
    <p v-if="error" class="err">{{ error }}</p>
    <div v-if="feed?.watching" class="brief">
      <p class="mono who">Briefing</p>
      <p v-if="briefing_busy" class="mono">Reading what the monitors found…</p>
      <template v-else-if="brief">
        <p class="headline">“{{ brief.headline }}”</p>
        <div v-for="(a, n) in brief.alerts" :key="n" class="alert">
          <b>{{ a.company }}</b> · {{ a.what_changed }}
          <p>{{ a.why_it_matters }} <i>{{ a.suggested_action }}</i>
            <a v-for="u in a.urls" :key="u" class="chip" :href="u" target="_blank" rel="noopener">source</a></p>
        </div>
      </template>
      <p v-else class="mono">Nothing new to brief yet: only baselines so far.</p>
    </div>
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
.price { font-size: 14px; color: var(--pine); margin-left: 8px; }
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
.brief { margin-top: 16px; padding: 14px 16px; background: var(--night); color: var(--paper); border-radius: 8px; }
.brief .who { color: var(--gold); margin: 0; }
.headline { font-family: var(--display); font-size: 20px; margin: 4px 0; }
.alert { padding: 8px 0; border-top: 1px solid var(--line); }
.alert p { margin: 2px 0 0; color: #c9d6e3; }
.link { background: none; border: 0; padding: 0; color: var(--wax); text-decoration: underline; }
@media (max-width: 700px) { .pitch { grid-template-columns: 1fr; } .cta { justify-items: start; } }
</style>
