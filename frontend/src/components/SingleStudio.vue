<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { api, showSounds, stream } from '../api'
import ResultPanel from './ResultPanel.vue'

const props = defineProps({ workspace: { type: Object, required: true } })
const { limits, single } = props.workspace
const defaults = () => ({
  text: '', target: '', line: 0, intent: '', context: '', reply: '',
  search_query: '', avoid: '', personal: false, ...single,
})
const draft = reactive(defaults())
const session = ref(localStorage.getItem('yaya-session') || '')
const state = ref(null)
const busy = ref(false)
const message = ref('')
const selectedWord = ref(null)
const expanded = ref(false)
const input = ref(null)
const result = computed(() => state.value?.result)

function useExample() {
  Object.assign(draft, { text: '末班车载着回忆驶出海港', target: '开场', size: 2, mode: 'strict' })
  input.value?.focus()
}

function newDraft() {
  Object.assign(draft, defaults())
  localStorage.removeItem('yaya-session')
  session.value = ''
  state.value = null
  message.value = ''
  selectedWord.value = null
  expanded.value = false
  input.value?.focus()
}

async function generate() {
  if (busy.value) return
  busy.value = true
  message.value = '正在准备候选…'
  state.value = null
  selectedWord.value = null
  try {
    state.value = await stream('/api/generate', { ...draft, line: draft.line || 0, session: session.value },
      status => { message.value = status })
    session.value = state.value.session
    localStorage.setItem('yaya-session', session.value)
    message.value = result.value.note.trim()
  } catch (err) {
    message.value = err.message
  } finally {
    busy.value = false
  }
}

async function adopt(index) {
  if (busy.value) return
  busy.value = true
  try {
    state.value = await api('/api/select', { session: session.value, round: state.value.round, index })
    draft.text = state.value.selected_text
    message.value = '已把采用稿放回编辑区。'
    input.value?.focus()
  } catch (err) {
    message.value = err.message
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  if (!session.value) return
  busy.value = true
  try {
    state.value = await api('/api/session/' + encodeURIComponent(session.value))
    Object.assign(draft, state.value.task)
    if (state.value.selected_text) draft.text = state.value.selected_text
    expanded.value = Boolean(draft.context || draft.reply || draft.search_query || draft.avoid || draft.personal)
    message.value = result.value.note.trim()
  } catch (err) {
    session.value = ''
    localStorage.removeItem('yaya-session')
    message.value = err.message
  } finally {
    busy.value = false
  }
})
</script>

<template>
  <div class="workspace-grid">
    <section class="card" aria-label="单句编辑">
      <div class="card-header">
        <h2>单句改写</h2>
        <button class="text-button" type="button" :disabled="busy" @click="useExample">试用示例</button>
      </div>
      <form class="form-stack" @submit.prevent="generate">
        <label class="field">原文
          <textarea ref="input" v-model="draft.text" rows="4" :maxlength="limits.text" required
            placeholder="写一句，或贴上一段挑一句改" />
        </label>
        <div class="field-grid">
          <label class="field">目标韵脚
            <input v-model="draft.target" :maxlength="limits.target" placeholder="默认取原文末尾" />
          </label>
          <label class="field">几押
            <select v-model.number="draft.size"><option :value="1">单押</option><option :value="2">双押</option><option :value="3">三押</option></select>
          </label>
        </div>
        <label class="field">想怎么改
          <input v-model="draft.intent" :maxlength="limits.intent" placeholder="例如：语气更口语，留住离别的感觉" />
        </label>
        <details :open="expanded" class="disclosure" @toggle="expanded = $event.currentTarget.open">
          <summary>更多设置</summary>
          <div class="field-grid detail-body">
            <label class="field">押韵规则
              <select v-model="draft.mode"><option value="strict">严格同韵母</option><option value="group">允许同韵部</option></select>
            </label>
            <label class="field">修改行
              <input v-model.number="draft.line" type="number" min="0" placeholder="0 表示最后一行" />
              <span class="hint">填 0 修改最后一行</span>
            </label>
            <label class="field">内容取舍
              <select v-model="draft.policy"><option value="related">主题相关</option><option value="preserve">严格保意</option><option value="sound">音韵优先</option></select>
            </label>
            <label class="field">场景
              <select v-model="draft.skill"><option value="basic">基础押韵</option><option value="meme">梗／典故</option><option value="reply">回应观点</option></select>
            </label>
            <label class="field span-all">参考上下文
              <textarea v-model="draft.context" :maxlength="limits.context" rows="2" />
            </label>
            <label class="field span-all" v-if="draft.skill === 'reply' || draft.reply">回应目标
              <input v-model="draft.reply" :maxlength="limits.reply" placeholder="输入对方的原话或观点" />
            </label>
            <label class="field">搜索词
              <input v-model="draft.search_query" :maxlength="limits.search_query" placeholder="搜索梗或典故" />
            </label>
            <label class="field">禁用词
              <input v-model="draft.avoid" :maxlength="limits.avoid" placeholder="用空格分隔" />
            </label>
            <label class="check span-all"><input v-model="draft.personal" type="checkbox" /> 参考个人创作库</label>
          </div>
        </details>
        <div class="form-actions">
          <button class="primary" type="submit" :disabled="busy">{{ busy ? '处理中…' : '生成候选' }}</button>
          <button class="text-button neutral" type="button" :disabled="busy" @click="newDraft">新草稿</button>
        </div>
      </form>
    </section>

    <ResultPanel title="改写结果" :message="message" :busy="busy" :empty="!result && !busy"
      empty-title="候选句会出现在这里" empty-body="输入原文后，可以逐个比较韵脚、读音和改写理由。">
      <template v-if="result">
        <article v-for="(item, index) in result.candidates" :key="index" class="candidate">
          <p v-if="item.strategy" class="candidate-label">{{ item.strategy }}</p>
          <h3>{{ item.text }}</h3>
          <p class="evidence">{{ showSounds(item.sounds) }}</p>
          <p v-if="item.reason" class="secondary-text">{{ item.reason }}</p>
          <p v-if="item.sources.length" class="hint">关联来源 {{ item.sources.join('、') }}</p>
          <button type="button" class="secondary" :disabled="busy" @click="adopt(index)">采用这句</button>
        </article>
        <section v-if="result.words.length" class="word-results">
          <h3>韵脚词库</h3>
          <div class="chips">
            <button v-for="word in result.words" :key="word.text" type="button" class="chip"
              :aria-pressed="selectedWord?.text === word.text" :title="showSounds(word.sounds)" @click="selectedWord = word">
              {{ word.text }}
            </button>
          </div>
          <p v-if="selectedWord" class="evidence" aria-live="polite">{{ showSounds(selectedWord.sounds) }}</p>
        </section>
        <p v-if="!result.words.length && !result.candidates.length && !message" class="secondary-text">词库暂缺匹配项。</p>
        <details v-if="result.references.length" class="disclosure top-border">
          <summary>参考来源</summary>
          <div v-for="ref in result.references" :key="ref.id" class="reference">
            <a :href="ref.url" target="_blank" rel="noopener noreferrer">{{ ref.id }}. {{ ref.title }}</a>
            <p class="hint">{{ ref.snippet }}</p>
          </div>
        </details>
        <details v-if="result.trace?.length" class="disclosure top-border" :open="!result.candidates.length">
          <summary>运行轨迹</summary>
          <p v-if="state.trace_id" class="hint">Trace ID <code>{{ state.trace_id }}</code></p>
          <ul class="trace"><li v-for="step in result.trace" :key="step.stage"><b>{{ step.stage }}</b>{{ step.detail }}</li></ul>
        </details>
      </template>
    </ResultPanel>
  </div>
</template>
