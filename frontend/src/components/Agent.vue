<script setup>
// Claus: the assistant who does the legwork and talks the founder through it.
import { ref, watch } from 'vue'
import Claus from './Claus.vue'

const props = defineProps({ message: String, busy: Boolean })
const open = ref(true)
const key = ref(0)
watch(() => props.message, () => { key.value++; open.value = true })
</script>

<template>
  <aside class="agent" :class="{ busy }" aria-live="polite">
    <transition name="pop" mode="out-in">
      <div v-if="open && message" :key="key" class="bubble">
        <button class="x" aria-label="Hide" @click="open = false">×</button>
        <span class="who mono">Claus · your agent</span>
        <p>{{ message }}</p>
        <span v-if="busy" class="dots" aria-hidden="true"><i /><i /><i /></span>
      </div>
    </transition>
    <button class="me" :aria-label="open ? 'Claus' : 'Show Claus'" @click="open = true">
      <Claus :walking="busy" />
    </button>
  </aside>
</template>

<style scoped>
.agent { position: fixed; right: 22px; bottom: 16px; z-index: 50; display: flex; align-items: flex-end; gap: 6px; pointer-events: none; }
.agent > * { pointer-events: auto; }
.me { background: none; border: 0; padding: 0; filter: drop-shadow(0 10px 14px #0008); }
.bubble {
  position: relative; max-width: 320px; margin-bottom: 64px; padding: 12px 16px 12px;
  background: var(--paper); color: var(--ink); border-radius: 14px 14px 4px 14px;
  box-shadow: 0 20px 40px -18px #000c; font-size: 16px; line-height: 1.4;
}
.bubble p { margin: 2px 0 0; }
.who { color: var(--ink-soft); font-size: 11px; }
.x { position: absolute; top: 4px; right: 8px; background: none; border: 0; color: var(--ink-soft); font-size: 18px; line-height: 1; }
.dots { display: inline-flex; gap: 4px; margin-top: 6px; }
.dots i { width: 6px; height: 6px; border-radius: 50%; background: var(--wax); animation: dot 1s infinite alternate; }
.dots i:nth-child(2) { animation-delay: .2s; } .dots i:nth-child(3) { animation-delay: .4s; }
@keyframes dot { from { opacity: .25; transform: translateY(0); } to { opacity: 1; transform: translateY(-3px); } }
.pop-enter-active, .pop-leave-active { transition: all .3s var(--ease); }
.pop-enter-from, .pop-leave-to { opacity: 0; transform: translateY(8px) scale(.97); }
@media (max-width: 640px) { .bubble { max-width: 230px; font-size: 14px; } }
</style>
