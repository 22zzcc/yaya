async function request(path, data) {
  const response = await fetch(path, data === undefined ? undefined : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw new Error(error.error || '请求失败，请稍后重试。')
  }
  return response
}

export async function api(path, data) {
  return (await request(path, data)).json()
}

export async function stream(path, data, onStatus) {
  const response = await request(path, data)
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) throw new Error('请求提前结束，请重试。')
      buffer += decoder.decode(value, { stream: true })
      let end
      while ((end = buffer.indexOf('\n\n')) !== -1) {
        const block = buffer.slice(0, end).split('\n')
        buffer = buffer.slice(end + 2)
        const type = block.find(line => line.startsWith('event: '))?.slice(7)
        const body = block.filter(line => line.startsWith('data: ')).map(line => line.slice(6)).join('\n')
        if (!body) continue
        const event = JSON.parse(body)
        if (type === 'done') return event
        if (type === 'status') onStatus(event.message)
      }
    }
  } finally {
    reader.releaseLock()
  }
}

export function showSounds(sounds = []) {
  return sounds.map(pair =>
    `${pair['候选']} ↔ ${pair['目标']}${pair['同韵母'] ? '' : '（同韵部）'}`
  ).join(' · ')
}
