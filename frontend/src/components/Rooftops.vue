<script setup>
// The progress bar: one house per station, Claus walks the roof ridges from station to
// station and says what he's doing. Each chimney smokes once its station is done.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Claus from './Claus.vue'

const props = defineProps({
  stations: Array, // [{ key, label, sub }]
  current: String, // station key Claus is heading to
  done: Object, // { key: note }
  note: String,
})

const pos = ref(0)
const walking = ref(false)
const facing = ref('right')
const notes = ref([])
let walkTimer, noteTimer, noteId = 0

// The middle of house i, in % of the street's width
const centre = (i) => ((i + 0.5) * 100) / Math.max(props.stations.length, 1)
const target = computed(() => {
  const i = props.stations.findIndex((s) => s.key === props.current)
  return centre(Math.max(i, 0))
})
// Keep the speech bubble inside the street near either end
const side = computed(() => (pos.value > 78 ? 'right' : pos.value < 22 ? 'left' : ''))

function singAt(x) {
  notes.value.push({ id: ++noteId, x: x + (Math.random() * 3 - 1), word: ['la', 'la-la', '♪', 'ho'][Math.floor(Math.random() * 4)] })
  if (notes.value.length > 10) notes.value.shift()
}

watch(target, (x) => {
  clearTimeout(walkTimer)
  facing.value = x < pos.value ? 'left' : 'right'
  walking.value = true
  pos.value = x
  walkTimer = setTimeout(() => { walking.value = false; facing.value = 'right' }, 1500)
}, { immediate: true })

noteTimer = setInterval(() => { if (walking.value || Math.random() < 0.25) singAt(pos.value) }, 420)
onBeforeUnmount(() => { clearInterval(noteTimer); clearTimeout(walkTimer) })
</script>

<template>
  <div class="rooftops" :style="{ '--n': stations.length }">
    <div class="scene">
      <div class="street">
        <div v-for="(s, i) in stations" :key="s.key" class="house"
             :class="{ done: done[s.key] !== undefined, here: current === s.key, flat: i % 3 === 1 }">
          <span v-if="done[s.key] !== undefined" class="smoke"><i /><i /><i /></span>
          <svg viewBox="0 0 120 80" preserveAspectRatio="none" aria-hidden="true">
            <rect class="stack" x="82" y="8" width="14" height="34" rx="1.5" />
            <rect class="stack-cap" x="79" y="6" width="20" height="5" rx="2" />
            <path class="roof" :d="i % 3 === 1 ? 'M4 80 V44 L30 24 H90 L116 44 V80Z' : 'M4 80 V48 L60 14 L116 48 V80Z'" />
            <path class="snow" :d="i % 3 === 1 ? 'M4 44 L30 24 H90 L116 44' : 'M4 48 L60 14 L116 48'" />
            <rect class="window" x="50" y="54" width="20" height="16" rx="2" />
          </svg>
        </div>
      </div>
      <div class="walker" :style="{ left: pos + '%' }">
        <div v-if="note && !walking" class="bubble" :class="side">{{ note }}</div>
        <Claus :walking="walking" :facing="facing" />
      </div>
      <span v-for="n in notes" :key="n.id" class="la" :style="{ left: n.x + '%' }">{{ n.word }}</span>
    </div>
    <div class="labels">
      <div v-for="s in stations" :key="s.key" class="label" :class="{ done: done[s.key] !== undefined, here: current === s.key }">
        <b>{{ s.label }}</b>
        <span class="sub" :title="done[s.key] ?? s.sub">{{ done[s.key] ?? s.sub }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rooftops { margin-top: 8px; }
.scene { position: relative; height: 250px; }
.street { position: absolute; left: 0; right: 0; bottom: 0; height: 96px; display: grid; grid-template-columns: repeat(var(--n), 1fr); }
.house { position: relative; height: 96px; min-width: 0; }
.house svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.roof { fill: #0a1422; }
.snow { fill: none; stroke: #e9f2fa; stroke-width: 3; stroke-linejoin: round; stroke-linecap: round; opacity: .85; vector-effect: non-scaling-stroke; }
.stack { fill: #6b3a2e; }
.stack-cap { fill: #e9f2fa; }
.window { fill: #1b2a3d; transition: fill .6s; }
.house.done .window { fill: #d6a645; filter: drop-shadow(0 0 6px #d6a64599); }
.house.here .window { fill: #f0cf86; }

/* Smoke rises from the chimney (x 82..96 of 120) once the station is done */
.smoke { position: absolute; left: 74%; top: -6px; }
.smoke i { position: absolute; width: 12px; height: 12px; border-radius: 50%; background: #e9f2fa88; animation: puff 2.4s ease-out infinite; }
.smoke i:nth-child(2) { animation-delay: .8s; }
.smoke i:nth-child(3) { animation-delay: 1.6s; }
@keyframes puff { from { transform: translate(-6px, 10px) scale(.5); opacity: .9; } to { transform: translate(8px, -34px) scale(1.8); opacity: 0; } }

/* Claus stands on the ridge (about 74px above the street's foot) */
.walker { position: absolute; bottom: 72px; transform: translateX(-50%); transition: left 1.5s linear; z-index: 3; }
.bubble {
  position: absolute; bottom: 108px; left: 50%; transform: translateX(-50%);
  width: max-content; max-width: 280px; padding: 8px 12px;
  background: var(--paper); color: var(--ink); border-radius: 12px;
  font-size: 14px; line-height: 1.35; box-shadow: 0 10px 24px -10px #000a;
  animation: pop .35s var(--ease);
}
.bubble::after { content: ''; position: absolute; left: 50%; bottom: -7px; border: 7px solid transparent; border-top-color: var(--paper); border-bottom: 0; transform: translateX(-50%); }
.bubble.left { left: -10px; transform: none; }
.bubble.left::after { left: 46px; }
.bubble.right { left: auto; right: -10px; transform: none; }
.bubble.right::after { left: auto; right: 32px; transform: none; }
@keyframes pop { from { opacity: 0; translate: 0 6px; } }

.la { position: absolute; bottom: 190px; font-family: var(--display); font-size: 16px; color: var(--gold-soft); pointer-events: none; animation: sing 1.8s ease-out forwards; }
@keyframes sing { from { transform: translate(0, 0) rotate(-6deg); opacity: 1; } to { transform: translate(14px, -50px) rotate(8deg); opacity: 0; } }

/* Labels sit under the houses, one column each, so they never run into each other */
.labels { display: grid; grid-template-columns: repeat(var(--n), 1fr); gap: 10px; padding-top: 10px; border-top: 1px solid var(--line); }
.label { display: grid; gap: 3px; text-align: center; min-width: 0; color: #8aa0b5; }
.label b { font-family: var(--display); font-weight: 400; font-size: 18px; color: inherit; }
.label.done { color: var(--gold-soft); }
.label.here { color: var(--gold); }
.sub { font-size: 13px; font-style: italic; color: var(--frost); line-height: 1.3;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }

@media (max-width: 760px) {
  .label b { font-size: 13px; }
  .sub { display: none; }
  .bubble { max-width: 200px; font-size: 13px; }
}
</style>
