<template>
  <span class="orb" aria-hidden="true">
    <span class="visor"><i /><i /></span>
    <svg viewBox="0 0 28 28" fill="currentColor">
      <path d="M16 1Q17 12 27 13Q17 14 16 25Q15 14 5 13Q15 12 16 1M5 0Q5 5 10 5Q5 5 5 10Q5 5 0 5Q5 5 5 0" />
    </svg>
  </span>
</template>

<style scoped>
.orb {
  position: relative;
  display: inline-grid;
  place-items: center;
  flex: none;
  width: 1em;
  height: 1em;
  border-radius: 53% 53% 48% 48%;
  background:
    radial-gradient(ellipse at 42% 24%, #fff 10%, #dcfaff 29%, transparent 57%),
    linear-gradient(135deg, #58efff, #7584ff 58%, #d5c2ff);
  box-shadow: inset 0 .04em .06em #fff, inset 0 -.09em .1em #434de180, 0 .08em .35em #4979ff55;
  transform: rotate(-7deg);
  transition: transform .35s cubic-bezier(.2,.9,.3,1.4);
}
.visor {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: .15em;
  width: 80%;
  height: 58%;
  border-radius: 50% / 58% 58% 43% 43%;
  background: linear-gradient(155deg, #365479, #081532 54%, #162754);
  box-shadow: inset 0 .04em .05em #070e2c, 0 .035em .03em #daffff;
}
.visor i {
  width: .1em;
  height: .23em;
  border-radius: 1em;
  background: #c5ffff;
  box-shadow: 0 0 .08em #45fcff, 0 0 .16em #09ccff;
  animation: blink 6s ease-in-out infinite;
}
.orb svg {
  position: absolute;
  width: 46%;
  right: -23%;
  top: -12%;
  color: #8af7ff;
  filter: drop-shadow(0 0 .04em #477cff);
  animation: glint 4s ease-in-out infinite alternate;
}
button:hover .orb { transform: rotate(5deg) scale(1.06); }
@keyframes blink {
  0%, 47%, 51%, 100% { transform: scaleY(1); }
  49% { transform: scaleY(.12); }
}
@keyframes glint {
  from { transform: scale(.8); }
  to { transform: scale(1.12) rotate(18deg); }
}
</style>
