<script setup>
import { onMounted, ref } from 'vue'
import { api } from './api'
import SingleStudio from './components/SingleStudio.vue'
import VerseStudio from './components/VerseStudio.vue'
import MaterialLibrary from './components/MaterialLibrary.vue'

const tabs = [
  { id: 'single', label: '单句改写' },
  { id: 'verse', label: '四行编排' },
  { id: 'library', label: '个人创作库' },
]
const active = ref('single')
const workspace = ref(null)
const error = ref('')
const loading = ref(false)

async function loadWorkspace() {
  error.value = ''
  loading.value = true
  try {
    workspace.value = await api('/api/workspace')
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
}

onMounted(loadWorkspace)
</script>

<template>
  <header class="topbar">
    <div class="topbar-inner">
      <button class="brand" type="button" aria-label="鸭鸭，回到单句改写" @click="active = 'single'">
        <span class="brand-icon" aria-hidden="true"><i></i><i></i><i></i></span>
        鸭鸭
      </button>
      <span v-if="workspace" class="model-state" :class="{ online: workspace.model.configured }">
        <i aria-hidden="true"></i>{{ workspace.model.configured ? workspace.model.name : '查韵模式' }}
      </span>
    </div>
  </header>

  <main class="frame">
    <div class="page-heading">
      <h1>写词工作台</h1>
      <p>找韵脚、推敲单句，或把四行的押韵和 Flow 排在一起。</p>
    </div>
    <nav class="segments" aria-label="工作台">
      <button v-for="tab in tabs" :key="tab.id" type="button"
        :aria-current="active === tab.id ? 'page' : undefined" @click="active = tab.id">
        {{ tab.label }}
      </button>
    </nav>
    <template v-if="workspace">
      <SingleStudio v-show="active === 'single'" :workspace="workspace" />
      <VerseStudio v-show="active === 'verse'" :workspace="workspace" />
      <MaterialLibrary v-show="active === 'library'" :active="active === 'library'" />
    </template>
    <div v-else class="card loading" aria-live="polite">
      <p>{{ error || '正在加载工作台…' }}</p>
      <button v-if="error" type="button" class="secondary" :disabled="loading" @click="loadWorkspace">重新加载</button>
    </div>
  </main>
</template>
