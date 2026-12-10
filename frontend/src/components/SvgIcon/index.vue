<template>
  <span
    v-if="svgContent"
    :class="['svg-icon', className]"
    aria-hidden="true"
    v-html="svgContent"
  />
  <svg v-else :class="['svg-icon', className]" aria-hidden="true">
    <use :xlink:href="iconName" />
  </svg>
</template>

<script setup>
import { computed } from 'vue'

const svgModules = import.meta.glob('@/icons/svg/*.svg', {
  query: '?raw',
  import: 'default',
  eager: true
})

const props = defineProps({
  iconClass: {
    type: String,
    required: true
  },
  className: {
    type: String,
    default: ''
  }
})

const iconName = computed(() => `#icon-${props.iconClass}`)

const svgContent = computed(() => {
  const entry = Object.entries(svgModules).find(([path]) => path.endsWith(`/${props.iconClass}.svg`))
  return entry ? entry[1] : ''
})
</script>

<style scoped>
.svg-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1em;
  height: 1em;
  vertical-align: -0.15em;
  fill: currentColor;
  overflow: hidden;
}

.svg-icon :deep(svg) {
  width: 100%;
  height: 100%;
  fill: currentColor;
}
</style>
