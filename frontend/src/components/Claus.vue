<script setup>
defineProps({ walking: Boolean, facing: { type: String, default: 'right' } })
</script>

<template>
  <svg class="claus" :class="{ walking }" :style="{ transform: facing === 'left' ? 'scaleX(-1)' : 'none' }"
       viewBox="0 0 72 100" width="72" height="100" aria-hidden="true">
    <g class="leg a"><rect x="24" y="74" width="9" height="16" rx="3" fill="#b8322a" /><rect x="21" y="86" width="14" height="9" rx="4" fill="#231d17" /></g>
    <g class="leg b"><rect x="39" y="74" width="9" height="16" rx="3" fill="#b8322a" /><rect x="37" y="86" width="14" height="9" rx="4" fill="#231d17" /></g>
    <g class="body">
      <ellipse cx="36" cy="62" rx="20" ry="17" fill="#c63a30" />
      <rect x="34" y="46" width="4" height="30" fill="#f7fbff" />
      <rect x="16" y="64" width="40" height="6" fill="#231d17" />
      <rect x="31" y="63" width="10" height="8" rx="1.5" fill="none" stroke="#d6a645" stroke-width="2" />
      <g class="arm l"><ellipse cx="15" cy="58" rx="6" ry="9" fill="#c63a30" transform="rotate(20 15 58)" /><circle cx="12" cy="66" r="4.5" fill="#1f5a45" /></g>
      <g class="arm r"><ellipse cx="57" cy="58" rx="6" ry="9" fill="#c63a30" transform="rotate(-20 57 58)" /><circle cx="60" cy="66" r="4.5" fill="#1f5a45" /></g>
      <circle cx="36" cy="32" r="14" fill="#f3c9b0" />
      <path d="M22 34 Q24 53 36 55 Q48 53 50 34 Q44 40 36 39 Q28 40 22 34Z" fill="#f7fbff" />
      <ellipse cx="36" cy="38" rx="6" ry="3" fill="#f7fbff" />
      <circle cx="36" cy="35" r="2.6" fill="#e98f72" />
      <g class="eyes"><circle cx="31" cy="30" r="1.8" fill="#231d17" /><circle cx="41" cy="30" r="1.8" fill="#231d17" /></g>
      <circle cx="27" cy="34" r="2.5" fill="#f2a0a0" />
      <circle cx="45" cy="34" r="2.5" fill="#f2a0a0" />
      <path class="hat" d="M22 24 Q30 2 54 8 Q46 14 48 24Z" fill="#c63a30" />
      <circle class="pom" cx="55" cy="8" r="4.5" fill="#f7fbff" />
      <rect x="20" y="20" width="32" height="7" rx="3.5" fill="#f7fbff" />
    </g>
  </svg>
</template>

<style scoped>
.claus { display: block; overflow: visible; transition: transform .25s; }
.leg, .arm { transform-box: fill-box; transform-origin: 50% 0; }
.body { animation: breathe 1.6s ease-in-out infinite alternate; }
.walking .body { animation: bob .3s ease-in-out infinite alternate; }
.walking .leg.a { animation: step .3s ease-in-out infinite alternate; }
.walking .leg.b { animation: step .3s ease-in-out infinite alternate-reverse; }
.walking .arm.l { animation: swing .3s ease-in-out infinite alternate-reverse; }
.walking .arm.r { animation: swing .3s ease-in-out infinite alternate; }
.eyes { animation: blink 4.5s infinite; transform-box: fill-box; transform-origin: center; }
.pom { transform-box: fill-box; transform-origin: center; animation: pom 1.2s ease-in-out infinite alternate; }
@keyframes step { from { transform: rotate(-24deg); } to { transform: rotate(24deg); } }
@keyframes swing { from { transform: rotate(-14deg); } to { transform: rotate(14deg); } }
@keyframes bob { from { transform: translateY(0); } to { transform: translateY(-3px); } }
@keyframes breathe { from { transform: translateY(0); } to { transform: translateY(-1.5px); } }
@keyframes blink { 0%, 94%, 100% { transform: scaleY(1); } 96% { transform: scaleY(.1); } }
@keyframes pom { from { transform: translate(0, 0); } to { transform: translate(1px, 2px); } }
</style>
