<template>
  <div class="documents-page">
    <el-card shadow="never" class="upload-card">
      <template #header>
        <div class="card-header">
          <div>
            <strong>上传 PDF / Markdown 到知识库</strong>
            <p class="sub-tip">
              PDF 将自动调用本机 Marker 转为分页 Markdown，确认后按页切片（500 字 / 重叠 80 字）并用本地 BGE-M3 向量化入库；Markdown 可直接上传审稿入库。
            </p>
          </div>
          <el-button :loading="loadingList" @click="loadJobs">刷新列表</el-button>
        </div>
      </template>

      <div class="upload-toolbar">
        <el-radio-group v-model="selectedTarget">
          <el-radio-button
            v-for="opt in allowedTargets"
            :key="opt.value"
            :value="opt.value"
          >
            {{ opt.label }}
          </el-radio-button>
        </el-radio-group>

        <el-upload
          :show-file-list="false"
          accept=".pdf,.md"
          :before-upload="handleBeforeUpload"
          :http-request="handleUpload"
        >
          <el-button type="primary" :loading="uploading">
            选择 PDF 或 Markdown 文件上传
          </el-button>
        </el-upload>
      </div>
    </el-card>

    <el-card shadow="never" class="list-card">
      <template #header>
        <div class="card-header">
          <strong>导入记录</strong>
          <el-select
            v-model="filterTarget"
            clearable
            placeholder="全部知识库"
            style="width: 180px"
            @change="loadJobs"
          >
            <el-option
              v-for="opt in allowedTargets"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
        </div>
      </template>

      <el-table v-loading="loadingList" :data="jobs" stripe border style="width: 100%">
        <el-table-column
          prop="filename"
          label="文件名"
          min-width="220"
          align="left"
          show-overflow-tooltip
        />
        <el-table-column label="目标知识库" width="140" align="center">
          <template #default="{ row }">
            <el-tag :type="row.target === 'teaching' ? 'primary' : 'success'" effect="light">
              {{ targetLabel(row.target) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="100" align="center">
          <template #default="{ row }">
            {{ row.fileType === 'pdf' ? 'PDF' : 'Markdown' }}
          </template>
        </el-table-column>
        <el-table-column label="页数" width="90" align="center">
          <template #default="{ row }">
            {{ row.pages ?? '-' }}
          </template>
        </el-table-column>
        <el-table-column label="切片数" width="90" align="center">
          <template #default="{ row }">
            {{ row.chunks ?? '-' }}
          </template>
        </el-table-column>
        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ statusLabel(row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column
          prop="error"
          label="备注 / 错误"
          min-width="180"
          align="left"
          show-overflow-tooltip
        />
        <el-table-column label="操作" width="210" align="center" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="row.revision"
              link
              type="primary"
              @click="openReview(row.id)"
            >
              审稿 / 确认入库
            </el-button>
            <span v-else class="muted-text">等待转换</span>
            <el-button
              link
              type="danger"
              :disabled="row.status === 'converting' || row.status === 'indexing'"
              @click="handleDelete(row)"
            >
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-drawer
      v-model="drawerVisible"
      :title="activeJob ? `审稿确认 · ${activeJob.filename}` : '审稿确认'"
      :size="isPdfReview ? '92%' : '62%'"
      destroy-on-close
      @closed="cleanupPdfCache"
    >
      <div v-if="activeJob" class="review-body">
        <div class="review-meta">
          <el-tag :type="activeJob.target === 'teaching' ? 'primary' : 'success'">
            {{ targetLabel(activeJob.target) }}
          </el-tag>
          <el-tag :type="statusType(activeJob.status)">{{ statusLabel(activeJob.status) }}</el-tag>
          <span v-if="activeJob.pages">原 PDF 共 {{ activeJob.pages }} 页</span>
          <span v-if="activeJob.chunks !== null && activeJob.chunks !== undefined">
            已入库 {{ activeJob.chunks }} 片
          </span>
          <span v-if="isPdfReview" class="sync-hint">
            左右两栏已开启页码双向同步：翻页自动定位右侧 Markdown，点击右侧段落自动切换左侧原 PDF 页
          </span>
        </div>

        <div :class="['review-workspace', { 'is-split': isPdfReview }]">
          <section v-if="isPdfReview" class="pdf-pane">
            <div class="pane-toolbar">
              <strong>原 PDF 预览</strong>
              <div class="page-controls">
                <el-button
                  size="small"
                  :disabled="currentPage <= 1"
                  @click="goToPage(currentPage - 1, true)"
                >
                  上一页
                </el-button>
                <el-select
                  :model-value="currentPage"
                  size="small"
                  style="width: 108px"
                  @change="(val) => goToPage(val, true)"
                >
                  <el-option
                    v-for="p in totalPages"
                    :key="p"
                    :label="`第 ${p} / ${totalPages} 页`"
                    :value="p"
                  />
                </el-select>
                <el-button
                  size="small"
                  :disabled="currentPage >= totalPages"
                  @click="goToPage(currentPage + 1, true)"
                >
                  下一页
                </el-button>
              </div>
            </div>

            <div v-loading="loadingPdfPage" class="pdf-canvas">
              <img
                v-if="currentPdfUrl"
                :src="currentPdfUrl"
                :alt="`原 PDF 第 ${currentPage} 页`"
                class="pdf-page-img"
              />
              <el-empty v-else-if="!loadingPdfPage" description="暂无法加载该页 PDF 预览" />
            </div>
          </section>

          <section class="md-pane">
            <div class="pane-toolbar">
              <strong>Markdown 稿件编辑</strong>
              <span v-if="isPdfReview" class="pane-badge">
                当前定位：第 {{ currentPage }} 页（对应标记 <code>{{ '{' + (currentPage - 1) + '}' }}</code>）
              </span>
            </div>
            <el-input
              ref="markdownInputRef"
              v-model="draftMarkdown"
              type="textarea"
              placeholder="Markdown 稿件内容"
              class="markdown-editor"
              @click="syncPageFromEditorCursor"
              @keyup="syncPageFromEditorCursor"
            />
          </section>
        </div>

        <div class="review-actions">
          <el-checkbox v-model="confirmedPublish">
            我已核对 Markdown 内容与页码标记，确认切片并向量化写入目标知识库
          </el-checkbox>
          <div class="action-buttons">
            <el-button :loading="savingDraft" @click="handleSaveDraft">保存草稿</el-button>
            <el-button
              type="primary"
              :disabled="!confirmedPublish"
              :loading="publishing"
              @click="handlePublish"
            >
              确认入库
            </el-button>
          </div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAdminStore } from '../stores/admin'
import {
  deleteDocument,
  fetchDocumentDetail,
  fetchDocumentPdfPage,
  fetchDocuments,
  publishDocument,
  updateDocumentDraft,
  uploadDocument
} from '../api'

const store = useAdminStore()

const TARGET_OPTIONS = [
  { value: 'teaching', label: '智能助教课件库' },
  { value: 'sales', label: '营销 FAQ 知识库' }
]

const PAGE_MARKER_RE = /^\{(\d+)\}(?:\r?\n)?-{48}[ \t]*\r?$/gm

const allowedTargets = computed(() => {
  if (store.role === 'teacher') return TARGET_OPTIONS.filter((o) => o.value === 'teaching')
  if (store.role === 'sales') return TARGET_OPTIONS.filter((o) => o.value === 'sales')
  return TARGET_OPTIONS
})

const selectedTarget = ref(allowedTargets.value[0]?.value || 'teaching')
const filterTarget = ref('')
const jobs = ref([])
const loadingList = ref(false)
const uploading = ref(false)

const drawerVisible = ref(false)
const activeJob = ref(null)
const draftMarkdown = ref('')
const confirmedPublish = ref(false)
const savingDraft = ref(false)
const publishing = ref(false)
const deleting = ref(false)

const currentPage = ref(1)
const loadingPdfPage = ref(false)
const currentPdfUrl = ref('')
const markdownInputRef = ref(null)
const pdfPageUrlCache = new Map()

let pollTimer = null

const isPdfReview = computed(
  () => activeJob.value?.fileType === 'pdf' && Number(activeJob.value?.pages) > 0
)
const totalPages = computed(() => Number(activeJob.value?.pages) || 0)

function targetLabel(target) {
  return target === 'sales' ? '营销 FAQ 库' : '助教课件库'
}

function statusLabel(status) {
  return (
    {
      converting: '转换中',
      review: '待确认',
      indexing: '入库中',
      published: '已入库',
      conversion_failed: '转换失败',
      publish_failed: '入库失败',
      interrupted: '已中断'
    }[status] || status
  )
}

function statusType(status) {
  return (
    {
      converting: 'warning',
      review: 'primary',
      indexing: 'warning',
      published: 'success',
      conversion_failed: 'danger',
      publish_failed: 'danger',
      interrupted: 'info'
    }[status] || 'info'
  )
}

function cleanupPdfCache() {
  for (const url of pdfPageUrlCache.values()) {
    URL.revokeObjectURL(url)
  }
  pdfPageUrlCache.clear()
  currentPdfUrl.value = ''
  currentPage.value = 1
}

async function loadPdfPage(page) {
  if (!activeJob.value || !isPdfReview.value) return
  const key = `${activeJob.value.id}:${page}`
  if (pdfPageUrlCache.has(key)) {
    currentPdfUrl.value = pdfPageUrlCache.get(key)
    return
  }
  loadingPdfPage.value = true
  try {
    const blob = await fetchDocumentPdfPage(activeJob.value.id, page)
    const url = URL.createObjectURL(blob)
    pdfPageUrlCache.set(key, url)
    if (currentPage.value === page) {
      currentPdfUrl.value = url
    }
  } catch {
    if (currentPage.value === page) {
      currentPdfUrl.value = ''
    }
  } finally {
    loadingPdfPage.value = false
  }
}

function getMarkdownMarkers(text) {
  const markers = []
  PAGE_MARKER_RE.lastIndex = 0
  let match = PAGE_MARKER_RE.exec(text)
  while (match !== null) {
    markers.push({
      page: Number(match[1]) + 1,
      index: match.index,
      end: match.index + match[0].length
    })
    match = PAGE_MARKER_RE.exec(text)
  }
  return markers
}

function scrollEditorToPage(page) {
  const textarea = markdownInputRef.value?.textarea
  if (!textarea) return
  const markers = getMarkdownMarkers(draftMarkdown.value)
  const targetMarker = markers.find((m) => m.page === page)
  if (!targetMarker) return

  const beforeText = draftMarkdown.value.slice(0, targetMarker.index)
  const lineNumber = beforeText.split('\n').length - 1
  const lineHeight = parseFloat(window.getComputedStyle(textarea).lineHeight) || 21
  textarea.scrollTop = Math.max(0, lineNumber * lineHeight - 12)
  textarea.setSelectionRange(targetMarker.index, targetMarker.end)
}

async function goToPage(page, scrollMarkdown = false) {
  const clamped = Math.max(1, Math.min(totalPages.value || 1, Number(page) || 1))
  currentPage.value = clamped
  await loadPdfPage(clamped)
  if (scrollMarkdown) {
    await nextTick()
    scrollEditorToPage(clamped)
  }
}

function syncPageFromEditorCursor() {
  if (!isPdfReview.value) return
  const textarea = markdownInputRef.value?.textarea
  if (!textarea) return
  const pos = textarea.selectionStart ?? 0
  const markers = getMarkdownMarkers(draftMarkdown.value)
  if (!markers.length) return

  let matchedPage = markers[0].page
  for (const marker of markers) {
    if (marker.index <= pos) {
      matchedPage = marker.page
    } else {
      break
    }
  }
  if (matchedPage >= 1 && matchedPage <= totalPages.value && matchedPage !== currentPage.value) {
    goToPage(matchedPage, false)
  }
}

async function loadJobs() {
  loadingList.value = true
  try {
    const params = filterTarget.value ? { target: filterTarget.value } : {}
    const res = await fetchDocuments(params)
    jobs.value = res.data?.items || []
    schedulePolling()
  } finally {
    loadingList.value = false
  }
}

function schedulePolling() {
  if (pollTimer) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
  const hasPending = jobs.value.some((j) => j.status === 'converting' || j.status === 'indexing')
  if (hasPending) {
    pollTimer = setTimeout(() => {
      loadJobs()
    }, 2500)
  }
}

function handleBeforeUpload(file) {
  const lower = file.name.toLowerCase()
  if (!lower.endsWith('.pdf') && !lower.endsWith('.md')) {
    ElMessage.warning('仅支持上传 .pdf 或 .md 文件')
    return false
  }
  return true
}

async function handleUpload({ file }) {
  uploading.value = true
  try {
    const res = await uploadDocument(file, selectedTarget.value)
    const data = res.data || {}
    ElMessage.success(
      data.fileType === 'pdf'
        ? 'PDF 已上传，正在后台转换为 Markdown'
        : 'Markdown 已上传，请核对后确认入库'
    )
    await loadJobs()
    if (data.status === 'review' && data.id) {
      await openReview(data.id)
    }
  } finally {
    uploading.value = false
  }
}

async function openReview(jobId) {
  cleanupPdfCache()
  const res = await fetchDocumentDetail(jobId)
  const data = res.data || {}
  activeJob.value = data
  draftMarkdown.value = data.markdown || ''
  confirmedPublish.value = false
  drawerVisible.value = true
  if (data.fileType === 'pdf' && Number(data.pages) > 0) {
    await goToPage(1, false)
  }
}

async function handleSaveDraft() {
  if (!activeJob.value) return
  savingDraft.value = true
  try {
    const res = await updateDocumentDraft(
      activeJob.value.id,
      draftMarkdown.value,
      activeJob.value.revision
    )
    activeJob.value = res.data || activeJob.value
    ElMessage.success('草稿已保存')
    await loadJobs()
  } finally {
    savingDraft.value = false
  }
}

async function handlePublish() {
  if (!activeJob.value || !confirmedPublish.value) return
  publishing.value = true
  try {
    if (draftMarkdown.value !== activeJob.value.markdown) {
      const savedRes = await updateDocumentDraft(
        activeJob.value.id,
        draftMarkdown.value,
        activeJob.value.revision
      )
      activeJob.value = savedRes.data || activeJob.value
    }
    const pubRes = await publishDocument(activeJob.value.id, activeJob.value.revision, true)
    const result = pubRes.data || {}
    activeJob.value = { ...result, markdown: draftMarkdown.value }
    ElMessage.success(
      result.skippedUnchanged
        ? `文档内容未变化，已保持幂等（共 ${result.chunks} 片）`
        : `入库成功：本次写入 ${result.chunks} 片（知识库共 ${result.totalChunks} 片）`
    )
    await loadJobs()
  } finally {
    publishing.value = false
  }
}

async function handleDelete(row) {
  const wasPublished = row.status === 'published' || Boolean(row.publishedRevision)
  const message = wasPublished
    ? `删除后将从【${targetLabel(row.target)}】向量索引中移除该文档的全部切片，对应智能体将无法再检索到该内容，是否确认删除？`
    : '将删除该导入记录及本地草稿文件，是否确认删除？'
  try {
    await ElMessageBox.confirm(message, '删除确认', {
      type: 'warning',
      confirmButtonText: '确认删除',
      cancelButtonText: '取消',
      confirmButtonClass: 'el-button--danger'
    })
  } catch {
    return
  }
  deleting.value = true
  try {
    const res = await deleteDocument(row.id)
    const data = res.data || {}
    if (activeJob.value?.id === row.id) {
      drawerVisible.value = false
      activeJob.value = null
      draftMarkdown.value = ''
      confirmedPublish.value = false
      cleanupPdfCache()
    }
    ElMessage.success(
      data.removedFromIndex
        ? `已删除并从知识库移除 ${data.removedChunks} 条切片`
        : '导入记录及草稿已删除'
    )
    await loadJobs()
  } finally {
    deleting.value = false
  }
}

onMounted(() => {
  loadJobs()
})

onBeforeUnmount(() => {
  if (pollTimer) clearTimeout(pollTimer)
  cleanupPdfCache()
})
</script>

<style scoped>
.documents-page {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.sub-tip {
  margin: 6px 0 0;
  color: #6b7280;
  font-size: 13px;
}
.upload-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}
.muted-text {
  color: #9ca3af;
  font-size: 12px;
}
.review-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: calc(100vh - 110px);
}
.review-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  color: #4b5563;
}
.sync-hint {
  margin-left: auto;
  color: #6b7280;
  font-size: 12px;
}
.review-workspace {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 1fr;
  gap: 16px;
}
.review-workspace.is-split {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
}
.pdf-pane,
.md-pane {
  display: flex;
  flex-direction: column;
  min-height: 0;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fafafa;
  overflow: hidden;
}
.pane-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  background: #ffffff;
  border-bottom: 1px solid #e5e7eb;
  font-size: 13px;
}
.page-controls {
  display: flex;
  align-items: center;
  gap: 8px;
}
.pane-badge {
  color: #4b5563;
  font-size: 12px;
}
.pdf-canvas {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 14px;
  background: #f3f4f6;
}
.pdf-page-img {
  max-width: 100%;
  height: auto;
  border-radius: 4px;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.08);
  background: #ffffff;
}
.markdown-editor {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.markdown-editor :deep(.el-textarea__inner) {
  height: 100% !important;
  min-height: 460px;
  border: none;
  border-radius: 0;
  resize: none;
  padding: 14px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 13px;
  line-height: 1.65;
  background: #ffffff;
}
.review-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding-top: 10px;
  border-top: 1px solid #e5e7eb;
}
.action-buttons {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}
@media (max-width: 1024px) {
  .review-workspace.is-split {
    grid-template-columns: 1fr;
  }
}
</style>
