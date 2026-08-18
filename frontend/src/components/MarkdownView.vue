<script setup lang="ts">
/** 极简 Markdown 渲染（仅报告所需语法：标题/表格/引用/列表/加粗）。 */

import { computed } from 'vue'

const props = defineProps<{ content: string }>()

interface Block {
  type: 'h2' | 'h3' | 'table' | 'quote' | 'list' | 'text'
  text?: string
  items?: string[]
  headers?: string[]
  rows?: string[][]
}

const blocks = computed<Block[]>(() => {
  const lines = (props.content || '').split('\n')
  const out: Block[] = []
  let i = 0
  const push = (b: Block) => {
    const last = out[out.length - 1]
    if (last && last.type === b.type && b.type === 'text' && last.text !== undefined) {
      last.text += '\n' + (b.text ?? '')
      return
    }
    out.push(b)
  }
  while (i < lines.length) {
    const line = lines[i]
    const t = line.trim()
    if (!t) { i++; continue }
    if (t.startsWith('## ')) { push({ type: 'h2', text: t.slice(3) }); i++; continue }
    if (t.startsWith('### ')) { push({ type: 'h3', text: t.slice(4) }); i++; continue }
    if (t.startsWith('>')) { push({ type: 'quote', text: t.replace(/^>\s?/, '') }); i++; continue }
    if (t.startsWith('- ') || t.startsWith('* ')) {
      const items: string[] = []
      while (i < lines.length && (lines[i].trim().startsWith('- ') || lines[i].trim().startsWith('* '))) {
        items.push(lines[i].trim().slice(2))
        i++
      }
      push({ type: 'list', items })
      continue
    }
    if (t.startsWith('|')) {
      const rows: string[][] = []
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        const cells = lines[i]
          .trim()
          .replace(/^\||\|$/g, '')
          .split('|')
          .map((c) => c.trim())
        rows.push(cells)
        i++
      }
      if (rows.length >= 2) {
        const headers = rows[0]
        const body = rows.slice(2) // 跳过分隔行
        push({ type: 'table', headers, rows: body })
      }
      continue
    }
    push({ type: 'text', text: t })
    i++
  }
  return out
})

function inline(md: string): string {
  return md
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/`(.+?)`/g, '<code>$1</code>')
}
</script>

<template>
  <div class="md-body">
    <template v-for="(b, i) in blocks" :key="i">
      <h2 v-if="b.type === 'h2'" v-html="inline(b.text || '')" />
      <h3 v-else-if="b.type === 'h3'" v-html="inline(b.text || '')" />
      <blockquote v-else-if="b.type === 'quote'">{{ b.text }}</blockquote>
      <table v-else-if="b.type === 'table'">
        <thead>
          <tr>
            <th v-for="(h, j) in b.headers" :key="j">{{ h }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, j) in b.rows" :key="j">
            <td v-for="(cell, k) in row" :key="k" v-html="inline(cell)" />
          </tr>
        </tbody>
      </table>
      <ul v-else-if="b.type === 'list'">
        <li v-for="(it, j) in b.items" :key="j" v-html="inline(it)" />
      </ul>
      <p v-else-if="b.type === 'text'" v-html="inline(b.text || '')" />
    </template>
  </div>
</template>
