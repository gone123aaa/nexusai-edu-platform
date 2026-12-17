// 自主练习知识点连续区间选择纯函数（支持从任意小节开始，向前后连续扩展，禁止跳选）。

export function selectedBounds(orderedIds, selectedIds) {
  if (!Array.isArray(orderedIds) || !Array.isArray(selectedIds) || !selectedIds.length) {
    return null
  }
  const indexMap = new Map(orderedIds.map((id, idx) => [id, idx]))
  let minIdx = Infinity
  let maxIdx = -Infinity
  for (const id of selectedIds) {
    const idx = indexMap.get(id)
    if (idx !== undefined) {
      if (idx < minIdx) minIdx = idx
      if (idx > maxIdx) maxIdx = idx
    }
  }
  return minIdx <= maxIdx ? { minIdx, maxIdx } : null
}

// 未选任何视频时全部解锁（可从任意小节开始）；已选时仅已选区间与紧邻左右端点可操作。
export function isVideoLocked(index, bounds) {
  if (!bounds) return false
  return index < bounds.minIdx - 1 || index > bounds.maxIdx + 1
}

// 已选至少 1 节时，高亮紧邻当前连续区间左右两端的可扩展小节。
export function isVideoNext(index, bounds) {
  if (!bounds) return false
  return index === bounds.minIdx - 1 || index === bounds.maxIdx + 1
}

export function applySelectionChange(orderedIds, prevSelected, nextSelected) {
  const order = Array.isArray(orderedIds) ? orderedIds : []
  const prev = Array.isArray(prevSelected) ? prevSelected : []
  const next = Array.isArray(nextSelected) ? nextSelected : []
  const indexMap = new Map(order.map((id, idx) => [id, idx]))
  const prevSet = new Set(prev)
  const nextSet = new Set(next)

  const added = next.filter((id) => !prevSet.has(id))
  const removed = prev.filter((id) => !nextSet.has(id))

  if (added.length) {
    const idx = indexMap.get(added[0])
    if (idx === undefined) {
      return { selected: prev, rejected: true, reason: '所选知识点无效' }
    }
    const bounds = selectedBounds(order, prev)
    const canAdd = !bounds || idx === bounds.minIdx - 1 || idx === bounds.maxIdx + 1
    if (!canAdd) {
      return {
        selected: prev,
        rejected: true,
        reason: '知识点必须连续选择，请先选择相邻的知识点'
      }
    }
    const merged = [...new Set([...prev, added[0]])]
      .filter((id) => indexMap.has(id))
      .sort((a, b) => indexMap.get(a) - indexMap.get(b))
    return { selected: merged, rejected: false, reason: '' }
  }

  if (removed.length) {
    const keptIndices = [...new Set(next.map((id) => indexMap.get(id)).filter((i) => i !== undefined))]
      .sort((a, b) => a - b)
    if (!keptIndices.length) {
      return { selected: [], rejected: false, reason: '' }
    }
    const contiguous = keptIndices[keptIndices.length - 1] - keptIndices[0] + 1 === keptIndices.length
    if (!contiguous) {
      return {
        selected: prev,
        rejected: true,
        reason: '请从已选区间的首尾取消，以保持知识点连续'
      }
    }
    return {
      selected: keptIndices.map((i) => order[i]),
      rejected: false,
      reason: ''
    }
  }

  return { selected: next, rejected: false, reason: '' }
}
