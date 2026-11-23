<script setup>
defineProps({
  title: { type: String, required: true },
  message: { type: String, default: '' },
  busy: { type: Boolean, default: false },
  empty: { type: Boolean, default: false },
  emptyTitle: { type: String, default: '' },
  emptyBody: { type: String, default: '' },
})
</script>

<template>
  <section class="card result-panel" :aria-label="title" :aria-busy="busy">
    <div class="card-header"><h2>{{ title }}</h2><slot name="action" /></div>
    <p v-if="message" :class="['status', { 'is-working': busy }]" role="status">{{ message }}</p>
    <div v-if="empty" class="empty-result">
      <div class="wave-mark" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></div>
      <h3>{{ emptyTitle }}</h3>
      <p>{{ emptyBody }}</p>
    </div>
    <slot v-else />
  </section>
</template>
