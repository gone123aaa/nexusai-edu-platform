<template>
  <div>
    <site-header />
    <main class="courses-page">
      <header class="yj-heading">
        <div>
          <p class="eyebrow">码帮主学院 · 课程目录</p>
          <h1>所有课程</h1>
          <p class="subtitle">按技术方向与细分专题筛选，发现适合你的系统课程</p>
        </div>
        <div class="heading-actions">
          <span class="yj-pill yj-pill--muted">共 {{ total }} 门课程</span>
          <el-button @click="$router.push('/my-courses')">我的课程</el-button>
        </div>
      </header>

      <section class="filters" aria-label="筛选课程">
        <div class="filter-row" role="group" aria-labelledby="parent-filter">
          <span id="parent-filter" class="filter-label">课程方向</span>
          <div class="filter-options">
            <button type="button" :aria-pressed="!selectedParentId" @click="selectSubject('', '')">全部</button>
            <button
              v-for="subject in subjects"
              :key="subject.id"
              type="button"
              :aria-pressed="subject.id === selectedParentId"
              @click="selectSubject(subject.id, '')"
            >{{ subject.title }}</button>
          </div>
        </div>
        <div v-if="activeParent" class="filter-row" role="group" aria-labelledby="child-filter">
          <span id="child-filter" class="filter-label">细分专题</span>
          <div class="filter-options">
            <button type="button" :aria-pressed="!selectedChildId" @click="selectSubject(selectedParentId, '')">全部专题</button>
            <button
              v-for="subject in activeParent.children"
              :key="subject.id"
              type="button"
              :aria-pressed="subject.id === selectedChildId"
              @click="selectSubject(selectedParentId, subject.id)"
            >{{ subject.title }}</button>
          </div>
        </div>
      </section>

      <section v-loading="loading" class="results" aria-label="课程列表" :aria-busy="loading">
        <div v-if="errorMessage" class="result-state">
          <p role="alert">{{ errorMessage }}</p>
          <el-button @click="fetchCourses">重新加载</el-button>
        </div>
        <div v-else-if="items.length" class="course-grid">
          <article v-for="item in items" :key="item.id" class="course-card" @click="openDetails(item)">
            <div class="cover">
              <el-image v-if="item.cover" class="cover-image" :src="item.cover" fit="cover" alt="">
                <i slot="error" class="el-icon-reading cover-fallback" aria-hidden="true" />
              </el-image>
              <i v-else class="el-icon-reading cover-fallback" aria-hidden="true" />
              <span class="yj-pill yj-pill--muted cover-badge">{{ item.parentTitle || '精品课程' }}</span>
            </div>
            <div class="course-body">
              <p v-if="item.childTitle" class="course-subject">{{ item.childTitle }}</p>
              <h2>{{ item.title }}</h2>
              <p class="excerpt">{{ stripHtml(item.description) || '暂无课程简介' }}</p>
            </div>
            <footer class="course-footer">
              <span>{{ item.lessonNum || 0 }} 课时 · {{ formatDurationMinutes(item.duration) }} 分钟</span>
              <el-button type="text" :aria-label="'查看详情：' + item.title" @click.stop="openDetails(item)">查看详情</el-button>
            </footer>
          </article>
        </div>
        <div v-else-if="!loading" class="result-state">
          <i class="el-icon-reading" aria-hidden="true" />
          <p>暂无符合条件的课程</p>
          <el-button @click="selectSubject('', '')">查看全部课程</el-button>
        </div>
      </section>
      <div v-if="total > 0 && !errorMessage" class="yj-pagination">
        <el-pagination
          background
          layout="total, prev, pager, next"
          :current-page="page"
          :page-size="limit"
          :total="total"
          :pager-count="5"
          @current-change="handlePageChange"
        />
      </div>
      <course-detail-drawer :visible="drawerVisible" :course="selectedCourse" :owned="false" @close="drawerVisible = false" />
    </main>
  </div>
</template>

<script>
import SiteHeader from '@/components/SiteHeader.vue'
import CourseDetailDrawer from '@/components/CourseDetailDrawer.vue'
import { getFrontCourseList } from '@/api/mbz'
import { SUBJECT_TREE, findSubjectMeta, formatDurationMinutes, stripHtml } from '@/constants/subjects'

export default {
  name: 'Courses',
  components: { SiteHeader, CourseDetailDrawer },
  data() {
    return {
      subjects: SUBJECT_TREE,
      selectedParentId: '',
      selectedChildId: '',
      page: 1,
      limit: 12,
      total: 0,
      items: [],
      loading: false,
      errorMessage: '',
      requestSeq: 0,
      drawerVisible: false,
      selectedCourse: null
    }
  },
  computed: {
    activeParent() {
      return this.subjects.find(subject => subject.id === this.selectedParentId)
    }
  },
  watch: {
    '$route.query': 'applyRouteFilters'
  },
  created() {
    this.applyRouteFilters(this.$route.query)
  },
  beforeDestroy() {
    this.requestSeq++
  },
  methods: {
    formatDurationMinutes,
    stripHtml,
    applyRouteFilters(query) {
      const parent = this.subjects.find(subject => subject.id === query.subjectParentId)
      const child = parent && parent.children.find(subject => subject.id === query.subjectId)
      this.selectedParentId = parent ? parent.id : ''
      this.selectedChildId = child ? child.id : ''
      this.page = 1
      this.items = []
      this.total = 0
      this.fetchCourses()
    },
    selectSubject(parentId, childId) {
      const currentQuery = this.$route.query
      const query = { ...currentQuery }
      if (parentId) query.subjectParentId = parentId
      else delete query.subjectParentId
      if (childId) query.subjectId = childId
      else delete query.subjectId

      if (query.subjectParentId === currentQuery.subjectParentId && query.subjectId === currentQuery.subjectId) {
        this.applyRouteFilters(query)
        return
      }
      this.$router.replace({ query })
    },
    async fetchCourses() {
      const request = ++this.requestSeq
      const query = this.selectedParentId
        ? { subjectId: this.selectedChildId, subjectParentId: this.selectedParentId }
        : {}
      this.loading = true
      this.errorMessage = ''
      try {
        const { data } = await getFrontCourseList(this.page, this.limit, query)
        if (request !== this.requestSeq) return
        this.items = (data.items || data.rows || []).map(item => {
          const { parentTitle, childTitle } = findSubjectMeta(item.subjectParentId, item.subjectId)
          return {
            ...item,
            parentTitle: parentTitle || item.parentTitle,
            childTitle: childTitle || item.childTitle
          }
        })
        this.total = Number(data.total) || 0
      } catch (error) {
        if (request === this.requestSeq) this.errorMessage = '课程加载失败，请重试。'
      } finally {
        if (request === this.requestSeq) this.loading = false
      }
    },
    handlePageChange(page) {
      if (page === this.page) return
      this.page = page
      if (typeof window !== 'undefined' && window.scrollTo) {
        window.scrollTo({ top: 0, behavior: 'smooth' })
      }
      this.fetchCourses()
    },
    openDetails(course) {
      this.selectedCourse = course
      this.drawerVisible = true
    }
  }
}
</script>

<style scoped>
.courses-page {
  background: var(--claude-bg);
  max-width: 1280px;
  min-height: calc(100vh - 61px);
  margin: 0 auto;
  padding: 44px 40px 64px;
  color: var(--claude-ink);
}
.yj-heading { align-items: flex-end; }
.eyebrow { margin: 0 0 10px; color: var(--claude-accent); font-size: 13px; font-weight: 600; letter-spacing: .08em; }
h1 { margin: 0; font-size: clamp(30px, 4vw, 42px); line-height: 1.2; }
.subtitle { color: var(--claude-muted); line-height: 1.6; font-size: 14px; }
.heading-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; }
.heading-actions .yj-pill { font-variant-numeric: tabular-nums; }
.filters { padding: 4px 20px; border: 1px solid var(--claude-border); border-radius: 8px; background: var(--claude-card); }
.filter-row { display: flex; align-items: baseline; gap: 16px; padding: 12px 0; }
.filter-row + .filter-row { border-top: 1px solid var(--claude-border); }
.filter-label { flex: none; color: var(--claude-muted); font-size: 13px; }
.filter-options { display: flex; flex-wrap: wrap; gap: 6px; }
.filter-options button {
  padding: 7px 12px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: var(--claude-muted);
  font-size: 13px;
  cursor: pointer;
}
.filter-options button:hover { color: var(--claude-ink); background: var(--claude-surface); }
.filter-options button[aria-pressed='true'] { background: var(--claude-ink); color: var(--claude-card); }
.results { min-height: 180px; margin-top: 24px; }
.course-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 24px; }
.course-card { overflow: hidden; background: var(--claude-card); display: flex; flex-direction: column; border: 1px solid var(--claude-border); border-radius: 8px; cursor: pointer; }
.course-card:hover, .course-card:focus-within { border-color: #B8B0A0; }
.cover { position: relative; padding-top: 56.25%; overflow: hidden; background: var(--claude-surface); }
.cover-image, .cover > .cover-fallback { position: absolute; inset: 0; width: 100%; height: 100%; }
.cover-fallback { display: grid; place-items: center; height: 100%; font-size: 32px; color: var(--claude-muted); }
.cover-badge { background: rgba(250, 249, 245, .92); position: absolute; top: 12px; left: 12px; }
.course-body { flex: 1; padding: 18px; min-width: 0; }
.course-subject { margin: 0 0 7px; color: var(--claude-accent); font-size: 12px; font-weight: 500; }
.course-body h2, .excerpt {
  display: -webkit-box;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.course-body h2 { margin: 0; font-size: 18px; line-height: 1.5; }
.excerpt { margin: 8px 0 0; color: var(--claude-muted); font-size: 14px; line-height: 1.65; }
.course-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding: 4px 18px;
  border-top: 1px solid var(--claude-border);
  font-size: 13px;
  color: var(--claude-muted);
  font-variant-numeric: tabular-nums;
}
.course-footer .el-button { color: var(--claude-accent); }
.course-footer .el-button:hover, .course-footer .el-button:focus { color: var(--claude-accent-hover); }
.result-state { background: var(--claude-card); padding: 36px 20px; text-align: center; border: 1px solid var(--claude-border); border-radius: 8px; color: var(--claude-muted); }
.result-state i { font-size: 26px; color: var(--claude-muted); }
.yj-pagination { max-width: 100%; overflow-x: auto; }
@media (max-width: 1024px) {
  .course-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .courses-page { padding: 30px 20px 48px; }
  .yj-heading { align-items: flex-start; flex-direction: column; gap: 16px; }
  .course-grid { grid-template-columns: minmax(0, 1fr); }
  .filters { padding: 4px 12px; }
  .filter-row { flex-direction: column; gap: 8px; }
}
</style>
