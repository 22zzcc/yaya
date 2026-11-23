<script setup>
import { reactive, ref, watch } from 'vue'
import { api } from '../api'
import ResultPanel from './ResultPanel.vue'

const props = defineProps({ active: Boolean })
const draft = reactive({ kind: '作品', body: '', tags: '' })
const entries = ref([])
const message = ref('')
const busy = ref(false)

async function refresh() {
  entries.value = await api('/api/materials')
}

async function update(action) {
  if (busy.value) return
  busy.value = true
  message.value = ''
  try {
    if (action) await action()
    await refresh()
  } catch (err) {
    message.value = err.message
  } finally {
    busy.value = false
  }
}

function save() {
  update(async () => {
    await api('/api/materials', { ...draft })
    Object.assign(draft, { kind: '作品', body: '', tags: '' })
    message.value = '已保存素材。'
  })
}

function remove(id) {
  update(async () => {
    await api('/api/materials/delete', { id })
    message.value = '已删除素材。'
  })
}

watch(() => props.active, active => {
  if (active) update()
}, { immediate: true })
</script>

<template>
  <div class="workspace-grid">
    <section class="card" aria-label="添加个人素材">
      <div class="card-header"><h2>添加素材</h2></div>
      <form class="form-stack" @submit.prevent="save">
        <div class="field-grid">
          <label class="field">分类
            <select v-model="draft.kind"><option>作品</option><option>灵感</option><option>态度</option><option>偏好</option><option>引用</option></select>
          </label>
          <label class="field">关键词
            <input v-model="draft.tags" maxlength="120" placeholder="例如：城市 夜晚" />
          </label>
        </div>
        <label class="field">素材正文
          <textarea v-model="draft.body" maxlength="4000" placeholder="收下一句、一个观点，或一次写词取舍" rows="5" required />
        </label>
        <button class="primary align-start" type="submit" :disabled="busy">保存素材</button>
      </form>
    </section>
    <ResultPanel title="个人创作库" :message="message" :busy="busy" :empty="!busy && !entries.length"
      empty-title="这里还没有素材" empty-body="保存作品、灵感或表达偏好，改写时可以选择参考。">
      <article v-for="entry in entries" :key="entry.id" class="candidate">
        <p class="candidate-label">{{ [entry.kind, entry.tags].filter(Boolean).join(' · ') }}</p>
        <p class="preserve-line">{{ entry.body }}</p>
        <button class="text-button danger" type="button" :disabled="busy" @click="remove(entry.id)">删除素材</button>
      </article>
    </ResultPanel>
  </div>
</template>
