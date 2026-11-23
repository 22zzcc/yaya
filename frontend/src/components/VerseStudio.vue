<script setup>
import { computed, reactive, ref } from 'vue'
import { showSounds, stream } from '../api'
import ResultPanel from './ResultPanel.vue'

const props = defineProps({ workspace: { type: Object, required: true } })
const { verse, limits } = props.workspace
const draft = reactive({ text: '', intent: '', bpm: '', scheme: verse.scheme, size: verse.size, mode: verse.mode })
const busy = ref(false)
const message = ref('')
const result = ref(null)
const input = ref(null)
const anchorHint = computed(() => draft.scheme === 'ABAB' ? '第 1、2 行定韵' : '第 1、3 行定韵')
const labels = { anchor: '定韵参照', matched: '押韵通过', mismatch: '韵脚待改' }
const reviewLabels = { passed: '内容评审通过', needs_revision: '还有表达待推敲', unavailable: '内容评审暂不可用' }

function useExample() {
  Object.assign(draft, {
    text: '我沿着旧铁轨追赶星光\n末班车驶过沉睡的海港\n你留下的脚印埋进白雪\n我把别离唱作下一段的开场',
    intent: '保留离别的意思，试试用冰霜收住第三行',
    scheme: 'ABAB', size: 2, bpm: 90, mode: 'strict',
  })
  input.value?.focus()
}

async function generate() {
  if (busy.value) return
  busy.value = true
  result.value = null
  message.value = '正在编排…'
  try {
    result.value = await stream('/api/verse', { ...draft, bpm: draft.bpm || null },
      status => { message.value = status })
    message.value = result.value.note || reviewLabels[result.value.review] || ''
  } catch (err) {
    message.value = err.message
  } finally {
    busy.value = false
  }
}

function adopt() {
  draft.text = result.value.text
  message.value = '已把回改稿放回编辑区。'
  input.value?.focus()
}
</script>

<template>
  <div class="workspace-grid">
    <section class="card" aria-label="四行编辑">
      <div class="card-header">
        <h2>四行编排</h2>
        <button class="text-button" type="button" :disabled="busy" @click="useExample">试用示例</button>
      </div>
      <form class="form-stack" @submit.prevent="generate">
        <label class="field">四行草稿
          <textarea ref="input" v-model="draft.text" rows="6" :maxlength="4 * (limits.line_text + 1)" required
            placeholder="每行一句，句内可用「｜」标停顿" />
        </label>
        <div class="field-grid">
          <label class="field">排韵方式
            <select v-model="draft.scheme"><option value="ABAB">ABAB · 隔行押</option><option value="AABB">AABB · 两两押</option></select>
          </label>
          <label class="field">几押
            <select v-model.number="draft.size"><option :value="1">单押</option><option :value="2">双押</option><option :value="3">三押</option></select>
          </label>
          <label class="field">押韵规则
            <select v-model="draft.mode"><option value="strict">严格同韵母</option><option value="group">允许同韵部</option></select>
          </label>
          <label class="field">BPM <span class="hint inline">选填</span>
            <input v-model.number="draft.bpm" type="number" :min="verse.min_bpm" :max="verse.max_bpm" placeholder="例如 90" />
          </label>
        </div>
        <p class="hint">{{ anchorHint }}，同组其余行可回改。</p>
        <label class="field">想怎么改
          <input v-model="draft.intent" :maxlength="limits.intent" placeholder="例如：保留故事，节奏紧一点" />
        </label>
        <button class="primary align-start" type="submit" :disabled="busy">{{ busy ? '处理中…' : '验韵并推敲' }}</button>
      </form>
    </section>

    <ResultPanel title="段落推敲" :message="message" :busy="busy" :empty="!result && !busy"
      empty-title="把四行放到同一个节奏里" empty-body="查看每组韵脚、句内分段和试唱密度。">
      <template v-if="result">
        <div class="verse-summary">
          <strong :class="{ warning: !result.rhyme_ok }">{{ result.rhyme_ok ? '四行韵脚通过' : '还有韵脚待调整' }}</strong>
          <span>{{ result.bpm ? result.bpm + ' BPM · ' + result.lines[0].flow.bar_seconds + ' 秒/小节' : '每行按四拍估算' }}</span>
        </div>
        <article v-for="row in result.lines" :key="row.line" class="verse-line">
          <span class="line-marker" :class="{ warning: row.status === 'mismatch' }">{{ row.group }}</span>
          <div>
            <p class="candidate-label">第 {{ row.line }} 行 · {{ labels[row.status] }}<template v-if="row.rhyme_key"> · {{ row.rhyme_key }}</template></p>
            <h3>{{ row.text }}</h3>
            <p class="hint">{{ row.flow.phrases.join(' / ') }} · {{ row.flow.syllables_per_beat }} 字/拍（估算）</p>
            <p v-if="row.flow.rhyme_stress" class="hint">可试重读「{{ row.flow.rhyme_stress }}」</p>
            <p v-if="row.sounds.length" class="evidence">{{ showSounds(row.sounds) }}</p>
            <p v-for="match in row.internal_rhymes" :key="match.to_phrase" class="evidence">
              句内第 {{ match.from_phrase }}、{{ match.to_phrase }} 段 · {{ showSounds(match.sounds) }}
            </p>
            <p v-if="result.rhyme_issues[row.line] || result.feedback[row.line]" class="secondary-text">
              {{ result.rhyme_issues[row.line] || result.feedback[row.line] }}
            </p>
          </div>
        </article>
        <details class="disclosure top-border">
          <summary>各组候选韵脚</summary>
          <div v-for="anchor in result.anchors" :key="anchor.group" class="reference">
            <b>{{ anchor.group }} 组</b> · {{ anchor.candidates.map(item => item.text).join('、') || '词库暂缺候选' }}
            <p v-if="anchor.note" class="hint">{{ anchor.note }}</p>
          </div>
        </details>
        <p v-if="result.trace_id" class="hint">Trace ID <code>{{ result.trace_id }}</code></p>
        <details v-if="result.revisions.length" class="disclosure top-border">
          <summary>查看回改</summary>
          <ul class="trace">
            <li v-for="(item, index) in result.revisions" :key="index">
              <b>第 {{ item.line }} 行 · {{ item.accepted ? '通过验韵' : '未通过验韵' }}</b>{{ item.after }} · {{ item.reason }}
            </li>
          </ul>
        </details>
        <button v-if="result.revisions.some(item => item.accepted)" class="secondary" type="button" @click="adopt">带回草稿</button>
      </template>
    </ResultPanel>
  </div>
</template>
