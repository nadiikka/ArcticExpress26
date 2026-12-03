<script setup>
import { computed } from 'vue'

const props = defineProps({ analysis: Object, hindsight: Object })
const emit = defineEmits(['cite', 'move'])

const drivers = computed(() => [...props.analysis.drivers].sort((a, b) => b.impact * b.uncertainty - a.impact * a.uncertainty))
const byQuad = computed(() => Object.fromEntries(props.analysis.scenarios.map((s) => [s.quadrant, s])))
const ORDER = ['low_high', 'high_high', 'low_low', 'high_low']  // grid reading order: y high on top, x high on the right
const citeKind = (id) => (id.startsWith('M') ? 'move' : 'cite')
</script>

<template>
  <div class="scen">
    <section class="drivers paper">
      <h3>Drivers</h3>
      <p class="sub">The forces behind the market, most uncertain and most important first. The top two set the axes.</p>
      <ol>
        <li v-for="(d, i) in drivers" :key="d.name" :class="{ axis: i < 2 }">
          <div class="row">
            <span class="name">{{ d.name }}</span>
            <span class="area mono">{{ d.area }}</span>
          </div>
          <div class="meters mono">
            impact <span class="pips"><i v-for="n in 5" :key="n" :class="{ on: n <= d.impact }" /></span>
            uncertainty <span class="pips u"><i v-for="n in 5" :key="n" :class="{ on: n <= d.uncertainty }" /></span>
          </div>
          <p>{{ d.why }}
            <a v-for="c in d.cites" :key="c" :class="['chip', citeKind(c) === 'move' && 'move']" @click="emit(citeKind(c), c)">{{ c }}</a></p>
        </li>
      </ol>
    </section>

    <section class="matrix">
      <div class="y-axis mono">↑ {{ analysis.axis_y }}</div>
      <div class="grid">
        <article v-for="q in ORDER" :key="q" class="quad paper" :class="[q, { hit: hindsight?.closest_scenario === q }]">
          <template v-if="byQuad[q]">
            <header>
              <h4>{{ byQuad[q].name }}</h4>
              <span class="p">{{ Math.round(byQuad[q].probability * 100) }}%</span>
            </header>
            <p>{{ byQuad[q].story }}</p>
            <p class="todo"><b>Your move:</b> {{ byQuad[q].what_to_do }}</p>
            <p class="signs mono">Watch for: {{ byQuad[q].signposts.join(' · ') }}</p>
            <span v-if="hindsight?.closest_scenario === q" class="happened mono">this is what happened</span>
          </template>
        </article>
      </div>
      <div class="x-axis mono">{{ analysis.axis_x }} →</div>
    </section>
  </div>
</template>

<style scoped>
.scen { display: grid; grid-template-columns: minmax(260px, 340px) 1fr; gap: 22px; align-items: start; }
.drivers { padding: 20px 22px; }
.drivers h3 { font-size: 24px; }
.sub { color: var(--ink-soft); font-size: 15px; margin: 4px 0 8px; }
ol { list-style: none; padding: 0; margin: 0; }
li { padding: 10px 0; border-top: 1px solid var(--rule); font-size: 15px; }
li.axis .name::before { content: 'axis · '; font-family: var(--mono); font-size: 11px; color: var(--wax); }
.row { display: flex; justify-content: space-between; gap: 8px; }
.name { font-family: var(--display); font-size: 17px; }
.area { color: var(--ink-soft); }
.meters { display: flex; gap: 8px; align-items: center; color: var(--ink-soft); margin: 2px 0; }
.pips { display: inline-flex; gap: 2px; }
.pips i { width: 8px; height: 8px; border-radius: 2px; background: #0000001a; }
.pips i.on { background: var(--night-3); }
.pips.u i.on { background: var(--gold); }
li p { margin: 4px 0 0; }
li .chip { margin-left: 3px; }

.matrix { display: grid; grid-template-columns: 26px 1fr; grid-template-rows: 1fr auto; gap: 8px; }
.y-axis { writing-mode: vertical-rl; transform: rotate(180deg); color: var(--frost); text-align: center; }
.x-axis { grid-column: 2; color: var(--frost); text-align: right; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.quad { padding: 16px 18px; position: relative; font-size: 15.5px; border-top: 4px solid transparent; }
.quad.high_high { border-top-color: var(--gold); }
.quad.hit { outline: 3px solid var(--pine); }
.quad header { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
h4 { font-family: var(--display); font-weight: 400; font-size: 20px; margin: 0; }
.p { font-family: var(--display); font-size: 26px; color: var(--wax); }
.quad p { margin: 6px 0 0; }
.todo b { font-weight: 500; }
.signs { color: var(--ink-soft); }
.happened { position: absolute; top: -12px; right: 12px; background: var(--pine); color: #fff; padding: 1px 8px; border-radius: 99px; }
@media (max-width: 900px) { .scen { grid-template-columns: 1fr; } .grid { grid-template-columns: 1fr; } }
</style>
