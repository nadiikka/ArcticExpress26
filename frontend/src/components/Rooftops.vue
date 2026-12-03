<script setup>
// The progress bar: Claus walks the rooftops from station to station, and says what he's doing.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Claus from './Claus.vue'

const props = defineProps({
  stations: Array, // [{ key, label, sub }]
  current: String, // station key Claus is heading to
  done: Object, // { key: note }
  note: String,
})

const pos = ref(-6)
const walking = ref(false)
const facing = ref('right')
const notes = ref([])
let walkTimer, noteTimer, noteId = 0

const X = computed(() => props.stations.map((_, i, all) => (all.length < 2 ? 50 : 7 + (i * 86) / (all.length - 1))))
const target = computed(() => {
  const i = props.stations.findIndex((s) => s.key === props.current)
  return i < 0 ? 3 : X.value[i]
})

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
  <div class="roofline">
    <svg class="roofs" viewBox="0 0 1000 120" preserveAspectRatio="none" aria-hidden="true">
      <path d="M0 120 V70 L40 44 L80 70 V58 L150 30 L220 58 V74 L260 50 L330 50 L370 74 V60 L430 26 L490 60 V70 L540 46 L600 46 L640 70 V56 L700 30 L770 56 V72 L810 48 L880 48 L920 72 V60 L960 40 L1000 60 V120Z" />
      <path class="snowcap" d="M0 70 L40 44 L80 70 M80 58 L150 30 L220 58 M220 74 L260 50 L330 50 L370 74 M370 60 L430 26 L490 60 M490 70 L540 46 L600 46 L640 70 M640 56 L700 30 L770 56 M770 72 L810 48 L880 48 L920 72 M920 60 L960 40 L1000 60" />
    </svg>

    <div v-for="(s, i) in stations" :key="s.key" class="chimney" :style="{ left: X[i] + '%' }"
         :class="{ done: done[s.key] !== undefined, here: current === s.key }">
      <span class="smoke" v-if="done[s.key] !== undefined"><i /><i /><i /></span>
      <span class="stack" />
      <span class="label">{{ s.label }}</span>
      <span class="sub">{{ done[s.key] ?? s.sub }}</span>
    </div>

    <div class="walker" :style="{ left: pos + '%' }">
      <div class="bubble" v-if="note && !walking">{{ note }}</div>
      <Claus :walking="walking" :facing="facing" />
    </div>
    <span v-for="n in notes" :key="n.id" class="la" :style="{ left: n.x + '%' }">{{ n.word }}</span>
  </div>
</template>

<style scoped>
.roofline { position: relative; height: 330px; margin-top: 8px; }
.roofs { position: absolute; left: 0; right: 0; bottom: 0; width: 100%; height: 160px; }
.roofs path:first-child { fill: #07101c; }
.snowcap { fill: none; stroke: #e9f2fa; stroke-width: 3; stroke-linejoin: round; opacity: .85; }

.chimney { position: absolute; top: 0; bottom: 0; width: 150px; transform: translateX(-50%); }
.stack { position: absolute; bottom: 100px; left: 50%; transform: translateX(-50%); width: 26px; height: 34px; background: linear-gradient(90deg, #4a2a22, #6b3a2e 50%, #4a2a22); border-top: 5px solid #e9f2fa; border-radius: 2px 2px 0 0; transition: box-shadow .6s; }
.label { position: absolute; bottom: 42px; left: 0; right: 0; text-align: center; font-family: var(--display); font-size: 17px; color: var(--gold-soft); white-space: nowrap; }
.sub { position: absolute; bottom: 4px; left: 0; right: 0; font-size: 13px; font-style: italic; color: var(--frost); text-align: center; line-height: 1.3; }
.chimney.here .label { color: var(--gold); }
.chimney.done .stack { box-shadow: 0 0 22px 2px #d6a64566; }

.smoke { position: absolute; bottom: 140px; left: 50%; }
.smoke i { position: absolute; width: 12px; height: 12px; border-radius: 50%; background: #e9f2fa88; animation: puff 2.4s ease-out infinite; }
.smoke i:nth-child(2) { animation-delay: .8s; }
.smoke i:nth-child(3) { animation-delay: 1.6s; }
@keyframes puff { from { transform: translate(-6px, 20px) scale(.5); opacity: .9; } to { transform: translate(8px, -26px) scale(1.8); opacity: 0; } }

.walker { position: absolute; bottom: 134px; transform: translateX(-50%); transition: left 1.5s linear; z-index: 3; }
.bubble {
  position: absolute; bottom: 108px; left: 50%; transform: translateX(-50%);
  width: max-content; max-width: 260px; padding: 8px 12px;
  background: var(--paper); color: var(--ink); border-radius: 12px;
  font-size: 14px; line-height: 1.35; box-shadow: 0 10px 24px -10px #000a;
  animation: pop .35s var(--ease);
}
.bubble::after { content: ''; position: absolute; left: 50%; bottom: -7px; border: 7px solid transparent; border-top-color: var(--paper); border-bottom: 0; transform: translateX(-50%); }
@keyframes pop { from { opacity: 0; transform: translate(-50%, 6px) scale(.96); } }

.la { position: absolute; bottom: 236px; font-family: var(--display); font-size: 16px; color: var(--gold-soft); pointer-events: none; animation: sing 1.8s ease-out forwards; }
@keyframes sing { from { transform: translate(0, 0) rotate(-6deg); opacity: 1; } to { transform: translate(14px, -70px) rotate(8deg); opacity: 0; } }

@media (max-width: 760px) {
  .chimney { width: 70px; }
  .label { font-size: 13px; }
  .sub { display: none; }
}
</style>
